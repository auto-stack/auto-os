/* PLAN-165 (Track 2 Phase 2). Wayland XKB keyboard + wl_data_device_manager clipboard client.
 * Linked against frozen Nix libxkbcommon-1.13.1 and libwayland-client.
 *
 * Roles:
 *   --sender   (Slot 0, app_id=clip_a): decodes real XKB v1 keymap + evdev keys into UTF-8 text;
 *              on Enter/Return, publishes text/plain;charset=utf-8 clipboard via wl_data_source
 *              and fulfills wl_data_source::send over kernel pipe fd.
 *   --receiver (Slot 1, app_id=clip_b): verifies XKB v1 keymap; on focus + wl_data_device::selection,
 *              receives text/plain;charset=utf-8 via wl_data_offer::receive pipe fd and repaints.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
#include <wayland-client.h>
#include <xkbcommon/xkbcommon.h>
#include "xdg-shell.h"

static struct wl_compositor *g_comp;
static struct wl_shm *g_shm;
static struct wl_seat *g_seat;
static struct wl_data_device_manager *g_ddm;
static struct xdg_wm_base *g_wm;
static struct wl_keyboard *g_kbd;
static struct wl_data_device *g_ddev;
static struct wl_data_source *g_src;
static struct wl_surface *g_surf;
static struct wl_buffer *g_buf;
static uint32_t *g_px;
static int g_w = 420, g_h = 260;

static struct xkb_context *g_xkb_ctx;
static struct xkb_keymap *g_xkb_map;
static struct xkb_state *g_xkb_state;

static const char *g_role = "sender";
static volatile sig_atomic_t g_stop = 0;
static bool g_configured = false;
static uint32_t g_last_serial = 1;
static char g_typed[256];
static size_t g_typed_len = 0;
static bool g_published = false;
static bool g_received = false;
static bool g_offer_has_text = false;
static struct wl_display *g_dpy;

static void on_sig(int sig) { (void)sig; g_stop = 1; }

static void repaint(uint32_t fill_col, uint32_t border_col) {
    if (!g_px || !g_surf || !g_buf) return;
    for (int y = 0; y < g_h; ++y) {
        for (int x = 0; x < g_w; ++x) {
            bool b = (x < 8 || x >= g_w - 8 || y < 8 || y >= g_h - 8);
            g_px[(size_t)y * (size_t)g_w + (size_t)x] = b ? border_col : fill_col;
        }
    }
    wl_surface_attach(g_surf, g_buf, 0, 0);
    wl_surface_damage(g_surf, 0, 0, g_w, g_h);
    wl_surface_commit(g_surf);
    wl_display_flush(g_dpy);
}

/* ---- wl_data_source ---- */
static void ds_target(void *d, struct wl_data_source *s, const char *mime) { (void)d; (void)s; (void)mime; }
static void ds_send(void *d, struct wl_data_source *s, const char *mime, int32_t fd) {
    (void)d; (void)s;
    size_t off = 0;
    while (off < g_typed_len) {
        ssize_t w = write(fd, g_typed + off, g_typed_len - off);
        if (w <= 0) break;
        off += (size_t)w;
    }
    close(fd);
    printf("OS165_CLIP sent role=%s mime=%s len=%zu\n", g_role, mime ? mime : "", off);
}
static void ds_cancelled(void *d, struct wl_data_source *s) { (void)d; wl_data_source_destroy(s); if (g_src == s) g_src = NULL; }
static void ds_dnd_drop(void *d, struct wl_data_source *s) { (void)d; (void)s; }
static void ds_dnd_fin(void *d, struct wl_data_source *s) { (void)d; (void)s; }
static void ds_action(void *d, struct wl_data_source *s, uint32_t act) { (void)d; (void)s; (void)act; }
static const struct wl_data_source_listener ds_l = {
    .target = ds_target, .send = ds_send, .cancelled = ds_cancelled,
    .dnd_drop_performed = ds_dnd_drop, .dnd_finished = ds_dnd_fin, .action = ds_action,
};

/* ---- wl_data_offer ---- */
static void do_offer(void *d, struct wl_data_offer *o, const char *mime) {
    (void)d; (void)o;
    if (mime && strcmp(mime, "text/plain;charset=utf-8") == 0) g_offer_has_text = true;
}
static void do_src_acts(void *d, struct wl_data_offer *o, uint32_t a) { (void)d; (void)o; (void)a; }
static void do_act(void *d, struct wl_data_offer *o, uint32_t a) { (void)d; (void)o; (void)a; }
static const struct wl_data_offer_listener do_l = {
    .offer = do_offer, .source_actions = do_src_acts, .action = do_act,
};

/* ---- wl_data_device ---- */
static void dd_offer(void *d, struct wl_data_device *dev, struct wl_data_offer *offer) {
    (void)d; (void)dev;
    g_offer_has_text = false;
    wl_data_offer_add_listener(offer, &do_l, NULL);
}
static void dd_enter(void *d, struct wl_data_device *dev, uint32_t s, struct wl_surface *sf, wl_fixed_t x, wl_fixed_t y, struct wl_data_offer *o) {
    (void)d; (void)dev; (void)s; (void)sf; (void)x; (void)y; (void)o;
}
static void dd_leave(void *d, struct wl_data_device *dev) { (void)d; (void)dev; }
static void dd_motion(void *d, struct wl_data_device *dev, uint32_t t, wl_fixed_t x, wl_fixed_t y) { (void)d; (void)dev; (void)t; (void)x; (void)y; }
static void dd_drop(void *d, struct wl_data_device *dev) { (void)d; (void)dev; }
static void dd_selection(void *d, struct wl_data_device *dev, struct wl_data_offer *offer) {
    (void)d; (void)dev;
    if (!offer || strcmp(g_role, "receiver") != 0 || g_received || !g_offer_has_text) return;
    int fds[2];
    if (pipe(fds) != 0) return;
    wl_data_offer_receive(offer, "text/plain;charset=utf-8", fds[1]);
    close(fds[1]);
    wl_display_flush(g_dpy);

    char rbuf[256] = {0};
    size_t got = 0;
    while (got + 1 < sizeof rbuf) {
        ssize_t n = read(fds[0], rbuf + got, sizeof rbuf - 1 - got);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) break;
        got += (size_t)n;
    }
    close(fds[0]);
    rbuf[got] = '\0';
    g_received = true;
    repaint(0xffe9c46au, 0xff264653u);
    printf("OS165_CLIP received role=%s mime=text/plain;charset=utf-8 len=%zu text=%s\n", g_role, got, rbuf);
}
static const struct wl_data_device_listener dd_l = {
    .data_offer = dd_offer, .enter = dd_enter, .leave = dd_leave,
    .motion = dd_motion, .drop = dd_drop, .selection = dd_selection,
};

/* ---- wl_keyboard ---- */
static void kbd_keymap(void *d, struct wl_keyboard *k, uint32_t fmt, int32_t fd, uint32_t sz) {
    (void)d; (void)k;
    if (fmt != WL_KEYBOARD_KEYMAP_FORMAT_XKB_V1 || sz == 0) {
        close(fd);
        return;
    }
    char *map = mmap(NULL, sz, PROT_READ, MAP_PRIVATE, fd, 0);
    close(fd);
    if (map == MAP_FAILED) return;
    if (!g_xkb_ctx) g_xkb_ctx = xkb_context_new(XKB_CONTEXT_NO_FLAGS);
    if (g_xkb_map) xkb_keymap_unref(g_xkb_map);
    if (g_xkb_state) xkb_state_unref(g_xkb_state);
    g_xkb_map = xkb_keymap_new_from_string(g_xkb_ctx, map, XKB_KEYMAP_FORMAT_TEXT_V1, XKB_KEYMAP_COMPILE_NO_FLAGS);
    munmap(map, sz);
    if (g_xkb_map) {
        g_xkb_state = xkb_state_new(g_xkb_map);
        printf("OS165_XKB keymap_ok=1 role=%s size=%u\n", g_role, sz);
    } else {
        printf("OS165_XKB keymap_ok=0 role=%s size=%u\n", g_role, sz);
    }
}
static void kbd_enter(void *d, struct wl_keyboard *k, uint32_t ser, struct wl_surface *s, struct wl_array *keys) {
    (void)d; (void)k; (void)s; (void)keys;
    g_last_serial = ser;
    printf("OS165_XKB focus role=%s serial=%u\n", g_role, ser);
}
static void kbd_leave(void *d, struct wl_keyboard *k, uint32_t ser, struct wl_surface *s) { (void)d; (void)k; (void)ser; (void)s; }
static void kbd_key(void *d, struct wl_keyboard *k, uint32_t ser, uint32_t t, uint32_t key, uint32_t st) {
    (void)d; (void)k; (void)t;
    g_last_serial = ser;
    if (st != WL_KEYBOARD_KEY_STATE_PRESSED || !g_xkb_state || strcmp(g_role, "sender") != 0) return;
    xkb_keycode_t kc = key + 8;
    xkb_keysym_t sym = xkb_state_key_get_one_sym(g_xkb_state, kc);
    if (sym == XKB_KEY_Return) {
        g_typed[g_typed_len] = '\0';
        printf("OS165_XKB typed role=%s len=%zu text=%s\n", g_role, g_typed_len, g_typed);
        if (!g_published && g_ddm && g_ddev) {
            g_src = wl_data_device_manager_create_data_source(g_ddm);
            wl_data_source_add_listener(g_src, &ds_l, NULL);
            wl_data_source_offer(g_src, "text/plain;charset=utf-8");
            wl_data_device_set_selection(g_ddev, g_src, g_last_serial);
            g_published = true;
            repaint(0xff2a9d8fu, 0xffe9c46au);
            printf("OS165_CLIP published role=%s text=%s\n", g_role, g_typed);
        }
        return;
    }
    char utf8[16] = {0};
    int n = xkb_state_key_get_utf8(g_xkb_state, kc, utf8, sizeof utf8);
    if (n > 0 && utf8[0] >= 0x20 && g_typed_len + (size_t)n < sizeof g_typed - 1) {
        memcpy(g_typed + g_typed_len, utf8, (size_t)n);
        g_typed_len += (size_t)n;
        g_typed[g_typed_len] = '\0';
    }
}
static void kbd_mods(void *d, struct wl_keyboard *k, uint32_t ser, uint32_t dep, uint32_t lat, uint32_t lck, uint32_t grp) {
    (void)d; (void)k; (void)ser;
    if (g_xkb_state) xkb_state_update_mask(g_xkb_state, dep, lat, lck, 0, 0, grp);
}
static void kbd_rep(void *d, struct wl_keyboard *k, int32_t r, int32_t dl) { (void)d; (void)k; (void)r; (void)dl; }
static const struct wl_keyboard_listener kbd_l = {
    .keymap = kbd_keymap, .enter = kbd_enter, .leave = kbd_leave,
    .key = kbd_key, .modifiers = kbd_mods, .repeat_info = kbd_rep,
};

static void seat_caps(void *d, struct wl_seat *s, uint32_t caps) {
    (void)d;
    if ((caps & WL_SEAT_CAPABILITY_KEYBOARD) && !g_kbd) {
        g_kbd = wl_seat_get_keyboard(s);
        wl_keyboard_add_listener(g_kbd, &kbd_l, NULL);
    }
}
static void seat_name(void *d, struct wl_seat *s, const char *n) { (void)d; (void)s; (void)n; }
static const struct wl_seat_listener seat_l = { .capabilities = seat_caps, .name = seat_name };

static void wm_ping(void *d, struct xdg_wm_base *wm, uint32_t ser) { (void)d; xdg_wm_base_pong(wm, ser); }
static const struct xdg_wm_base_listener wm_l = { .ping = wm_ping };

static void reg_global(void *d, struct wl_registry *r, uint32_t name, const char *iface, uint32_t ver) {
    (void)d;
    if (strcmp(iface, wl_compositor_interface.name) == 0)
        g_comp = wl_registry_bind(r, name, &wl_compositor_interface, 4);
    else if (strcmp(iface, wl_shm_interface.name) == 0)
        g_shm = wl_registry_bind(r, name, &wl_shm_interface, 1);
    else if (strcmp(iface, wl_seat_interface.name) == 0) {
        g_seat = wl_registry_bind(r, name, &wl_seat_interface, ver < 5 ? ver : 5);
        wl_seat_add_listener(g_seat, &seat_l, NULL);
    } else if (strcmp(iface, wl_data_device_manager_interface.name) == 0) {
        g_ddm = wl_registry_bind(r, name, &wl_data_device_manager_interface, ver < 3 ? ver : 3);
    } else if (strcmp(iface, xdg_wm_base_interface.name) == 0) {
        g_wm = wl_registry_bind(r, name, &xdg_wm_base_interface, 2);
        xdg_wm_base_add_listener(g_wm, &wm_l, NULL);
    }
}
static void reg_rem(void *d, struct wl_registry *r, uint32_t n) { (void)d; (void)r; (void)n; }
static const struct wl_registry_listener reg_l = { .global = reg_global, .global_remove = reg_rem };

static void xdg_cfg(void *d, struct xdg_surface *s, uint32_t ser) { (void)d; xdg_surface_ack_configure(s, ser); g_configured = true; }
static const struct xdg_surface_listener xdg_l = { .configure = xdg_cfg };
static void top_cfg(void *d, struct xdg_toplevel *t, int32_t w, int32_t h, struct wl_array *st) { (void)d; (void)t; (void)w; (void)h; (void)st; }
static void top_close(void *d, struct xdg_toplevel *t) { (void)d; (void)t; g_stop = 1; }
static const struct xdg_toplevel_listener top_l = { .configure = top_cfg, .close = top_close };

int main(int argc, char **argv) {
    setvbuf(stdout, NULL, _IONBF, 0);
    setvbuf(stderr, NULL, _IONBF, 0);
    signal(SIGTERM, on_sig);
    signal(SIGINT, on_sig);
    signal(SIGPIPE, SIG_IGN);

    for (int i = 1; i < argc; ++i) {
        if (strcmp(argv[i], "--sender") == 0) g_role = "sender";
        else if (strcmp(argv[i], "--receiver") == 0) g_role = "receiver";
    }

    g_dpy = wl_display_connect(NULL);
    if (!g_dpy) return 2;
    struct wl_registry *reg = wl_display_get_registry(g_dpy);
    wl_registry_add_listener(reg, &reg_l, NULL);
    wl_display_roundtrip(g_dpy);
    if (!g_comp || !g_shm || !g_seat || !g_ddm || !g_wm) return 3;

    g_ddev = wl_data_device_manager_get_data_device(g_ddm, g_seat);
    wl_data_device_add_listener(g_ddev, &dd_l, NULL);
    wl_display_roundtrip(g_dpy);

    g_surf = wl_compositor_create_surface(g_comp);
    struct xdg_surface *xs = xdg_wm_base_get_xdg_surface(g_wm, g_surf);
    xdg_surface_add_listener(xs, &xdg_l, NULL);
    struct xdg_toplevel *top = xdg_surface_get_toplevel(xs);
    xdg_toplevel_add_listener(top, &top_l, NULL);
    const char *aid = (strcmp(g_role, "sender") == 0) ? "clip_a" : "clip_b";
    xdg_toplevel_set_app_id(top, aid);
    xdg_toplevel_set_title(top, aid);
    wl_surface_commit(g_surf);

    while (!g_configured && !g_stop) {
        if (wl_display_dispatch(g_dpy) < 0) break;
    }

    size_t sz = (size_t)g_w * (size_t)g_h * 4u;
    char tmpl[128];
    snprintf(tmpl, sizeof tmpl, "%s/os165-tc-%d-XXXXXX",
             getenv("XDG_RUNTIME_DIR") ? getenv("XDG_RUNTIME_DIR") : "/tmp", (int)getpid());
    int fd = mkstemp(tmpl);
    if (fd < 0) return 4;
    unlink(tmpl);
    if (ftruncate(fd, (off_t)sz) != 0) return 5;
    g_px = mmap(NULL, sz, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (g_px == MAP_FAILED) return 6;

    struct wl_shm_pool *pool = wl_shm_create_pool(g_shm, fd, (int32_t)sz);
    g_buf = wl_shm_pool_create_buffer(pool, 0, g_w, g_h, g_w * 4, WL_SHM_FORMAT_XRGB8888);
    if (strcmp(g_role, "sender") == 0) repaint(0xff264653u, 0xff2a9d8fu);
    else repaint(0xff3d405bu, 0xffe07a5fu);
    wl_display_roundtrip(g_dpy);

    printf("OS165_TC mapped role=%s pid=%d\n", g_role, (int)getpid());
    while (!g_stop) {
        if (wl_display_dispatch_pending(g_dpy) < 0) break;
        wl_display_flush(g_dpy);
        if (wl_display_prepare_read(g_dpy) == 0) {
            int pfd = wl_display_get_fd(g_dpy);
            fd_set rfds;
            FD_ZERO(&rfds);
            FD_SET(pfd, &rfds);
            struct timeval tv = { .tv_sec = 0, .tv_usec = 20000 };
            if (select(pfd + 1, &rfds, NULL, NULL, &tv) > 0) {
                wl_display_read_events(g_dpy);
            } else {
                wl_display_cancel_read(g_dpy);
            }
        }
    }

    if (g_xkb_state) xkb_state_unref(g_xkb_state);
    if (g_xkb_map) xkb_keymap_unref(g_xkb_map);
    if (g_xkb_ctx) xkb_context_unref(g_xkb_ctx);
    munmap(g_px, sz);
    close(fd);
    wl_display_disconnect(g_dpy);
    return 0;
}
