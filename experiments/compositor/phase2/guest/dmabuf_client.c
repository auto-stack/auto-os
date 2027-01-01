/* PLAN-165 (Track 2 Phase 2). Real PRIME dma-buf zero-copy Wayland fullscreen client.
 * Allocates a 1024x600 XRGB8888 dumb buffer on /dev/dri/card0, renders pixels, exports a real
 * kernel dma-buf fd via DRM_IOCTL_PRIME_HANDLE_TO_FD, and imports it into auto-compositor
 * via zwp_linux_dmabuf_v1::create_immed for zero-copy primary plane Direct Scanout.
 */
#define _GNU_SOURCE
#include <drm/drm.h>
#include <drm/drm_fourcc.h>
#include <drm/drm_mode.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>
#include <wayland-client.h>
#include "xdg-shell.h"
#include "linux-dmabuf.h"

static struct wl_compositor *g_comp;
static struct xdg_wm_base *g_wm;
static struct zwp_linux_dmabuf_v1 *g_dmabuf;
static volatile sig_atomic_t g_stop = 0;
static bool g_configured = false;
static int g_cfg_w = 1024, g_cfg_h = 600;
static bool g_seen_xr24 = false;

static void on_sig(int sig) { (void)sig; g_stop = 1; }

static void wm_ping(void *d, struct xdg_wm_base *wm, uint32_t ser) { (void)d; xdg_wm_base_pong(wm, ser); }
static const struct xdg_wm_base_listener wm_l = { .ping = wm_ping };

static void db_fmt(void *d, struct zwp_linux_dmabuf_v1 *dm, uint32_t fmt) {
    (void)d; (void)dm;
    if (fmt == DRM_FORMAT_XRGB8888) g_seen_xr24 = true;
}
static void db_mod(void *d, struct zwp_linux_dmabuf_v1 *dm, uint32_t fmt, uint32_t hi, uint32_t lo) {
    (void)d; (void)dm; (void)hi; (void)lo;
    if (fmt == DRM_FORMAT_XRGB8888) g_seen_xr24 = true;
}
static const struct zwp_linux_dmabuf_v1_listener db_l = { .format = db_fmt, .modifier = db_mod };

static void reg_global(void *d, struct wl_registry *r, uint32_t name, const char *iface, uint32_t ver) {
    (void)d;
    if (strcmp(iface, wl_compositor_interface.name) == 0)
        g_comp = wl_registry_bind(r, name, &wl_compositor_interface, 4);
    else if (strcmp(iface, xdg_wm_base_interface.name) == 0) {
        g_wm = wl_registry_bind(r, name, &xdg_wm_base_interface, 2);
        xdg_wm_base_add_listener(g_wm, &wm_l, NULL);
    } else if (strcmp(iface, zwp_linux_dmabuf_v1_interface.name) == 0) {
        g_dmabuf = wl_registry_bind(r, name, &zwp_linux_dmabuf_v1_interface, ver < 3 ? ver : 3);
        zwp_linux_dmabuf_v1_add_listener(g_dmabuf, &db_l, NULL);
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

static void fill_dmabuf_pattern(uint32_t *px, int w, int h, uint32_t stride_px) {
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            bool border = (x < 14 || x >= w - 14 || y < 14 || y >= h - 14);
            bool stripe = (y >= 240 && y < 360 && x >= 160 && x < w - 160);
            uint32_t col;
            if (border) col = 0xff00b4d8u;
            else if (stripe) col = 0xfff77f00u;
            else {
                uint32_t r = 0x10u + (uint32_t)((x * 40) / w);
                uint32_t g = 0x24u + (uint32_t)((y * 56) / h);
                uint32_t b = 0x62u;
                col = 0xff000000u | (r << 16) | (g << 8) | b;
            }
            px[(size_t)y * (size_t)stride_px + (size_t)x] = col;
        }
    }
}

int main(void) {
    setvbuf(stdout, NULL, _IONBF, 0);
    setvbuf(stderr, NULL, _IONBF, 0);
    signal(SIGTERM, on_sig);
    signal(SIGINT, on_sig);

    struct wl_display *dpy = wl_display_connect(NULL);
    if (!dpy) return 2;
    struct wl_registry *reg = wl_display_get_registry(dpy);
    wl_registry_add_listener(reg, &reg_l, NULL);
    wl_display_roundtrip(dpy);
    wl_display_roundtrip(dpy);
    if (!g_comp || !g_wm || !g_dmabuf || !g_seen_xr24) {
        fprintf(stderr, "OS165_DMABUF err=missing_globals seen_xr24=%d\n", g_seen_xr24 ? 1 : 0);
        return 3;
    }

    struct wl_surface *surf = wl_compositor_create_surface(g_comp);
    struct xdg_surface *xs = xdg_wm_base_get_xdg_surface(g_wm, surf);
    xdg_surface_add_listener(xs, &xdg_l, NULL);
    struct xdg_toplevel *top = xdg_surface_get_toplevel(xs);
    xdg_toplevel_add_listener(top, &top_l, NULL);
    xdg_toplevel_set_app_id(top, "dmabuf_fs");
    xdg_toplevel_set_title(top, "dmabuf_fs");
    xdg_toplevel_set_fullscreen(top, NULL);
    wl_surface_commit(surf);

    while (!g_configured && !g_stop) {
        if (wl_display_dispatch(dpy) < 0) break;
    }

    int drm_fd = open("/dev/dri/card0", O_RDWR | O_CLOEXEC);
    if (drm_fd < 0) { perror("open card0"); return 4; }
    struct drm_mode_create_dumb cd = { .width = (uint32_t)g_cfg_w, .height = (uint32_t)g_cfg_h, .bpp = 32 };
    if (ioctl(drm_fd, DRM_IOCTL_MODE_CREATE_DUMB, &cd) != 0) { perror("CREATE_DUMB"); return 5; }
    struct drm_mode_map_dumb md = { .handle = cd.handle };
    if (ioctl(drm_fd, DRM_IOCTL_MODE_MAP_DUMB, &md) != 0) { perror("MAP_DUMB"); return 6; }
    uint32_t *px = mmap(NULL, (size_t)cd.size, PROT_READ | PROT_WRITE, MAP_SHARED, drm_fd, (off_t)md.offset);
    if (px == MAP_FAILED) { perror("mmap dumb"); return 7; }
    fill_dmabuf_pattern(px, g_cfg_w, g_cfg_h, cd.pitch / 4u);
    munmap(px, (size_t)cd.size);

    struct drm_prime_handle ph = { .handle = cd.handle, .flags = DRM_CLOEXEC | DRM_RDWR, .fd = -1 };
    if (ioctl(drm_fd, DRM_IOCTL_PRIME_HANDLE_TO_FD, &ph) != 0 || ph.fd < 0) {
        perror("PRIME_HANDLE_TO_FD");
        return 8;
    }

    struct zwp_linux_buffer_params_v1 *params = zwp_linux_dmabuf_v1_create_params(g_dmabuf);
    zwp_linux_buffer_params_v1_add(params, ph.fd, 0, 0, cd.pitch, 0, 0);
    struct wl_buffer *buf = zwp_linux_buffer_params_v1_create_immed(
        params, g_cfg_w, g_cfg_h, DRM_FORMAT_XRGB8888, 0
    );
    zwp_linux_buffer_params_v1_destroy(params);
    close(ph.fd);

    wl_surface_attach(surf, buf, 0, 0);
    wl_surface_damage(surf, 0, 0, g_cfg_w, g_cfg_h);
    wl_surface_commit(surf);
    wl_display_roundtrip(dpy);

    printf("OS165_DMABUF mapped pid=%d w=%d h=%d fmt=0x%08x stride=%u\n",
           (int)getpid(), g_cfg_w, g_cfg_h, DRM_FORMAT_XRGB8888, cd.pitch);

    while (!g_stop) {
        if (wl_display_dispatch_pending(dpy) < 0) break;
        wl_display_flush(dpy);
        usleep(10000);
    }

    wl_buffer_destroy(buf);
    xdg_toplevel_destroy(top);
    xdg_surface_destroy(xs);
    wl_surface_destroy(surf);
    wl_display_roundtrip(dpy);
    struct drm_mode_destroy_dumb dd = { .handle = cd.handle };
    ioctl(drm_fd, DRM_IOCTL_MODE_DESTROY_DUMB, &dd);
    close(drm_fd);
    wl_display_disconnect(dpy);
    printf("OS165_DMABUF exit pid=%d rc=0\n", (int)getpid());
    return 0;
}
