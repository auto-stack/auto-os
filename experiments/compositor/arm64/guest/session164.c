/* PLAN-164 (Track 2 Phase 1). Unified ARM64 guest supervisor for native DRM/KMS
 * `auto-compositor` on BOTH Aunix ARM64 KVM (Linux 6.18) and StarryOS ARM64 KVM (0 patches).
 *
 * Protocol:
 *   - Aunix: invoked as `/run/os153/bin/supervise <token> linux` (runs direct -> force-composite -> boot1 -> boot2)
 *   - StarryOS: prints `OS164_READY pid=<pid>\n` and reads `<mode> <token> <persist_nonce>\n` on stdin.
 *
 * Modes:
 *   direct          - DRM/KMS fullscreen Direct Scanout -> popup Composite Fallback -> return Direct -> 550ms idle
 *   force-composite - same fullscreen scene with `--force-composite` (pixel-exact control, direct_commits=0)
 *   boot1           - auto-compositor DRM/KMS + auto-RQHost Counter (adopt) + notes_pad +
 *                     sacrificial crash_probe (SIGKILL fault isolation) -> Counter +2, NotesPad rev=2,
 *                     close Counter (adopt bad_desc=0), NotesPad rev=3 + persist_nonce -> close -> sync
 *   boot2           - cold-reboot readback on same /data: verify note.dat + ftruncate/fsync/unlink/sync +
 *                     auto-compositor DRM/KMS + notes_pad (loaded rev=3) + independent Counter -> close both
 *   linux           - Aunix single-boot ground truth: direct + force-composite + boot1 + boot2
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
#define RT   "/tmp/os164-runtime"
#define HOME_DIR "/tmp/os164-home"
#define COMP ROOT "/bin/auto-compositor"
#define DRM_CLIENT ROOT "/bin/drm_client"
#define NOTES ROOT "/bin/notes_pad"
#define ADOPT ROOT "/bin/adopt"
#define UI_DESKTOP ROOT "/bin/ui-desktop"
#define RQHOST_TOOL ROOT "/bin/auto-ui-tool"
#define PKG_ROOT_GOOD ROOT "/packages"
#define RELEASE  ROOT "/releases/counter.release.json"
#define FONTS_CONF ROOT "/etc/fonts.conf"
#define XKB_ROOT "/nix/store/77rf5xg2szjglbp9faj7pw32q2ayyfip-xkeyboard-config-2.47/share/X11/xkb"
#define RQ_SOCK RT "/autoos-rq/autodesk-rqhost.sock"
#define RQ_APP1_SOCK RT "/autoos-rq/autodesk-rqhost-app-1.sock"

#define LOG(fmt, ...) do { \
    char _b[1024]; \
    int _n = snprintf(_b, sizeof _b, fmt "\n", __VA_ARGS__); \
    if (_n > 0) { \
        ssize_t _w = write(1, _b, (size_t)(_n < (int)sizeof _b ? _n : (int)sizeof _b - 1)); \
        (void)_w; \
    } \
} while (0)

static void die(const char *what) {
    LOG("OS164_ERROR op=%s errno=%d", what, errno);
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
    LOG("OS164_SESSION spawn pid=%d path=%s", (int)pid, argv[0]);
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
    LOG("OS164_SESSION wait role=%s pid=%d status=%d rc=%d", role, (int)pid, st, rc);
    return rc;
}

static const char *find_input_dev(bool want_abs) {
    static char tablet_path[64];
    static char kbd_path[64];
    char *dst = want_abs ? tablet_path : kbd_path;
    for (int i = 0; i < 16; ++i) {
        snprintf(dst, 64, "/dev/input/event%d", i);
        int fd = open(dst, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
        if (fd < 0) continue;
        unsigned long evbits = 0;
        if (ioctl(fd, EVIOCGBIT(0, sizeof evbits), &evbits) >= 0) {
            bool has_abs = (evbits & (1UL << EV_ABS)) != 0;
            bool has_key = (evbits & (1UL << EV_KEY)) != 0;
            close(fd);
            if (want_abs && has_abs) return dst;
            if (!want_abs && !has_abs && has_key) return dst;
        } else {
            close(fd);
        }
    }
    return want_abs ? "/dev/input/event1" : "/dev/input/event0";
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

static void drop_privs_and_env(bool is_linux, const char *data_file, const char *pnonce) {
    (void)chmod("/dev/dri/card0", 0666);
    for (int i = 0; i < 16; ++i) {
        char p[64];
        snprintf(p, sizeof p, "/dev/input/event%d", i);
        (void)chmod(p, 0666);
    }
    if (is_linux) {
        (void)mkdir("/tmp/os164-aunix-data", 0777);
        (void)chmod("/tmp/os164-aunix-data", 0777);
        (void)mkdir("/tmp/os164-aunix-data/session", 0777);
        (void)chmod("/tmp/os164-aunix-data/session", 0777);
    } else {
        (void)mkdir("/data", 0777);
        (void)chmod("/data", 0777);
        (void)mkdir("/data/session", 0777);
        (void)chmod("/data/session", 0777);
    }

    if (setgid(1000) != 0 || setuid(1000) != 0 || getuid() != 1000 || geteuid() != 1000)
        die("drop-privs");
    if (setuid(0) != -1 || errno != EPERM) die("priv-regained");

    int fd = open("/ro_deny_164", O_CREAT | O_WRONLY, 0644);
    if (fd >= 0) {
        close(fd);
        die("root-writable-uid1000");
    }
    LOG("OS164_RO_DENY ok=1 mode=%s errno=%d", is_linux ? "aunix" : "starryos", errno);

    (void)mkdir(RT, 0700);
    (void)mkdir(HOME_DIR, 0700);
    (void)unlink(RT "/wayland-0");
    (void)unlink(RQ_SOCK);
    (void)unlink(RQ_APP1_SOCK);

    must_env("XDG_RUNTIME_DIR", RT);
    must_env("WAYLAND_DISPLAY", "wayland-0");
    must_env("OS164_INPUT_DEV", find_input_dev(true));
    must_env("HOME", HOME_DIR);
    must_env("FONTCONFIG_FILE", FONTS_CONF);
    must_env("XKB_CONFIG_ROOT", XKB_ROOT);
    must_env("XDG_DATA_DIRS", ROOT "/share:/usr/share");
    must_env("LANG", "C.UTF-8");
    must_env("ICED_BACKEND", "tiny-skia");
    must_env("MALLOC_ARENA_MAX", "1");
    must_env("AUTO_OS_RQHOST_LAUNCHER", RQHOST_TOOL);
    must_env("OS162_DATA_FILE", data_file);
    must_env("OS162_NONCE", pnonce);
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
    usleep(250000);
    (void)kill(pid, SIGTERM);
    int rc = collect(pid, "auto-compositor");
    if (rc != 0) die("compositor-rc");
}

static void run_direct_case(bool force_composite) {
    const char *tag = force_composite ? "fc" : "dir";
    LOG("OS164_PHASE begin=%s force_composite=%d", tag, force_composite ? 1 : 0);
    KbdSet kbd = open_kbd();
    pid_t comp = start_compositor(force_composite);

    char *fs_argv[] = { DRM_CLIENT, "--fullscreen", NULL };
    pid_t fs = spawn(fs_argv);
    usleep(200000);
    LOG("OS164_STAGE phase=%s stage=fs_ready", tag);
    wait_key_f9(&kbd);

    if (!force_composite) {
        char *pop_argv[] = { DRM_CLIENT, "--popup", NULL };
        pid_t pop = spawn(pop_argv);
        usleep(200000);
        LOG("OS164_STAGE phase=%s stage=popup_ready", tag);
        wait_key_f9(&kbd);

        (void)kill(pop, SIGTERM);
        if (collect(pop, "drm-popup") != 0) die("popup-rc");
        usleep(200000);
        LOG("OS164_STAGE phase=%s stage=returned_direct", tag);
        wait_key_f9(&kbd);

        /* 550 ms idle window with zero input and zero buffer commits -> idle_commits must stay 0 */
        usleep(550000);
        LOG("OS164_STAGE phase=%s stage=idle_done", tag);
    }

    (void)kill(fs, SIGTERM);
    if (collect(fs, "drm-fullscreen") != 0) die("fullscreen-rc");
    close_kbd(&kbd);
    stop_compositor(comp);
    LOG("OS164_PHASE end=%s rc=0", tag);
}

static void run_boot1(const char *data_file, const char *pnonce) {
    LOG("OS164_PHASE begin=boot1 nonce=%s", pnonce);
    (void)unlink(data_file);
    (void)unlink(RQ_SOCK);
    (void)unlink(RQ_APP1_SOCK);

    KbdSet kbd = open_kbd();
    pid_t comp = start_compositor(false);

    /* Slot 0: real AutoUI autonix-counter via ui-desktop + auto-RQHost wrapped in adopt */
    char *cnt_argv[] = {
        ADOPT, UI_DESKTOP, "--launch-installed", "counter",
        "--render-mode", "rq",
        "--packages-root", PKG_ROOT_GOOD,
        "--release-manifest", RELEASE,
        NULL,
    };
    pid_t cnt = spawn(cnt_argv);
    wait_file_step(RQ_APP1_SOCK, 20000, 100);

    /* Slot 1: standard Wayland persistent NotesPad */
    char *notes_argv[] = { NOTES, NULL };
    pid_t notes = spawn(notes_argv);

    /* Slot 2: sacrificial Wayland client killed abruptly via SIGKILL on host F9 */
    char *crash_argv[] = { DRM_CLIENT, "--crash", NULL };
    pid_t crash = spawn(crash_argv);
    LOG("OS164_CRASH stage=ready pid=%d", (int)crash);
    wait_key_f9(&kbd);
    close_kbd(&kbd);

    if (kill(crash, SIGKILL) != 0) die("sigkill-crash");
    int crc = collect(crash, "crash-probe");
    if (crc != 128 + SIGKILL) die("crash-rc");
    usleep(30000);
    LOG("OS164_CRASH stage=killed pid=%d sig=9", (int)crash);

    /* Host drives Counter +2, NotesPad rev=2, closes Counter, NotesPad rev=3, closes NotesPad */
    int cnt_rc = collect(cnt, "counter-rq");
    if (cnt_rc != 0) die("counter-rq-rc");
    LOG("OS164_STAGE phase=boot1 stage=counter_closed pid=%d rc=%d", (int)cnt, cnt_rc);

    int notes_rc = collect(notes, "notes-pad");
    if (notes_rc != 0) die("notes-pad-rc");
    LOG("OS164_STAGE phase=boot1 stage=notes_closed pid=%d rc=%d", (int)notes, notes_rc);

    stop_compositor(comp);

    int fd = open(data_file, O_RDONLY);
    if (fd < 0) die("boot1-readback-open");
    char buf[256] = {0};
    ssize_t n = read(fd, buf, sizeof buf - 1);
    close(fd);
    int rev = 0;
    char nc[128] = {0};
    if (n <= 0 || sscanf(buf, "OS162_NOTE rev=%d nonce=%127s", &rev, nc) != 2 ||
        rev != 3 || strcmp(nc, pnonce) != 0) {
        LOG("OS164_ERROR op=boot1-verify got_rev=%d got_nonce=%s", rev, nc);
        exit(126);
    }
    sync();
    LOG("OS164_PERSIST_SAVED rev=%d nonce=%s path=%s", rev, nc, data_file);
    LOG("OS164_PHASE end=boot1 rc=%d", 0);
}

static void run_boot2(const char *data_file, const char *pnonce) {
    LOG("OS164_PHASE begin=boot2 nonce=%s", pnonce);
    int fd = open(data_file, O_RDONLY);
    if (fd < 0) die("boot2-open-persisted");
    char buf[256] = {0};
    ssize_t n = read(fd, buf, sizeof buf - 1);
    close(fd);
    int rev = 0;
    char nc[128] = {0};
    if (n <= 0 || sscanf(buf, "OS162_NOTE rev=%d nonce=%127s", &rev, nc) != 2 ||
        rev != 3 || strcmp(nc, pnonce) != 0) {
        LOG("OS164_ERROR op=boot2-verify got_rev=%d got_nonce=%s want=%s", rev, nc, pnonce);
        exit(126);
    }

    char scratch[560];
    snprintf(scratch, sizeof scratch, "%s.trunc", data_file);
    int tfd = open(scratch, O_CREAT | O_RDWR | O_TRUNC, 0644);
    if (tfd < 0 || write(tfd, "0123456789", 10) != 10 || ftruncate(tfd, 4) != 0 || fsync(tfd) != 0)
        die("boot2-ftruncate");
    close(tfd);
    struct stat st;
    if (stat(scratch, &st) != 0 || st.st_size != 4) die("boot2-stat-trunc");
    if (unlink(scratch) != 0) die("boot2-unlink");
    sync();
    LOG("OS164_PERSIST_VERIFY ok=1 rev=%d nonce=%s path=%s", rev, nc, data_file);

    pid_t comp = start_compositor(false);
    char *notes_argv[] = { NOTES, NULL };
    pid_t notes = spawn(notes_argv);

    char *cnt_argv[] = {
        UI_DESKTOP, "--launch-installed", "counter",
        "--render-mode", "independent",
        "--packages-root", PKG_ROOT_GOOD,
        "--release-manifest", RELEASE,
        NULL,
    };
    pid_t cnt = spawn(cnt_argv);

    int cnt_rc = collect(cnt, "counter-ind");
    int notes_rc = collect(notes, "notes-pad-reboot");
    if (cnt_rc != 0 || notes_rc != 0) die("boot2-app-rc");
    stop_compositor(comp);
    LOG("OS164_PHASE end=boot2 rc=%d", 0);
}

static void read_challenge(char *mode, char *token, char *pnonce, size_t pcap) {
    LOG("OS164_READY pid=%d", (int)getpid());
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
    pnonce[0] = '\0';
    int matched = sscanf(line, "%63s %127s %127s", mode, token, pnonce);
    if (matched < 2) die("challenge-format");
    if (matched < 3 || pnonce[0] == '\0') snprintf(pnonce, pcap, "%s", token);
}

int main(int argc, char **argv) {
    setvbuf(stdout, NULL, _IONBF, 0);
    setvbuf(stderr, NULL, _IONBF, 0);
    signal(SIGHUP, SIG_IGN);

    char mode[64] = "";
    char token[128] = "none";
    char pnonce[128] = "none";
    bool is_linux = false;

    if (argc >= 3) {
        snprintf(token, sizeof token, "%s", argv[1]);
        snprintf(mode, sizeof mode, "%s", argv[2]);
        snprintf(pnonce, sizeof pnonce, "%s", (argc >= 4) ? argv[3] : argv[1]);
        is_linux = (strcmp(mode, "linux") == 0);
    } else {
        read_challenge(mode, token, pnonce, sizeof pnonce);
    }

    struct utsname u;
    if (uname(&u) != 0) die("uname");
    LOG("OS164_UNAME sysname=%s nodename=%s release=%s machine=%s",
        u.sysname, u.nodename, u.release, u.machine);
    LOG("OS164_BEGIN nonce=%s mode=%s persist_nonce=%s pid=%d uid=%u",
        token, mode, pnonce, (int)getpid(), (unsigned)getuid());

    const char *data_file = is_linux ? "/tmp/os164-aunix-data/session/note.dat" : "/data/session/note.dat";
    drop_privs_and_env(is_linux, data_file, pnonce);
    LOG("OS164_SESSION uid=%u pid=%d mode=%s", (unsigned)getuid(), (int)getpid(), mode);

    if (strcmp(mode, "direct") == 0) {
        run_direct_case(false);
    } else if (strcmp(mode, "force-composite") == 0) {
        run_direct_case(true);
    } else if (strcmp(mode, "boot1") == 0) {
        run_boot1(data_file, pnonce);
    } else if (strcmp(mode, "boot2") == 0) {
        run_boot2(data_file, pnonce);
    } else if (is_linux) {
        run_direct_case(false);
        run_direct_case(true);
        run_boot1(data_file, pnonce);
        run_boot2(data_file, pnonce);
    } else {
        die("unknown-mode");
    }

    LOG("OS164_END nonce=%s mode=%s rc=0", token, mode);
    return 0;
}
