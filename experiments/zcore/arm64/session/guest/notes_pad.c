/* PLAN-162 (Track 1a-2). Pure-Wayland persistent desktop notes panel (420x320).
 * Reads/writes /data/session/note.dat via atomic temp-file + fsync + rename + sync.
 * Renders deterministic visual revision blocks + saved indicator strip so cross-platform
 * (Aunix KVM == zCore TCG == zCore KVM) and cross-reboot pixel verification is exact.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/input-event-codes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#include <wayland-client.h>
#include "xdg-shell-client.h"

enum {
    WIN_W = 420,
    WIN_H = 320,
    ADD_X0 = 40,  ADD_X1 = 190, ADD_Y0 = 180, ADD_Y1 = 240,
    SAVE_X0 = 230, SAVE_X1 = 380, SAVE_Y0 = 180, SAVE_Y1 = 240,
};

static struct wl_compositor *g_comp;
static struct wl_shm *g_shm;
static struct xdg_wm_base *g_wm;
static struct wl_seat *g_seat;
static struct wl_pointer *g_ptr;
static struct wl_surface *g_surf;
static struct xdg_surface *g_xdg;
static struct xdg_toplevel *g_top;

static int g_rev = 0;
static bool g_saved = true;
static bool g_running = true;
static bool g_configured = false;
static int g_px = 0, g_py = 0;
static const char *g_data_path = "/data/session/note.dat";
static const char *g_nonce = "none";
static char g_loaded_nonce[128] = "none";

static void fill_rect(uint32_t *px, int x0, int y0, int x1, int y1, uint32_t col) {
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 > WIN_W) x1 = WIN_W;
    if (y1 > WIN_H) y1 = WIN_H;
    for (int y = y0; y < y1; ++y)
        for (int x = x0; x < x1; ++x)
            px[y * WIN_W + x] = col;
}

static void render_and_commit(void) {
    size_t stride = (size_t)WIN_W * 4;
    size_t size = stride * (size_t)WIN_H;
    int fd = memfd_create("notes_pad_shm", MFD_CLOEXEC);
    if (fd < 0) { perror("memfd_create"); exit(2); }
    if (ftruncate(fd, (off_t)size) != 0) { perror("ftruncate"); exit(2); }
    uint32_t *buf = mmap(NULL, size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (buf == MAP_FAILED) { perror("mmap"); exit(2); }

    // Background & header banner
    fill_rect(buf, 0, 0, WIN_W, WIN_H, 0xfff4f6fa);
    fill_rect(buf, 0, 0, WIN_W, 44, 0xff1e3a5f);
    // Saved / unsaved status strip right below banner
    fill_rect(buf, 20, 56, WIN_W - 20, 74, g_saved ? 0xff22c55e : 0xfff59e0b);
    // Revision visual blocks (up to 6 distinct teal blocks representing g_rev)
    fill_rect(buf, 20, 90, WIN_W - 20, 160, 0xffe2e8f0);
    int show = g_rev > 6 ? 6 : g_rev;
    for (int i = 0; i < show; ++i) {
        int bx = 32 + i * 60;
        fill_rect(buf, bx, 102, bx + 46, 148, 0xff0d9488);
    }
    // ADD button (left, green) & SAVE button (right, blue)
    fill_rect(buf, ADD_X0, ADD_Y0, ADD_X1, ADD_Y1, 0xff2e8b57);
    fill_rect(buf, ADD_X0 + 68, ADD_Y0 + 16, ADD_X0 + 82, ADD_Y1 - 16, 0xffffffff);
    fill_rect(buf, ADD_X0 + 50, ADD_Y0 + 25, ADD_X0 + 100, ADD_Y0 + 35, 0xffffffff);

    fill_rect(buf, SAVE_X0, SAVE_Y0, SAVE_X1, SAVE_Y1, 0xff2563eb);
    fill_rect(buf, SAVE_X0 + 44, SAVE_Y0 + 22, SAVE_X1 - 44, SAVE_Y1 - 22, 0xffffffff);

    // Footer bar
    fill_rect(buf, 20, 264, WIN_W - 20, 298, 0xffcbd5e1);

    munmap(buf, size);

    struct wl_shm_pool *pool = wl_shm_create_pool(g_shm, fd, (int32_t)size);
    struct wl_buffer *wbuf = wl_shm_pool_create_buffer(
        pool, 0, WIN_W, WIN_H, (int32_t)stride, WL_SHM_FORMAT_XRGB8888);
    wl_shm_pool_destroy(pool);
    close(fd);

    wl_surface_attach(g_surf, wbuf, 0, 0);
    wl_surface_damage_buffer(g_surf, 0, 0, WIN_W, WIN_H);
    wl_surface_commit(g_surf);
    wl_buffer_destroy(wbuf);
}

static void load_persisted(void) {
    int fd = open(g_data_path, O_RDONLY);
    if (fd < 0) {
        g_rev = 0;
        g_saved = true;
        printf("OS162_NOTES loaded rev=0 nonce=none path=%s\n", g_data_path);
        fflush(stdout);
        return;
    }
    char txt[256] = {0};
    ssize_t n = read(fd, txt, sizeof(txt) - 1);
    close(fd);
    int r = 0;
    char nc[128] = "none";
    if (n > 0 && sscanf(txt, "OS162_NOTE rev=%d nonce=%127s", &r, nc) == 2) {
        g_rev = r;
        snprintf(g_loaded_nonce, sizeof(g_loaded_nonce), "%s", nc);
        g_saved = true;
    }
    printf("OS162_NOTES loaded rev=%d nonce=%s path=%s\n", g_rev, g_loaded_nonce, g_data_path);
    fflush(stdout);
}

static void ensure_parent_dir(const char *path) {
    char tmp[512];
    snprintf(tmp, sizeof(tmp), "%s", path);
    for (char *p = tmp + 1; *p; ++p) {
        if (*p == '/') {
            *p = '\0';
            (void)mkdir(tmp, 0755);
            *p = '/';
        }
    }
}

static void save_persisted(void) {
    ensure_parent_dir(g_data_path);
    char tmp_path[560];
    snprintf(tmp_path, sizeof(tmp_path), "%s.tmp", g_data_path);
    char body[256];
    int len = snprintf(body, sizeof(body), "OS162_NOTE rev=%d nonce=%s\n", g_rev, g_nonce);
    int fd = open(tmp_path, O_CREAT | O_WRONLY | O_TRUNC, 0644);
    if (fd < 0) {
        printf("OS162_NOTES error=open errno=%d path=%s\n", errno, tmp_path);
        fflush(stdout);
        exit(10);
    }
    if (write(fd, body, (size_t)len) != len || fsync(fd) != 0) {
        printf("OS162_NOTES error=write_fsync errno=%d\n", errno);
        fflush(stdout);
        close(fd);
        exit(11);
    }
    close(fd);
    if (rename(tmp_path, g_data_path) != 0) {
        printf("OS162_NOTES error=rename errno=%d\n", errno);
        fflush(stdout);
        exit(12);
    }
    sync();
    g_saved = true;
    printf("OS162_NOTES saved rev=%d nonce=%s path=%s\n", g_rev, g_nonce, g_data_path);
    fflush(stdout);
}

static void ptr_enter(void *data, struct wl_pointer *p, uint32_t serial,
                      struct wl_surface *s, wl_fixed_t x, wl_fixed_t y) {
    g_px = wl_fixed_to_int(x);
    g_py = wl_fixed_to_int(y);
}
static void ptr_leave(void *data, struct wl_pointer *p, uint32_t serial, struct wl_surface *s) {}
static void ptr_motion(void *data, struct wl_pointer *p, uint32_t t, wl_fixed_t x, wl_fixed_t y) {
    g_px = wl_fixed_to_int(x);
    g_py = wl_fixed_to_int(y);
}
static void ptr_button(void *data, struct wl_pointer *p, uint32_t serial,
                       uint32_t t, uint32_t btn, uint32_t state) {
    if (btn != BTN_LEFT || state != WL_POINTER_BUTTON_STATE_PRESSED) return;
    if (g_px >= ADD_X0 && g_px < ADD_X1 && g_py >= ADD_Y0 && g_py < ADD_Y1) {
        g_rev++;
        g_saved = false;
        printf("OS162_NOTES action=add rev=%d\n", g_rev);
        fflush(stdout);
        render_and_commit();
    } else if (g_px >= SAVE_X0 && g_px < SAVE_X1 && g_py >= SAVE_Y0 && g_py < SAVE_Y1) {
        save_persisted();
        render_and_commit();
    }
}
static void ptr_axis(void *d, struct wl_pointer *p, uint32_t t, uint32_t a, wl_fixed_t v) {}
static void ptr_frame(void *d, struct wl_pointer *p) {}
static void ptr_axis_source(void *d, struct wl_pointer *p, uint32_t s) {}
static void ptr_axis_stop(void *d, struct wl_pointer *p, uint32_t t, uint32_t a) {}
static void ptr_axis_discrete(void *d, struct wl_pointer *p, uint32_t a, int32_t dsc) {}

static const struct wl_pointer_listener ptr_listener = {
    .enter = ptr_enter, .leave = ptr_leave, .motion = ptr_motion, .button = ptr_button,
    .axis = ptr_axis, .frame = ptr_frame, .axis_source = ptr_axis_source,
    .axis_stop = ptr_axis_stop, .axis_discrete = ptr_axis_discrete,
};

static void seat_caps(void *data, struct wl_seat *seat, uint32_t caps) {
    if ((caps & WL_SEAT_CAPABILITY_POINTER) && !g_ptr) {
        g_ptr = wl_seat_get_pointer(seat);
        wl_pointer_add_listener(g_ptr, &ptr_listener, NULL);
    }
}
static void seat_name(void *data, struct wl_seat *seat, const char *name) {}
static const struct wl_seat_listener seat_listener = {
    .capabilities = seat_caps, .name = seat_name,
};

static void wm_ping(void *data, struct xdg_wm_base *wm, uint32_t serial) {
    xdg_wm_base_pong(wm, serial);
}
static const struct xdg_wm_base_listener wm_listener = { .ping = wm_ping };

static void xdg_surf_cfg(void *data, struct xdg_surface *xs, uint32_t serial) {
    xdg_surface_ack_configure(xs, serial);
    if (!g_configured) {
        g_configured = true;
        render_and_commit();
    }
}
static const struct xdg_surface_listener xdg_surf_listener = { .configure = xdg_surf_cfg };

static void top_cfg(void *d, struct xdg_toplevel *t, int32_t w, int32_t h, struct wl_array *st) {}
static void top_close(void *d, struct xdg_toplevel *t) {
    g_running = false;
}
static const struct xdg_toplevel_listener top_listener = {
    .configure = top_cfg, .close = top_close,
};

static void reg_global(void *data, struct wl_registry *reg, uint32_t name,
                       const char *iface, uint32_t ver) {
    if (strcmp(iface, wl_compositor_interface.name) == 0)
        g_comp = wl_registry_bind(reg, name, &wl_compositor_interface, ver < 4 ? ver : 4);
    else if (strcmp(iface, wl_shm_interface.name) == 0)
        g_shm = wl_registry_bind(reg, name, &wl_shm_interface, 1);
    else if (strcmp(iface, xdg_wm_base_interface.name) == 0) {
        g_wm = wl_registry_bind(reg, name, &xdg_wm_base_interface, ver < 3 ? ver : 3);
        xdg_wm_base_add_listener(g_wm, &wm_listener, NULL);
    } else if (strcmp(iface, wl_seat_interface.name) == 0) {
        g_seat = wl_registry_bind(reg, name, &wl_seat_interface, ver < 5 ? ver : 5);
        wl_seat_add_listener(g_seat, &seat_listener, NULL);
    }
}
static void reg_remove(void *data, struct wl_registry *reg, uint32_t name) {}
static const struct wl_registry_listener reg_listener = {
    .global = reg_global, .global_remove = reg_remove,
};

int main(void) {
    setvbuf(stdout, NULL, _IONBF, 0);
    if (getenv("OS162_DATA_FILE")) g_data_path = getenv("OS162_DATA_FILE");
    if (getenv("OS162_NONCE")) g_nonce = getenv("OS162_NONCE");
    load_persisted();

    struct wl_display *dpy = wl_display_connect(NULL);
    if (!dpy) { fprintf(stderr, "OS162_NOTES wl_display_connect failed\n"); return 3; }
    struct wl_registry *reg = wl_display_get_registry(dpy);
    wl_registry_add_listener(reg, &reg_listener, NULL);
    wl_display_roundtrip(dpy);
    if (!g_comp || !g_shm || !g_wm) {
        fprintf(stderr, "OS162_NOTES missing globals\n");
        return 4;
    }

    g_surf = wl_compositor_create_surface(g_comp);
    g_xdg = xdg_wm_base_get_xdg_surface(g_wm, g_surf);
    xdg_surface_add_listener(g_xdg, &xdg_surf_listener, NULL);
    g_top = xdg_surface_get_toplevel(g_xdg);
    xdg_toplevel_add_listener(g_top, &top_listener, NULL);
    xdg_toplevel_set_title(g_top, "NotesPad");
    wl_surface_commit(g_surf);

    while (g_running && wl_display_dispatch(dpy) != -1) {
    }
    if (g_top) xdg_toplevel_destroy(g_top);
    if (g_xdg) xdg_surface_destroy(g_xdg);
    if (g_surf) wl_surface_destroy(g_surf);
    wl_display_roundtrip(dpy);
    printf("OS162_NOTES exit rev=%d\n", g_rev);
    fflush(stdout);
    wl_display_disconnect(dpy);
    return 0;
}
