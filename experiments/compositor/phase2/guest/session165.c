/* PLAN-165 (Track 2 Phase 2). Unified ARM64 guest supervisor for Aunix KVM & StarryOS KVM.
 *
 * Modes:
 *   xkb_clip   - Real evdev keyboard -> wl_keyboard XKB v1 -> libxkbcommon UTF-8 + wl_data_device clipboard
 *   dmabuf_dir - Real PRIME dma-buf zero-copy direct scanout -> popup composite fallback -> direct return -> idle
 *   dmabuf_fc  - Same PRIME dma-buf scene under --force-composite (pixel-bit-exact control)
 *   alpha_gate - Translucent fullscreen ARGB8888 rejected -> SIGUSR1 set_opaque_region -> direct scanout
 *   dpms       - Fullscreen dmabuf -> F11 atomic ACTIVE=0 sleep (zero commits) -> F12 ACTIVE=1 wake (pixel-exact)
 *   linux      - Aunix single-boot ground truth: runs all 5 phases sequentially
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <poll.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/utsname.h>
#include <sys/wait.h>
#include <unistd.h>

#define ROOT "/run/os153"
#define RT   "/tmp/os165-runtime"
#define COMP ROOT "/bin/auto-compositor"
#define DRM_CLIENT ROOT "/bin/drm_client"
#define TEXT_CLIP ROOT "/bin/text_clip_client"
#define DMABUF_CLIENT ROOT "/bin/dmabuf_client"
#define ALPHA_CLIENT ROOT "/bin/alpha_client"

#define LOG(fmt, ...) do { \
    char _b[1024]; \
    int _n = snprintf(_b, sizeof _b, fmt "\n", __VA_ARGS__); \
    if (_n > 0) { \
        ssize_t _w = write(1, _b, (size_t)(_n < (int)sizeof _b ? _n : (int)sizeof _b - 1)); \
        (void)_w; \
    } \
} while (0)

static void die(const char *what) {
    LOG("OS165_ERROR op=%s errno=%d", what, errno);
    exit(125);
}

static void must_env(const char *k, const char *v) {
    if (setenv(k, v, 1) != 0) die(k);
}

static pid_t spawn(char *const argv[]) {
    pid_t pid = fork();
    if (pid < 0) die("fork");
    if (pid == 0) {
        execv(argv[0], argv);
        _exit(127);
    }
    LOG("OS165_SESSION spawn pid=%d path=%s", (int)pid, argv[0]);
    return pid;
}

static int collect(pid_t pid, const char *role) {
    int st = 0;
    for (;;) {
        pid_t w = waitpid(pid, &st, 0);
        if (w < 0 && errno == EINTR) continue;
        if (w != pid) die("waitpid");
        break;
    }
    int rc = WIFEXITED(st) ? WEXITSTATUS(st) : 128 + WTERMSIG(st);
    LOG("OS165_SESSION wait role=%s pid=%d status=%d rc=%d", role, (int)pid, st, rc);
    return rc;
}

static const char *find_tablet_dev(void) {
    static char path[64];
    for (int i = 0; i < 16; ++i) {
        snprintf(path, sizeof path, "/dev/input/event%d", i);
        int fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
        if (fd < 0) continue;
        unsigned long evbits = 0;
        if (ioctl(fd, EVIOCGBIT(0, sizeof evbits), &evbits) >= 0 && (evbits & (1UL << EV_ABS))) {
            close(fd);
            return path;
        }
        close(fd);
    }
    return "/dev/input/event1";
}

typedef struct {
    int fds[8];
    int count;
} KbdSet;

static KbdSet open_kbd(void) {
    KbdSet ks;
    ks.count = 0;
    for (int i = 0; i < 16 && ks.count < 8; ++i) {
        char path[64];
        snprintf(path, sizeof path, "/dev/input/event%d", i);
        int fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
        if (fd < 0) continue;
        unsigned long evbits = 0;
        if (ioctl(fd, EVIOCGBIT(0, sizeof evbits), &evbits) >= 0) {
            bool has_abs = (evbits & (1UL << EV_ABS)) != 0;
            bool has_key = (evbits & (1UL << EV_KEY)) != 0;
            if (!has_abs && has_key) {
                ks.fds[ks.count++] = fd;
                continue;
            }
        }
        close(fd);
    }
    if (ks.count == 0) die("open-kbd");
    return ks;
}

static void close_kbd(KbdSet *ks) {
    for (int i = 0; i < ks->count; ++i) {
        if (ks->fds[i] >= 0) close(ks->fds[i]);
    }
    ks->count = 0;
}

static void wait_key_f9(KbdSet *ks) {
    struct pollfd pfds[8];
    for (int i = 0; i < ks->count; ++i) {
        pfds[i].fd = ks->fds[i];
        pfds[i].events = POLLIN;
        pfds[i].revents = 0;
    }
    for (;;) {
        int r = poll(pfds, (nfds_t)ks->count, 20000);
        if (r < 0 && errno == EINTR) continue;
        if (r <= 0) die("wait-f9-timeout");
        for (int i = 0; i < ks->count; ++i) {
            if (!(pfds[i].revents & POLLIN)) continue;
            struct input_event ev;
            while (read(ks->fds[i], &ev, sizeof ev) == (ssize_t)sizeof ev) {
                if (ev.type == EV_KEY && ev.code == KEY_F9 && ev.value == 1) {
                    return;
                }
            }
        }
    }
}

static void wait_file_step(const char *path, int max_ms, int step_ms) {
    for (int i = 0; i < max_ms; i += step_ms) {
        struct stat st;
        if (stat(path, &st) == 0) return;
        usleep((useconds_t)step_ms * 1000u);
    }
    die("wait-socket");
}

static void drop_privs_and_env(bool is_linux) {
    (void)chmod("/dev/dri/card0", 0666);
    for (int i = 0; i < 16; ++i) {
        char p[64];
        snprintf(p, sizeof p, "/dev/input/event%d", i);
        (void)chmod(p, 0666);
    }
    if (setgid(1000) != 0 || setuid(1000) != 0 || getuid() != 1000 || geteuid() != 1000)
        die("drop-privs");
    if (setuid(0) != -1 || errno != EPERM) die("priv-regained");

    int fd = open("/ro_deny_165", O_CREAT | O_WRONLY, 0644);
    if (fd >= 0) { close(fd); die("root-writable-uid1000"); }
    LOG("OS165_RO_DENY ok=1 mode=%s errno=%d", is_linux ? "aunix" : "starryos", errno);

    (void)mkdir(RT, 0700);
    (void)unlink(RT "/wayland-0");
    must_env("XDG_RUNTIME_DIR", RT);
    must_env("WAYLAND_DISPLAY", "wayland-0");
    must_env("OS164_INPUT_DEV", find_tablet_dev());
    must_env("LANG", "C.UTF-8");
    unsetenv("DISPLAY");
    unsetenv("WAYLAND_SOCKET");
}

static pid_t start_compositor(bool force_composite) {
    (void)unlink(RT "/wayland-0");
    char *argv_norm[] = { COMP, "--drm", "/dev/dri/card0", NULL };
    char *argv_fc[]   = { COMP, "--drm", "/dev/dri/card0", "--force-composite", NULL };
    pid_t pid = spawn(force_composite ? argv_fc : argv_norm);
    wait_file_step(RT "/wayland-0", 10000, 15);
    return pid;
}

static void stop_compositor(pid_t pid) {
    usleep(200000);
    (void)kill(pid, SIGTERM);
    if (collect(pid, "auto-compositor") != 0) die("compositor-rc");
}

static void run_xkb_clip(void) {
    LOG("OS165_PHASE begin=xkb_clip ok=%d", 1);
    KbdSet kbd = open_kbd();
    pid_t comp = start_compositor(false);

    char *a_argv[] = { TEXT_CLIP, "--sender", NULL };
    char *b_argv[] = { TEXT_CLIP, "--receiver", NULL };
    pid_t pa = spawn(a_argv);
    usleep(150000);
    pid_t pb = spawn(b_argv);
    usleep(150000);
    LOG("OS165_STAGE phase=xkb_clip stage=ready ok=%d", 1);
    wait_key_f9(&kbd);

    (void)kill(pb, SIGTERM);
    (void)kill(pa, SIGTERM);
    if (collect(pb, "clip-receiver") != 0) die("clip-receiver-rc");
    if (collect(pa, "clip-sender") != 0) die("clip-sender-rc");
    close_kbd(&kbd);
    stop_compositor(comp);
    LOG("OS165_PHASE end=xkb_clip rc=%d", 0);
}

static void run_dmabuf(bool force_composite) {
    const char *tag = force_composite ? "dmabuf_fc" : "dmabuf_dir";
    LOG("OS165_PHASE begin=%s force_composite=%d", tag, force_composite ? 1 : 0);
    KbdSet kbd = open_kbd();
    pid_t comp = start_compositor(force_composite);

    char *db_argv[] = { DMABUF_CLIENT, NULL };
    pid_t db = spawn(db_argv);
    usleep(200000);
    LOG("OS165_STAGE phase=%s stage=fs_ready", tag);
    wait_key_f9(&kbd);

    if (!force_composite) {
        char *pop_argv[] = { DRM_CLIENT, "--popup", NULL };
        pid_t pop = spawn(pop_argv);
        usleep(200000);
        LOG("OS165_STAGE phase=%s stage=popup_ready", tag);
        wait_key_f9(&kbd);

        (void)kill(pop, SIGTERM);
        if (collect(pop, "drm-popup") != 0) die("popup-rc");
        usleep(200000);
        LOG("OS165_STAGE phase=%s stage=returned_direct", tag);
        wait_key_f9(&kbd);

        usleep(550000);
        LOG("OS165_STAGE phase=%s stage=idle_done", tag);
    }

    (void)kill(db, SIGTERM);
    if (collect(db, "dmabuf-client") != 0) die("dmabuf-rc");
    close_kbd(&kbd);
    stop_compositor(comp);
    LOG("OS165_PHASE end=%s rc=0", tag);
}

static void run_alpha_gate(void) {
    LOG("OS165_PHASE begin=alpha_gate ok=%d", 1);
    KbdSet kbd = open_kbd();
    pid_t comp = start_compositor(false);

    char *a_argv[] = { ALPHA_CLIENT, NULL };
    pid_t al = spawn(a_argv);
    usleep(200000);
    LOG("OS165_STAGE phase=alpha_gate stage=translucent_ready ok=%d", 1);
    wait_key_f9(&kbd);

    if (kill(al, SIGUSR1) != 0) die("alpha-sigusr1");
    usleep(200000);
    LOG("OS165_STAGE phase=alpha_gate stage=opaque_ready ok=%d", 1);
    wait_key_f9(&kbd);

    (void)kill(al, SIGTERM);
    if (collect(al, "alpha-client") != 0) die("alpha-rc");
    close_kbd(&kbd);
    stop_compositor(comp);
    LOG("OS165_PHASE end=alpha_gate rc=%d", 0);
}

static void run_dpms(void) {
    LOG("OS165_PHASE begin=dpms ok=%d", 1);
    KbdSet kbd = open_kbd();
    pid_t comp = start_compositor(false);

    char *db_argv[] = { DMABUF_CLIENT, NULL };
    pid_t db = spawn(db_argv);
    usleep(200000);
    LOG("OS165_STAGE phase=dpms stage=before_sleep ok=%d", 1);
    /* Host captures before_sleep, presses F11 -> waits 550ms -> presses F12 -> captures after_wake -> presses F9 */
    wait_key_f9(&kbd);

    (void)kill(db, SIGTERM);
    if (collect(db, "dpms-client") != 0) die("dpms-client-rc");
    close_kbd(&kbd);
    stop_compositor(comp);
    LOG("OS165_PHASE end=dpms rc=%d", 0);
}

static void read_challenge(char *mode, char *token) {
    LOG("OS165_READY pid=%d", (int)getpid());
    char line[256];
    size_t pos = 0;
    while (pos + 1 < sizeof line) {
        char ch = 0;
        ssize_t n = read(0, &ch, 1);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) break;
        if (ch == '\r') continue;
        if (ch == '\n') break;
        line[pos++] = ch;
    }
    line[pos] = '\0';
    if (sscanf(line, "%63s %127s", mode, token) != 2) die("challenge-format");
}

int main(int argc, char **argv) {
    setvbuf(stdout, NULL, _IONBF, 0);
    setvbuf(stderr, NULL, _IONBF, 0);
    signal(SIGHUP, SIG_IGN);

    char mode[64] = "";
    char token[128] = "none";
    bool is_linux = false;

    if (argc >= 3) {
        snprintf(token, sizeof token, "%s", argv[1]);
        snprintf(mode, sizeof mode, "%s", argv[2]);
        is_linux = (strcmp(mode, "linux") == 0);
    } else {
        read_challenge(mode, token);
    }

    struct utsname u;
    if (uname(&u) != 0) die("uname");
    LOG("OS165_UNAME sysname=%s nodename=%s release=%s machine=%s",
        u.sysname, u.nodename, u.release, u.machine);
    LOG("OS165_BEGIN nonce=%s mode=%s pid=%d uid=%u",
        token, mode, (int)getpid(), (unsigned)getuid());

    drop_privs_and_env(is_linux);
    LOG("OS165_SESSION uid=%u pid=%d mode=%s", (unsigned)getuid(), (int)getpid(), mode);

    if (strcmp(mode, "xkb_clip") == 0) run_xkb_clip();
    else if (strcmp(mode, "dmabuf_dir") == 0) run_dmabuf(false);
    else if (strcmp(mode, "dmabuf_fc") == 0) run_dmabuf(true);
    else if (strcmp(mode, "alpha_gate") == 0) run_alpha_gate();
    else if (strcmp(mode, "dpms") == 0) run_dpms();
    else if (is_linux) {
        run_xkb_clip();
        run_dmabuf(false);
        run_dmabuf(true);
        run_alpha_gate();
        run_dpms();
    } else {
        die("unknown-mode");
    }

    LOG("OS165_END nonce=%s mode=%s rc=0", token, mode);
    return 0;
}
