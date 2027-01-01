/* PLAN-164 (Track 2 Phase 1). Lightweight Wayland test client for auto-compositor DRM/KMS.
 * Roles:
 *   --fullscreen : xdg_toplevel fullscreen (1024x600 XRGB8888) for Direct Scanout verification
 *   --popup      : floating 320x200 XRGB8888 window to trigger Composite Fallback
 *   --crash      : floating 260x180 XRGB8888 window that waits to be SIGKILL'd for fault isolation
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
#include "xdg-shell.h"

static struct wl_compositor *g_comp;
static struct wl_shm *g_shm;
static struct xdg_wm_base *g_wm;
static volatile sig_atomic_t g_stop = 0;
static bool g_configured = false;
static int g_cfg_w = 0, g_cfg_h = 0;

static void on_sig(int sig) { (void)sig; g_stop = 1; }

static void wm_ping(void *d, struct xdg_wm_base *wm, uint32_t ser) {
    (void)d;
    xdg_wm_base_pong(wm, ser);
}
static const struct xdg_wm_base_listener wm_l = { .ping = wm_ping };

static void reg_global(void *d, struct wl_registry *r, uint32_t name, const char *iface, uint32_t ver) {
    (void)d; (void)ver;
    if (strcmp(iface, wl_compositor_interface.name) == 0)
        g_comp = wl_registry_bind(r, name, &wl_compositor_interface, 4);
    else if (strcmp(iface, wl_shm_interface.name) == 0)
        g_shm = wl_registry_bind(r, name, &wl_shm_interface, 1);
    else if (strcmp(iface, xdg_wm_base_interface.name) == 0) {
        g_wm = wl_registry_bind(r, name, &xdg_wm_base_interface, 2);
        xdg_wm_base_add_listener(g_wm, &wm_l, NULL);
    }
}
static void reg_remove(void *d, struct wl_registry *r, uint32_t name) { (void)d; (void)r; (void)name; }
static const struct wl_registry_listener reg_l = { .global = reg_global, .global_remove = reg_remove };

static void xdg_surf_cfg(void *d, struct xdg_surface *s, uint32_t ser) {
    (void)d;
    xdg_surface_ack_configure(s, ser);
    g_configured = true;
}
static const struct xdg_surface_listener xdg_surf_l = { .configure = xdg_surf_cfg };

static void top_cfg(void *d, struct xdg_toplevel *t, int32_t w, int32_t h, struct wl_array *st) {
    (void)d; (void)t; (void)st;
    if (w > 0 && h > 0) { g_cfg_w = w; g_cfg_h = h; }
}
static void top_close(void *d, struct xdg_toplevel *t) { (void)d; (void)t; g_stop = 1; }
static const struct xdg_toplevel_listener top_l = { .configure = top_cfg, .close = top_close };

static void fill_pattern(uint32_t *px, int w, int h, const char *role) {
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            uint32_t col;
            if (strcmp(role, "fullscreen") == 0) {
                bool border = (x < 12 || x >= w - 12 || y < 12 || y >= h - 12);
                bool band = (y >= 120 && y < 220 && x >= 120 && x < w - 120);
                if (border) col = 0xff2f8f9du;
                else if (band) col = 0xffe09f3eu;
                else {
                    uint32_t r = 0x16u + (uint32_t)((x * 32) / w);
                    uint32_t g = 0x30u + (uint32_t)((y * 48) / h);
                    uint32_t b = 0x54u;
                    col = 0xff000000u | (r << 16) | (g << 8) | b;
                }
            } else if (strcmp(role, "popup") == 0) {
                bool border = (x < 6 || x >= w - 6 || y < 6 || y >= h - 6);
                col = border ? 0xfff4d35eu : 0xff1e6091u;
            } else {
                /* crash role: unmistakable crimson panel */
                bool border = (x < 8 || x >= w - 8 || y < 8 || y >= h - 8);
                col = border ? 0xffffd166u : 0xffc1121fu;
            }
            px[(size_t)y * (size_t)w + (size_t)x] = col;
        }
    }
}

int main(int argc, char **argv) {
    setvbuf(stdout, NULL, _IONBF, 0);
    setvbuf(stderr, NULL, _IONBF, 0);
    signal(SIGTERM, on_sig);
    signal(SIGINT, on_sig);

    const char *role = "fullscreen";
    for (int i = 1; i < argc; ++i) {
        if (strcmp(argv[i], "--fullscreen") == 0) role = "fullscreen";
        else if (strcmp(argv[i], "--popup") == 0) role = "popup";
        else if (strcmp(argv[i], "--crash") == 0) role = "crash";
    }

    struct wl_display *dpy = wl_display_connect(NULL);
    if (!dpy) { fprintf(stderr, "OS164_CLIENT err=connect role=%s\n", role); return 2; }
    struct wl_registry *reg = wl_display_get_registry(dpy);
    wl_registry_add_listener(reg, &reg_l, NULL);
    wl_display_roundtrip(dpy);
    if (!g_comp || !g_shm || !g_wm) {
        fprintf(stderr, "OS164_CLIENT err=globals role=%s\n", role);
        return 3;
    }

    struct wl_surface *surf = wl_compositor_create_surface(g_comp);
    struct xdg_surface *xs = xdg_wm_base_get_xdg_surface(g_wm, surf);
    xdg_surface_add_listener(xs, &xdg_surf_l, NULL);
    struct xdg_toplevel *top = xdg_surface_get_toplevel(xs);
    xdg_toplevel_add_listener(top, &top_l, NULL);
    xdg_toplevel_set_app_id(top, role);
    xdg_toplevel_set_title(top, role);
    if (strcmp(role, "fullscreen") == 0) {
        xdg_toplevel_set_fullscreen(top, NULL);
    }
    wl_surface_commit(surf);

    while (!g_configured && !g_stop) {
        if (wl_display_dispatch(dpy) < 0) break;
    }

    int w = (strcmp(role, "fullscreen") == 0) ? (g_cfg_w > 0 ? g_cfg_w : 1024)
          : (strcmp(role, "popup") == 0) ? 320 : 260;
    int h = (strcmp(role, "fullscreen") == 0) ? (g_cfg_h > 0 ? g_cfg_h : 600)
          : (strcmp(role, "popup") == 0) ? 200 : 180;
    size_t sz = (size_t)w * (size_t)h * 4u;

    char tmpl[128];
    snprintf(tmpl, sizeof tmpl, "%s/os164-%s-%d-XXXXXX",
             getenv("XDG_RUNTIME_DIR") ? getenv("XDG_RUNTIME_DIR") : "/tmp", role, (int)getpid());
    int fd = mkstemp(tmpl);
    if (fd < 0) { perror("mkstemp"); return 4; }
    unlink(tmpl);
    if (ftruncate(fd, (off_t)sz) != 0) { perror("ftruncate"); return 5; }
    uint32_t *px = mmap(NULL, sz, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (px == MAP_FAILED) { perror("mmap"); return 6; }
    fill_pattern(px, w, h, role);

    struct wl_shm_pool *pool = wl_shm_create_pool(g_shm, fd, (int32_t)sz);
    struct wl_buffer *buf = wl_shm_pool_create_buffer(pool, 0, w, h, w * 4, WL_SHM_FORMAT_XRGB8888);
    wl_surface_attach(surf, buf, 0, 0);
    wl_surface_damage(surf, 0, 0, w, h);
    wl_surface_commit(surf);
    wl_display_roundtrip(dpy);

    printf("OS164_CLIENT mapped role=%s pid=%d w=%d h=%d\n", role, (int)getpid(), w, h);

    while (!g_stop) {
        if (wl_display_dispatch_pending(dpy) < 0) break;
        wl_display_flush(dpy);
        usleep(10000);
    }

    xdg_toplevel_destroy(top);
    xdg_surface_destroy(xs);
    wl_surface_destroy(surf);
    wl_buffer_destroy(buf);
    wl_shm_pool_destroy(pool);
    wl_display_roundtrip(dpy);
    munmap(px, sz);
    close(fd);
    wl_display_disconnect(dpy);
    printf("OS164_CLIENT exit role=%s pid=%d rc=0\n", role, (int)getpid());
    return 0;
}
