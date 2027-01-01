/* PLAN-165 (Track 2 Phase 2). Translucent fullscreen ARGB8888 client proving tightened
 * Direct Scanout opacity enforcement (closes PLAN-164 review note):
 *   Stage 1: commits 1024x600 fullscreen WL_SHM_FORMAT_ARGB8888 WITHOUT opaque_region ->
 *            auto-compositor rejects Direct Scanout (reason=translucent_fullscreen, composite).
 *   Stage 2 (on SIGUSR1): sets wl_surface::set_opaque_region(0,0,1024,600) and commits ->
 *            auto-compositor immediately transitions to Direct Scanout (atomic_test=1).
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
static volatile sig_atomic_t g_make_opaque = 0;
static bool g_configured = false;
static int g_cfg_w = 1024, g_cfg_h = 600;

static void on_sig(int sig) {
    if (sig == SIGUSR1) g_make_opaque = 1;
    else g_stop = 1;
}

static void wm_ping(void *d, struct xdg_wm_base *wm, uint32_t ser) { (void)d; xdg_wm_base_pong(wm, ser); }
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
static void reg_rem(void *d, struct wl_registry *r, uint32_t n) { (void)d; (void)r; (void)n; }
static const struct wl_registry_listener reg_l = { .global = reg_global, .global_remove = reg_rem };

static void xdg_cfg(void *d, struct xdg_surface *s, uint32_t ser) { (void)d; xdg_surface_ack_configure(s, ser); g_configured = true; }
static const struct xdg_surface_listener xdg_l = { .configure = xdg_cfg };
static void top_cfg(void *d, struct xdg_toplevel *t, int32_t w, int32_t h, struct wl_array *st) {
    (void)d; (void)t; (void)st;
    if (w > 0 && h > 0) { g_cfg_w = w; g_cfg_h = h; }
}
static void top_close(void *d, struct xdg_toplevel *t) { (void)d; (void)t; g_stop = 1; }
static const struct xdg_toplevel_listener top_l = { .configure = top_cfg, .close = top_close };

int main(void) {
    setvbuf(stdout, NULL, _IONBF, 0);
    setvbuf(stderr, NULL, _IONBF, 0);
    signal(SIGTERM, on_sig);
    signal(SIGINT, on_sig);
    signal(SIGUSR1, on_sig);

    struct wl_display *dpy = wl_display_connect(NULL);
    if (!dpy) return 2;
    struct wl_registry *reg = wl_display_get_registry(dpy);
    wl_registry_add_listener(reg, &reg_l, NULL);
    wl_display_roundtrip(dpy);
    if (!g_comp || !g_shm || !g_wm) return 3;

    struct wl_surface *surf = wl_compositor_create_surface(g_comp);
    struct xdg_surface *xs = xdg_wm_base_get_xdg_surface(g_wm, surf);
    xdg_surface_add_listener(xs, &xdg_l, NULL);
    struct xdg_toplevel *top = xdg_surface_get_toplevel(xs);
    xdg_toplevel_add_listener(top, &top_l, NULL);
    xdg_toplevel_set_app_id(top, "alpha_fs");
    xdg_toplevel_set_title(top, "alpha_fs");
    xdg_toplevel_set_fullscreen(top, NULL);
    wl_surface_commit(surf);

    while (!g_configured && !g_stop) {
        if (wl_display_dispatch(dpy) < 0) break;
    }

    size_t sz = (size_t)g_cfg_w * (size_t)g_cfg_h * 4u;
    char tmpl[128];
    snprintf(tmpl, sizeof tmpl, "%s/os165-alpha-%d-XXXXXX",
             getenv("XDG_RUNTIME_DIR") ? getenv("XDG_RUNTIME_DIR") : "/tmp", (int)getpid());
    int fd = mkstemp(tmpl);
    if (fd < 0) return 4;
    unlink(tmpl);
    if (ftruncate(fd, (off_t)sz) != 0) return 5;
    uint32_t *px = mmap(NULL, sz, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (px == MAP_FAILED) return 6;

    /* 50% translucent ARGB8888 teal without opaque_region */
    for (int i = 0; i < g_cfg_w * g_cfg_h; ++i) px[i] = 0x8020a0c0u;

    struct wl_shm_pool *pool = wl_shm_create_pool(g_shm, fd, (int32_t)sz);
    struct wl_buffer *buf = wl_shm_pool_create_buffer(pool, 0, g_cfg_w, g_cfg_h, g_cfg_w * 4, WL_SHM_FORMAT_ARGB8888);
    wl_surface_attach(surf, buf, 0, 0);
    wl_surface_damage(surf, 0, 0, g_cfg_w, g_cfg_h);
    wl_surface_commit(surf);
    wl_display_roundtrip(dpy);

    printf("OS165_ALPHA stage=translucent pid=%d w=%d h=%d\n", (int)getpid(), g_cfg_w, g_cfg_h);

    bool upgraded = false;
    while (!g_stop) {
        if (g_make_opaque && !upgraded) {
            upgraded = true;
            for (int i = 0; i < g_cfg_w * g_cfg_h; ++i) px[i] = 0xff20a0c0u;
            struct wl_region *oreg = wl_compositor_create_region(g_comp);
            wl_region_add(oreg, 0, 0, g_cfg_w, g_cfg_h);
            wl_surface_set_opaque_region(surf, oreg);
            wl_surface_attach(surf, buf, 0, 0);
            wl_surface_damage(surf, 0, 0, g_cfg_w, g_cfg_h);
            wl_surface_commit(surf);
            wl_region_destroy(oreg);
            wl_display_roundtrip(dpy);
            printf("OS165_ALPHA stage=opaque_region_set pid=%d\n", (int)getpid());
        }
        if (wl_display_dispatch_pending(dpy) < 0) break;
        wl_display_flush(dpy);
        usleep(10000);
    }

    wl_buffer_destroy(buf);
    wl_shm_pool_destroy(pool);
    xdg_toplevel_destroy(top);
    xdg_surface_destroy(xs);
    wl_surface_destroy(surf);
    wl_display_roundtrip(dpy);
    munmap(px, sz);
    close(fd);
    wl_display_disconnect(dpy);
    return 0;
}
