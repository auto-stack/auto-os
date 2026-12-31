/* PLAN-162 (Track 1a-2). Guest-only multi-window ARM64 Wayland compositor (1024x600)
 * for fbdev (/dev/fb0) and evdev (/dev/input/event*). Supports up to 8 concurrent
 * xdg_toplevel windows with per-window pixel backing buffers, deterministic side-by-side
 * slot layout (Slot 0 left, Slot 1 right), click-to-focus + raise-to-front, and
 * independent per-window [X] close buttons.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <linux/fb.h>
#include <linux/input.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <time.h>
#include <unistd.h>
#include <wayland-server.h>
#include "xdg-shell.h"
#include "xdg-decoration-unstable-v1.h"

typedef struct wl_client Client;
typedef struct wl_resource Res;

#define LOG(fmt, ...) fprintf(stderr, "OS162_WM " fmt "\n", __VA_ARGS__)

enum {
    WIDTH = 1024,
    HEIGHT = 600,
    BAR = 26,
    CLOSE = 26,
    MAX_WINS = 8,
};
#define BG_COLOR     0xff182538u
#define BAR_ACTIVE   0xff2a5caau
#define BAR_INACTIVE 0xff3d495cu
#define CLOSE_COLOR  0xffbd4840u

static struct wl_display *display;
static int fb, mouse, px = WIDTH / 2, py = HEIGHT / 2;
static bool down, dirty;
static struct wl_list pointers, outputs;
static uint32_t pixels[HEIGHT][WIDTH], scanout[HEIGHT][WIDTH];

struct surface {
    Res *wl, *xdg, *top, *dec, *buffer;
    struct wl_listener lost_buffer;
    struct wl_list callbacks;
    uint32_t win_id, configure, frames, pending_ack;
    pid_t pid;
    uid_t uid;
    bool attached, mapped, entered, close_pressed, is_notes;
    int slot;
    int x, y, w, h;
    uint32_t *backing;
    size_t backing_cap;
};

static struct surface *wins[MAX_WINS];
static int nwins = 0;
static struct surface *focused = NULL;
static struct surface *pointer_win = NULL;
static struct surface *close_target = NULL;
static uint32_t next_win_id = 0;

static uint32_t serial(void) { return wl_display_next_serial(display); }
static uint32_t now_ms(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (uint32_t)(t.tv_sec * 1000u + t.tv_nsec / 1000000);
}
static void fatal(const char *what) {
    LOG("failed=%s errno=%d", what, errno);
    exit(1);
}
static int limit(int x, int max) { return x < 0 ? 0 : x > max ? max : x; }

static void recompose(void) {
    for (int y = 0; y < HEIGHT; ++y)
        for (int x = 0; x < WIDTH; ++x)
            pixels[y][x] = BG_COLOR;

    for (int i = 0; i < nwins; ++i) {
        struct surface *s = wins[i];
        if (!s || !s->mapped || !s->backing || s->w <= 0 || s->h <= 0) continue;
        bool is_foc = (s == focused);
        uint32_t bar_col = is_foc ? BAR_ACTIVE : BAR_INACTIVE;
        for (int y = 0; y < BAR; ++y) {
            int dy = s->y - BAR + y;
            if (dy < 0 || dy >= HEIGHT) continue;
            for (int x = 0; x < s->w; ++x) {
                int sx = s->x + x;
                if (sx < 0 || sx >= WIDTH) continue;
                int dx = s->w - 1 - x;
                uint32_t col = (dx < CLOSE) ? CLOSE_COLOR : bar_col;
                if (y >= 7 && y < BAR - 7 && (dx == y || dx == BAR - 1 - y))
                    col = 0xffffffff;
                pixels[dy][sx] = col;
            }
        }
        for (int y = 0; y < s->h; ++y) {
            int dy = s->y + y;
            if (dy < 0 || dy >= HEIGHT) continue;
            int copy_w = s->w;
            if (s->x + copy_w > WIDTH) copy_w = WIDTH - s->x;
            if (copy_w > 0)
                memcpy(&pixels[dy][s->x], &s->backing[(size_t)y * (size_t)s->w], (size_t)copy_w * 4);
        }
    }
    dirty = true;
}

static void paint(void) {
    if (!dirty) return;
    memcpy(scanout, pixels, sizeof pixels);
    for (int y = 0; y < 14 && py + y < HEIGHT; ++y)
        for (int x = 0; x <= y / 2 && px + x < WIDTH; ++x)
            scanout[py + y][px + x] = (x == 0 || x == y / 2 || y == 13) ? 0xff000000 : 0xffffffff;
    if (pwrite(fb, scanout, sizeof scanout, 0) != (ssize_t)sizeof scanout)
        fatal("fb-write");
    dirty = false;
}

static Res *create(Client *c, const struct wl_interface *iface, int version,
                   uint32_t id, const void *impl, void *data, wl_resource_destroy_func_t end) {
    Res *r = wl_resource_create(c, iface, version, id);
    if (!r) {
        wl_client_post_no_memory(c);
        return NULL;
    }
    wl_resource_set_implementation(r, impl, data, end);
    return r;
}
static void destroy(Client *c, Res *r) { wl_resource_destroy(r); }
static void unlist(Res *r) { wl_list_remove(wl_resource_get_link(r)); }
static void ignore_rect(Client *c, Res *r, int32_t x, int32_t y, int32_t w, int32_t h) {}
static void ignore_int(Client *c, Res *r, int32_t value) {}
static void ignore_uint(Client *c, Res *r, uint32_t value) {}
static void ignore_object(Client *c, Res *r, Res *object) {}
static void ignore_size(Client *c, Res *r, int32_t w, int32_t h) {}
static void ignore_str(Client *c, Res *r, const char *s) {}
static void ignore(Client *c, Res *r) {}

static void pointer_frame(Res *p) {
    if (wl_resource_get_version(p) >= WL_POINTER_FRAME_SINCE_VERSION)
        wl_pointer_send_frame(p);
}

static bool inside_body(struct surface *s, int x, int y) {
    return x >= s->x && x < s->x + s->w && y >= s->y && y < s->y + s->h;
}
static bool inside_frame(struct surface *s, int x, int y) {
    return x >= s->x && x < s->x + s->w && y >= s->y - BAR && y < s->y + s->h;
}
static bool inside_close(struct surface *s, int x, int y) {
    return x >= s->x + s->w - CLOSE && x < s->x + s->w && y >= s->y - BAR && y < s->y;
}

static struct surface *hit_test(int x, int y) {
    for (int i = nwins - 1; i >= 0; --i) {
        if (wins[i] && wins[i]->mapped && inside_frame(wins[i], x, y))
            return wins[i];
    }
    return NULL;
}

static void raise_and_focus(struct surface *s) {
    if (!s || !s->mapped) return;
    int idx = -1;
    for (int i = 0; i < nwins; ++i) {
        if (wins[i] == s) { idx = i; break; }
    }
    if (idx >= 0 && idx < nwins - 1) {
        for (int j = idx; j < nwins - 1; ++j)
            wins[j] = wins[j + 1];
        wins[nwins - 1] = s;
    }
    if (focused != s) {
        focused = s;
        LOG("focus win=%u slot=%d pid=%d", s->win_id, s->slot, (int)s->pid);
        recompose();
    }
}

static void send_leave(struct surface *s) {
    if (!s || !s->wl || !s->entered) return;
    Res *p;
    wl_resource_for_each(p, &pointers) {
        if (wl_resource_get_client(p) == wl_resource_get_client(s->wl)) {
            wl_pointer_send_leave(p, serial(), s->wl);
            pointer_frame(p);
        }
    }
    s->entered = false;
}

static void send_input(bool moved, int button) {
    if (close_target) {
        if (button == 0) {
            struct surface *ct = close_target;
            close_target = NULL;
            ct->close_pressed = false;
            if (ct->mapped && ct->top && inside_close(ct, px, py)) {
                LOG("close win=%u slot=%d pid=%d x=%d y=%d", ct->win_id, ct->slot, (int)ct->pid, px, py);
                xdg_toplevel_send_close(ct->top);
            } else {
                LOG("close_cancel win=%u x=%d y=%d", ct->win_id, px, py);
            }
        }
        return;
    }

    struct surface *hit = hit_test(px, py);
    if (button == 1 && hit) {
        if (inside_close(hit, px, py)) {
            hit->close_pressed = true;
            close_target = hit;
            return;
        }
        raise_and_focus(hit);
    }

    struct surface *body_hit = (hit && inside_body(hit, px, py)) ? hit : NULL;
    if (pointer_win && pointer_win != body_hit) {
        send_leave(pointer_win);
        pointer_win = NULL;
    }

    if (body_hit && body_hit->wl) {
        pointer_win = body_hit;
        Res *p;
        wl_fixed_t lx = wl_fixed_from_int(px - body_hit->x);
        wl_fixed_t ly = wl_fixed_from_int(py - body_hit->y);
        wl_resource_for_each(p, &pointers) {
            if (wl_resource_get_client(p) != wl_resource_get_client(body_hit->wl)) continue;
            if (!body_hit->entered)
                wl_pointer_send_enter(p, serial(), body_hit->wl, lx, ly);
            if (moved)
                wl_pointer_send_motion(p, now_ms(), lx, ly);
            if (button != -1)
                wl_pointer_send_button(p, serial(), now_ms(), BTN_LEFT, button);
            pointer_frame(p);
        }
        body_hit->entered = true;
    }
}

static void read_mouse(void) {
    struct input_event events[32];
    for (unsigned pass = 0; pass < 8; ++pass) {
        ssize_t n = read(mouse, events, sizeof events);
        if (n < 0 && (errno == EAGAIN || errno == EINTR)) break;
        if (n <= 0 || n % sizeof *events) fatal("input-read");
        for (size_t i = 0; i < (size_t)n / sizeof *events; ++i) {
            struct input_event *e = &events[i];
            int x = px, y = py;
            if (e->type == EV_REL && e->code == REL_X) x += e->value;
            if (e->type == EV_REL && e->code == REL_Y) y += e->value;
            if (e->type == EV_ABS && e->code == ABS_X) x = (e->value * WIDTH) / 32768;
            if (e->type == EV_ABS && e->code == ABS_Y) y = (e->value * HEIGHT) / 32768;
            x = limit(x, WIDTH - 1);
            y = limit(y, HEIGHT - 1);
            if (x != px || y != py) {
                px = x; py = y; dirty = true;
                send_input(true, -1);
            }
            if (e->type == EV_KEY && e->code == BTN_LEFT && (e->value != 0) != down) {
                down = e->value != 0;
                LOG("button=%d x=%d y=%d", down, px, py);
                send_input(false, down);
            }
        }
    }
}

static void cursor(Client *c, Res *r, uint32_t seq, Res *surface, int32_t x, int32_t y) {}
static const struct wl_pointer_interface pointer_impl = {
    .set_cursor = cursor, .release = destroy
};
static void get_pointer(Client *c, Res *seat, uint32_t id) {
    Res *p = create(c, &wl_pointer_interface, wl_resource_get_version(seat), id,
                    &pointer_impl, NULL, unlist);
    if (!p) return;
    wl_list_insert(&pointers, wl_resource_get_link(p));
}
static const struct wl_seat_interface seat_impl = {
    .get_pointer = get_pointer, .release = destroy
};
static void seat_bind(Client *c, void *data, uint32_t v, uint32_t id) {
    Res *r = create(c, &wl_seat_interface, v, id, &seat_impl, NULL, NULL);
    if (!r) return;
    wl_seat_send_capabilities(r, WL_SEAT_CAPABILITY_POINTER);
    if (v >= 2) wl_seat_send_name(r, "seat0");
}
static const struct wl_output_interface output_impl = { .release = destroy };
static void output_bind(Client *c, void *data, uint32_t v, uint32_t id) {
    Res *r = create(c, &wl_output_interface, v, id, &output_impl, NULL, unlist);
    if (!r) return;
    wl_list_insert(&outputs, wl_resource_get_link(r));
    wl_output_send_geometry(r, 0, 0, 271, 159, WL_OUTPUT_SUBPIXEL_UNKNOWN,
                            "QEMU", "fb0", WL_OUTPUT_TRANSFORM_NORMAL);
    wl_output_send_mode(r, WL_OUTPUT_MODE_CURRENT | WL_OUTPUT_MODE_PREFERRED,
                        WIDTH, HEIGHT, 60000);
    if (v >= 2) { wl_output_send_scale(r, 1); wl_output_send_done(r); }
}

static int alloc_slot(void) {
    for (int slot = 0; slot < MAX_WINS; ++slot) {
        bool used = false;
        for (int i = 0; i < nwins; ++i) {
            if (wins[i] && wins[i]->slot == slot) { used = true; break; }
        }
        if (!used) return slot;
    }
    return 0;
}

static void hide(struct surface *s) {
    if (!s || !s->mapped) return;
    s->mapped = false;
    s->entered = false;
    if (pointer_win == s) pointer_win = NULL;
    if (close_target == s) close_target = NULL;
    int idx = -1;
    for (int i = 0; i < nwins; ++i) {
        if (wins[i] == s) { idx = i; break; }
    }
    if (idx >= 0) {
        for (int j = idx; j < nwins - 1; ++j)
            wins[j] = wins[j + 1];
        wins[--nwins] = NULL;
    }
    if (focused == s)
        focused = (nwins > 0) ? wins[nwins - 1] : NULL;
    free(s->backing);
    s->backing = NULL;
    s->backing_cap = 0;
    recompose();
    paint();
    LOG("unmapped win=%u slot=%d pid=%d frames=%u remaining=%d",
        s->win_id, s->slot, (int)s->pid, s->frames, nwins);
}

static void drop_buffer(struct wl_listener *l, void *data) {
    struct surface *s = wl_container_of(l, s, lost_buffer);
    wl_list_remove(&l->link);
    s->buffer = NULL;
}

static void resource_gone(Res *r) {
    struct surface *s = wl_resource_get_user_data(r);
    if (s->wl == r) {
        hide(s);
        s->wl = NULL;
        if (s->buffer) drop_buffer(&s->lost_buffer, NULL);
        while (!wl_list_empty(&s->callbacks))
            wl_resource_destroy(wl_resource_from_link(s->callbacks.next));
    }
    if (s->top == r) { hide(s); s->top = NULL; }
    if (s->dec == r) s->dec = NULL;
    if (s->xdg == r) s->xdg = NULL;
    if (!s->wl && !s->xdg && !s->top && !s->dec) {
        free(s->backing);
        free(s);
    }
}

static void attach(Client *c, Res *r, Res *buf, int32_t x, int32_t y) {
    struct surface *s = wl_resource_get_user_data(r);
    if (s->buffer) drop_buffer(&s->lost_buffer, NULL);
    s->attached = true;
    s->buffer = buf;
    s->lost_buffer.notify = drop_buffer;
    if (buf) wl_resource_add_destroy_listener(buf, &s->lost_buffer);
}

static void frame(Client *c, Res *r, uint32_t id) {
    struct surface *s = wl_resource_get_user_data(r);
    Res *cb = create(c, &wl_callback_interface, 1, id, NULL, NULL, unlist);
    if (cb) wl_list_insert(s->callbacks.prev, wl_resource_get_link(cb));
}

static void draw(struct surface *s, struct wl_shm_buffer *shm) {
    int w = wl_shm_buffer_get_width(shm), h = wl_shm_buffer_get_height(shm);
    int stride = wl_shm_buffer_get_stride(shm);
    uint32_t format = wl_shm_buffer_get_format(shm);
    if (w <= 0 || h <= 0 || w > stride / 4 ||
        (format != WL_SHM_FORMAT_ARGB8888 && format != WL_SHM_FORMAT_XRGB8888)) {
        wl_resource_post_error(s->wl, WL_SURFACE_ERROR_INVALID_SIZE, "unsupported shm layout");
        return;
    }

    bool first_map = !s->mapped;
    if (first_map) {
        if (nwins >= MAX_WINS) fatal("too-many-windows");
        s->win_id = ++next_win_id;
        int want_slot = s->is_notes ? 1 : 0;
        bool want_used = false;
        for (int i = 0; i < nwins; ++i) {
            if (wins[i] && wins[i]->slot == want_slot) { want_used = true; break; }
        }
        s->slot = want_used ? alloc_slot() : want_slot;
        gid_t gid;
        wl_client_get_credentials(wl_resource_get_client(s->wl), &s->pid, &s->uid, &gid);
        wins[nwins++] = s;
        s->mapped = true;
        focused = s;
    }

    int max_w = 480;
    int max_h = HEIGHT - BAR - 16;
    s->w = limit(w, max_w);
    s->h = limit(h, max_h);
    if (s->slot == 0) {
        s->x = 16;
        s->y = BAR + 10;
    } else if (s->slot == 1) {
        s->x = 528;
        s->y = BAR + 10;
    } else {
        s->x = 64 + (s->slot - 2) * 32;
        s->y = BAR + 24 + (s->slot - 2) * 24;
    }

    size_t need = (size_t)s->w * (size_t)s->h;
    if (need > s->backing_cap) {
        uint32_t *nb = realloc(s->backing, need * sizeof(uint32_t));
        if (!nb) fatal("oom-backing");
        s->backing = nb;
        s->backing_cap = need;
    }

    wl_shm_buffer_begin_access(shm);
    const uint8_t *data = wl_shm_buffer_get_data(shm);
    for (int y = 0; y < s->h; ++y)
        memcpy(&s->backing[(size_t)y * (size_t)s->w], data + (size_t)y * (size_t)stride, (size_t)s->w * 4);
    wl_shm_buffer_end_access(shm);

    recompose();
    paint();
    ++s->frames;

    if (first_map) {
        Res *out;
        wl_resource_for_each(out, &outputs)
            if (wl_resource_get_client(out) == wl_resource_get_client(s->wl))
                wl_surface_send_enter(s->wl, out);
        send_input(true, -1);
    }
    if (s->frames <= 64) {
        LOG("frame=%u win=%u slot=%d pid=%d uid=%u x=%d y=%d width=%d height=%d close=%d,%d",
            s->frames, s->win_id, s->slot, (int)s->pid, (unsigned)s->uid,
            s->x, s->y, s->w, s->h, s->x + s->w - CLOSE / 2, s->y - BAR / 2);
    }
}

static void commit(Client *c, Res *r) {
    struct surface *s = wl_resource_get_user_data(r);
    if (s->top && s->xdg && !s->configure) {
        if (s->dec)
            zxdg_toplevel_decoration_v1_send_configure(s->dec,
                ZXDG_TOPLEVEL_DECORATION_V1_MODE_SERVER_SIDE);
        uint32_t state = XDG_TOPLEVEL_STATE_ACTIVATED;
        struct wl_array states = {sizeof state, sizeof state, &state};
        xdg_toplevel_send_configure(s->top, 0, 0, &states);
        s->configure = serial();
        xdg_surface_send_configure(s->xdg, s->configure);
    }
    if (s->attached && !s->buffer) hide(s);
    s->attached = false;
    if (s->buffer) {
        if (s->top) {
            struct wl_shm_buffer *shm = wl_shm_buffer_get(s->buffer);
            if (!shm || s->pending_ack != s->configure) {
                wl_resource_post_error(r, WL_SURFACE_ERROR_INVALID_SIZE, "expected configured wl_shm");
                return;
            }
            draw(s, shm);
        }
        wl_buffer_send_release(s->buffer);
        drop_buffer(&s->lost_buffer, NULL);
    }
    while (!wl_list_empty(&s->callbacks)) {
        Res *cb = wl_resource_from_link(s->callbacks.next);
        wl_callback_send_done(cb, now_ms());
        wl_resource_destroy(cb);
    }
}

static const struct wl_surface_interface surface_impl = {
    .destroy = destroy, .attach = attach, .damage = ignore_rect, .frame = frame,
    .set_opaque_region = ignore_object, .set_input_region = ignore_object, .commit = commit,
    .set_buffer_transform = ignore_int, .set_buffer_scale = ignore_int, .damage_buffer = ignore_rect
};
static void new_surface(Client *c, Res *parent, uint32_t id) {
    struct surface *s = calloc(1, sizeof *s);
    if (!s) { wl_client_post_no_memory(c); return; }
    wl_list_init(&s->callbacks);
    s->slot = -1;
    s->wl = create(c, &wl_surface_interface, wl_resource_get_version(parent), id,
                   &surface_impl, s, resource_gone);
    if (!s->wl) free(s);
}
static const struct wl_region_interface region_impl = {
    .destroy = destroy, .add = ignore_rect, .subtract = ignore_rect
};
static void new_region(Client *c, Res *r, uint32_t id) {
    create(c, &wl_region_interface, 1, id, &region_impl, NULL, NULL);
}
static const struct wl_compositor_interface compositor_impl = {
    .create_surface = new_surface, .create_region = new_region
};
static void compositor_bind(Client *c, void *data, uint32_t v, uint32_t id) {
    create(c, &wl_compositor_interface, v, id, &compositor_impl, NULL, NULL);
}

static void top_set_title(Client *c, Res *r, const char *title) {
    struct surface *s = wl_resource_get_user_data(r);
    if (title && strcmp(title, "NotesPad") == 0)
        s->is_notes = true;
}

static const struct xdg_toplevel_interface top_impl = {
    .destroy = destroy, .set_parent = ignore_object, .set_title = top_set_title,
    .set_app_id = ignore_str, .set_min_size = ignore_size, .set_max_size = ignore_size,
    .set_maximized = ignore, .unset_maximized = ignore, .set_fullscreen = ignore_object,
    .unset_fullscreen = ignore, .set_minimized = ignore
};
static void top(Client *c, Res *r, uint32_t id) {
    struct surface *s = wl_resource_get_user_data(r);
    if (s->top) { wl_resource_post_error(r, XDG_SURFACE_ERROR_ALREADY_CONSTRUCTED, "role"); return; }
    s->top = create(c, &xdg_toplevel_interface, wl_resource_get_version(r), id,
                    &top_impl, s, resource_gone);
}
static void ack(Client *c, Res *r, uint32_t seq) {
    struct surface *s = wl_resource_get_user_data(r);
    s->pending_ack = seq;
}
static const struct xdg_surface_interface xdg_impl = {
    .destroy = destroy, .get_toplevel = top, .set_window_geometry = ignore_rect, .ack_configure = ack
};
static void xdg(Client *c, Res *r, uint32_t id, Res *wl) {
    struct surface *s = wl_resource_get_user_data(wl);
    if (s->xdg) { wl_resource_post_error(r, XDG_WM_BASE_ERROR_ROLE, "existing role"); return; }
    s->xdg = create(c, &xdg_surface_interface, wl_resource_get_version(r), id,
                    &xdg_impl, s, resource_gone);
}
static const struct xdg_wm_base_interface wm_impl = {
    .destroy = destroy, .get_xdg_surface = xdg, .pong = ignore_uint
};
static void wm_bind(Client *c, void *data, uint32_t v, uint32_t id) {
    create(c, &xdg_wm_base_interface, v, id, &wm_impl, NULL, NULL);
}
static const struct zxdg_toplevel_decoration_v1_interface dec_impl = {
    .destroy = destroy, .set_mode = ignore_uint, .unset_mode = ignore
};
static void dec(Client *c, Res *r, uint32_t id, Res *toplevel) {
    struct surface *s = wl_resource_get_user_data(toplevel);
    if (s->dec) { wl_resource_post_error(r, 0, "existing decoration"); return; }
    s->dec = create(c, &zxdg_toplevel_decoration_v1_interface, 1, id, &dec_impl, s, resource_gone);
}
static const struct zxdg_decoration_manager_v1_interface manager_impl = {
    .destroy = destroy, .get_toplevel_decoration = dec
};
static void decor_bind(Client *c, void *data, uint32_t v, uint32_t id) {
    create(c, &zxdg_decoration_manager_v1_interface, v, id, &manager_impl, NULL, NULL);
}

#define GLOBAL(iface, version, bind) do { \
    if (!wl_global_create(display, &iface##_interface, version, NULL, bind)) fatal(#iface); \
} while (0)

int main(void) {
    signal(SIGPIPE, SIG_IGN);
    setvbuf(stderr, NULL, _IONBF, 0);
    if (!getenv("XDG_RUNTIME_DIR")) setenv("XDG_RUNTIME_DIR", "/tmp/os162-runtime", 1);
    const char *name = getenv("WAYLAND_DISPLAY");
    if (!name) name = "wayland-0";
    const char *input_dev = getenv("OS159_INPUT_DEV");
    if (!input_dev) input_dev = "/dev/input/event0";
    fb = open("/dev/fb0", O_RDWR | O_CLOEXEC);
    if (fb < 0) fatal("fb-open");
    struct fb_var_screeninfo info;
    struct fb_fix_screeninfo fix;
    if (ioctl(fb, FBIOGET_VSCREENINFO, &info) || ioctl(fb, FBIOGET_FSCREENINFO, &fix))
        fatal("fb-ioctl");
    if (info.xres != WIDTH || info.yres != HEIGHT || info.bits_per_pixel != 32 ||
        fix.line_length != WIDTH * 4) fatal("fb-mode");
    mouse = open(input_dev, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    if (mouse < 0) fatal("mouse-open");
    wl_list_init(&pointers);
    wl_list_init(&outputs);
    display = wl_display_create();
    if (!display) fatal("wl-display");
    if (wl_display_init_shm(display) < 0) fatal("wl-shm");
    GLOBAL(wl_compositor, 4, compositor_bind);
    GLOBAL(xdg_wm_base, 3, wm_bind);
    GLOBAL(zxdg_decoration_manager_v1, 1, decor_bind);
    GLOBAL(wl_seat, 7, seat_bind);
    GLOBAL(wl_output, 3, output_bind);
    if (wl_display_add_socket(display, name) < 0) fatal("wl-socket");
    recompose();
    paint();
    LOG("ready socket=%s pid=%d uid=%u w=%u h=%u input=%s",
        name, (int)getpid(), (unsigned)getuid(), info.xres, info.yres, input_dev);
    struct wl_event_loop *loop = wl_display_get_event_loop(display);
    for (;;) {
        if (wl_event_loop_dispatch(loop, nwins > 0 ? 20 : 100) < 0 && errno != EINTR) fatal("dispatch");
        read_mouse();
        paint();
        wl_display_flush_clients(display);
    }
}
