/* PLAN-159 (K-05 D). Guest-only, single-window ARM64 Wayland compositor for fbdev and evdev.
 * Adapted from experiments/zcore/display/compositor.c (PLAN-127). */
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
#define LOG(fmt, ...) fprintf(stderr, "OS159_DISPLAY " fmt "\n", __VA_ARGS__)
enum { WIDTH = 800, HEIGHT = 600, BAR = 26, CLOSE = 26 };
static struct wl_display *display;
static int fb, mouse, px = WIDTH / 2, py = HEIGHT / 2;
static bool down, dirty;
static struct wl_list pointers, outputs;
static uint32_t pixels[HEIGHT][WIDTH], scanout[HEIGHT][WIDTH];

struct surface {
    Res *wl, *xdg, *top, *dec, *buffer;
    struct wl_listener lost_buffer;
    struct wl_list callbacks;
    uint32_t configure, frames, pending_ack;
    bool attached, entered, close_pressed;
    int x, y, w, h;
};
static struct surface *active;
static uint32_t serial(void) { return wl_display_next_serial(display); }
static uint32_t now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (uint32_t)(t.tv_sec * 1000u + t.tv_nsec / 1000000);
}
static void fatal(const char *what) {
    LOG("failed=%s errno=%d", what, errno);
    exit(1);
}
static int limit(int x, int max) { return x < 0 ? 0 : x > max ? max : x; }
static void blank(void) {
    for (int y = 0; y < HEIGHT; ++y)
        for (int x = 0; x < WIDTH; ++x) pixels[y][x] = 0xff182538;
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
static bool inside(struct surface *s) {
    return px >= s->x && px < s->x + s->w && py >= s->y && py < s->y + s->h;
}
static void send_input(bool moved, int button) {
    struct surface *s = active;
    if (!s || !s->wl || !s->top) return;
    bool over = inside(s);
    bool on_close = px >= s->x + s->w - CLOSE && px < s->x + s->w &&
                    py >= s->y - BAR && py < s->y;
    if (button == 1 && on_close) s->close_pressed = true;
    if (s->close_pressed) {
        if (button == 0) {
            s->close_pressed = false;
            if (on_close) {
                LOG("close x=%d y=%d", px, py);
                xdg_toplevel_send_close(s->top);
            } else {
                LOG("close_cancel x=%d y=%d", px, py);
            }
        }
        return;
    }
    Res *p;
    wl_resource_for_each(p, &pointers) {
        if (wl_resource_get_client(p) != wl_resource_get_client(s->wl)) continue;
        if (over) {
            wl_fixed_t x = wl_fixed_from_int(px - s->x), y = wl_fixed_from_int(py - s->y);
            if (!s->entered) wl_pointer_send_enter(p, serial(), s->wl, x, y);
            if (moved) wl_pointer_send_motion(p, now(), x, y);
            if (button != -1)
                wl_pointer_send_button(p, serial(), now(), BTN_LEFT, button);
            pointer_frame(p);
        } else if (s->entered) {
            wl_pointer_send_leave(p, serial(), s->wl);
            pointer_frame(p);
        }
    }
    s->entered = over;
}
static void read_mouse(void) {
    struct input_event events[32];
    for (unsigned pass = 0; pass < 8; pass++) {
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
    if (active && wl_resource_get_client(active->wl) == c && inside(active)) {
        wl_pointer_send_enter(p, serial(), active->wl,
            wl_fixed_from_int(px - active->x), wl_fixed_from_int(py - active->y));
        pointer_frame(p);
        active->entered = true;
    }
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
    wl_output_send_geometry(r, 0, 0, 212, 159, WL_OUTPUT_SUBPIXEL_UNKNOWN,
                            "QEMU", "fb0", WL_OUTPUT_TRANSFORM_NORMAL);
    wl_output_send_mode(r, WL_OUTPUT_MODE_CURRENT | WL_OUTPUT_MODE_PREFERRED,
                        WIDTH, HEIGHT, 60000);
    if (v >= 2) { wl_output_send_scale(r, 1); wl_output_send_done(r); }
}

static void hide(struct surface *s) {
    if (active == s) {
        active = NULL; blank();
        s->entered = false;
        LOG("unmapped frames=%u", s->frames);
    }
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
    if (!s->wl && !s->xdg && !s->top && !s->dec) free(s);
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
    bool mapped = active == s;
    s->w = limit(w, WIDTH);
    s->h = limit(h, HEIGHT - BAR);
    s->x = (WIDTH - s->w) / 2;
    s->y = BAR + (HEIGHT - BAR - s->h) / 2;
    blank();
    for (int y = 0; y < BAR; y++) {
        for (int x = 0; x < s->w; x++) {
            int dx = s->w - 1 - x;
            uint32_t color = dx < CLOSE ? 0xffbd4840 : 0xff304462;
            if (y >= 7 && y < BAR - 7 && (dx == y || dx == BAR - 1 - y)) color = 0xffffffff;
            pixels[s->y - BAR + y][s->x + x] = color;
        }
    }
    wl_shm_buffer_begin_access(shm);
    const uint8_t *data = wl_shm_buffer_get_data(shm);
    for (int y = 0; y < s->h; ++y)
        memcpy(&pixels[s->y + y][s->x], data + (size_t)y * stride, (size_t)s->w * 4);
    wl_shm_buffer_end_access(shm);
    active = s;
    paint();
    ++s->frames;
    if (!mapped) {
        Res *out;
        wl_resource_for_each(out, &outputs)
            if (wl_resource_get_client(out) == wl_resource_get_client(s->wl))
                wl_surface_send_enter(s->wl, out);
        send_input(true, -1);
    }
    if (s->frames <= 32) {
        pid_t pid; uid_t uid; gid_t gid;
        wl_client_get_credentials(wl_resource_get_client(s->wl), &pid, &uid, &gid);
        LOG("frame=%u pid=%d uid=%u x=%d y=%d width=%d height=%d close=%d,%d",
            s->frames, pid, uid, s->x, s->y, w, h, s->x + s->w - CLOSE / 2, s->y - BAR / 2);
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
        LOG("configure=%u", s->configure);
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
        wl_callback_send_done(cb, now());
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

static const struct xdg_toplevel_interface top_impl = {
    .destroy = destroy, .set_parent = ignore_object, .set_title = ignore_str,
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
    if (!getenv("XDG_RUNTIME_DIR")) setenv("XDG_RUNTIME_DIR", "/tmp/os159-runtime", 1);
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
    blank(); paint();
    LOG("ready socket=%s pid=%d uid=%u w=%u h=%u input=%s",
        name, getpid(), getuid(), info.xres, info.yres, input_dev);
    struct wl_event_loop *loop = wl_display_get_event_loop(display);
    for (;;) {
        if (wl_event_loop_dispatch(loop, 20) < 0 && errno != EINTR) fatal("dispatch");
        read_mouse();
        paint();
        wl_display_flush_clients(display);
    }
}
