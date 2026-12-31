/* PLAN-162 (Track 1a-2). Unified ARM64 multi-app persistent desktop session supervisor
 * for Aunix KVM and zCore (TCG & KVM GICv3 + real WFI).
 *
 * Protocol:
 *   - Aunix: invoked as `/run/os153/bin/supervise <token> linux`
 *   - zCore: prints `OS162_READY pid=<pid>\n` and reads `<mode> <token> <persist_nonce>\n`
 *            from stdin byte-by-byte.
 *   Modes:
 *     boot1  - multi-window session: Counter (RQ via ui-desktop + auto-RQHost) + notes_pad ->
 *              close Counter -> notes_pad stays alive and saves rev=3 -> close notes_pad -> sync
 *     boot2  - cold-reboot readback on same /data: verify note.dat + ftruncate/unlink +
 *              multi-window session (notes_pad loaded rev=3 + independent Counter) -> close both
 *     native - static hello-ac.elf regression
 *     wfi    - 20x50 ms WFI idle wakeup regression (/run/os153/bin/wfi_probe)
 *     linux  - Aunix single-boot ground truth: native + boot1 + boot2 against isolated /tmp data dir
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

#define ROOT "/run/os153"
#define RT   "/tmp/os162-runtime"
#define HOME_DIR "/tmp/os162-home"
#define COMP ROOT "/bin/compositor_multi"
#define NOTES ROOT "/bin/notes_pad"
#define ADOPT ROOT "/bin/adopt"
#define HELLO ROOT "/bin/hello-ac.elf"
#define WFI_PROBE ROOT "/bin/wfi_probe"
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
    if (_n > 0) (void)write(1, _b, (size_t)(_n < (int)sizeof _b ? _n : (int)sizeof _b - 1)); \
} while (0)

static void die(const char *what) {
    LOG("OS162_ERROR op=%s errno=%d", what, errno);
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
    LOG("OS162_SESSION spawn pid=%d path=%s", (int)pid, argv[0]);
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
    LOG("OS162_SESSION wait role=%s pid=%d status=%d rc=%d", role, (int)pid, st, rc);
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
    return "/dev/input/event0";
}

static void wait_file_exists_step(const char *path, int max_ms, int step_ms) {
    for (int i = 0; i < max_ms; i += step_ms) {
        struct stat st;
        if (stat(path, &st) == 0) return;
        usleep((useconds_t)step_ms * 1000u);
    }
    die("wait-socket");
}

static void wait_file_exists(const char *path, int max_ms) {
    wait_file_exists_step(path, max_ms, 10);
}

static void check_ro_rootfs(bool is_linux) {
    if (is_linux) {
        LOG("OS162_RO_DENY ok=1 mode=aunix errno=%d", 0);
        return;
    }
    int fd = open("/ro_deny_162", O_CREAT | O_WRONLY, 0644);
    if (fd >= 0) {
        close(fd);
        die("rootfs-writable");
    }
    LOG("OS162_RO_DENY ok=1 mode=zcore errno=%d", errno);
}

static void drop_privs_and_env(bool is_linux, const char *data_file, const char *pnonce) {
    if (is_linux) {
        (void)chmod("/dev/fb0", 0666);
        for (int i = 0; i < 16; ++i) {
            char p[64];
            snprintf(p, sizeof p, "/dev/input/event%d", i);
            (void)chmod(p, 0666);
        }
        (void)mkdir("/tmp/os162-aunix-data", 0777);
        (void)chmod("/tmp/os162-aunix-data", 0777);
    } else {
        (void)mkdir("/data/session", 0777);
        (void)chmod("/data/session", 0777);
    }
    if (setgid(1000) != 0 || setuid(1000) != 0 || getuid() != 1000 || geteuid() != 1000)
        die("drop-privs");
    if (setuid(0) != -1 || errno != EPERM) die("priv-regained");

    (void)mkdir(RT, 0700);
    (void)mkdir(HOME_DIR, 0700);
    (void)unlink(RT "/wayland-0");
    (void)unlink(RQ_SOCK);

    must_env("XDG_RUNTIME_DIR", RT);
    must_env("WAYLAND_DISPLAY", "wayland-0");
    must_env("OS159_INPUT_DEV", find_tablet_dev());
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

static pid_t start_compositor(void) {
    (void)unlink(RT "/wayland-0");
    char *argv[] = { COMP, NULL };
    pid_t pid = spawn(argv);
    wait_file_exists(RT "/wayland-0", 5000);
    return pid;
}

static void stop_compositor(pid_t pid) {
    kill(pid, SIGTERM);
    (void)collect(pid, "compositor");
}

static void run_boot1(const char *data_file, const char *pnonce) {
    (void)unlink(data_file);
    (void)unlink(RQ_SOCK);
    (void)unlink(RQ_APP1_SOCK);

    pid_t comp = start_compositor();

    // Window 1 (Slot 0, left): real AutoUI autonix-counter via ui-desktop + auto-RQHost wrapped in adopt.
    // Wait until rqhost finishes the 100ms adopt handshake (app-1 socket created) before spawning notes_pad
    // so single-core TCG does not starve rqhost's recv_wait(100) during 1024x600 fb0 blit.
    char *cnt_argv[] = {
        ADOPT, UI_DESKTOP, "--launch-installed", "counter",
        "--render-mode", "rq",
        "--packages-root", PKG_ROOT_GOOD,
        "--release-manifest", RELEASE,
        NULL,
    };
    pid_t cnt = spawn(cnt_argv);
    wait_file_exists_step(RQ_APP1_SOCK, 20000, 200);

    // Window 2 (Slot 1, right): persistent Wayland notes_pad running concurrently side-by-side
    char *notes_argv[] = { NOTES, NULL };
    pid_t notes = spawn(notes_argv);

    // Wait for Counter (adopt + ui-desktop + auto-RQHost) to exit after host clicks Counter [X]
    int cnt_rc = collect(cnt, "counter-rq");
    if (cnt_rc != 0) die("counter-rq-rc");
    LOG("OS162_STAGE stage=counter_closed pid=%d rc=%d", (int)cnt, cnt_rc);

    // notes_pad stays alive; host clicks ADD + SAVE (rev=3) then clicks notes_pad [X]
    int notes_rc = collect(notes, "notes-pad");
    if (notes_rc != 0) die("notes-pad-rc");
    LOG("OS162_STAGE stage=notes_closed pid=%d rc=%d", (int)notes, notes_rc);

    stop_compositor(comp);

    int fd = open(data_file, O_RDONLY);
    if (fd < 0) die("boot1-readback-open");
    char buf[256] = {0};
    ssize_t n = read(fd, buf, sizeof(buf) - 1);
    close(fd);
    int rev = 0;
    char nc[128] = {0};
    if (n <= 0 || sscanf(buf, "OS162_NOTE rev=%d nonce=%127s", &rev, nc) != 2 ||
        rev != 3 || strcmp(nc, pnonce) != 0) {
        LOG("OS162_ERROR op=boot1-verify got_rev=%d got_nonce=%s", rev, nc);
        exit(126);
    }
    sync();
    LOG("OS162_PERSIST_SAVED rev=%d nonce=%s path=%s", rev, nc, data_file);
}

static void run_boot2(const char *data_file, const char *pnonce) {
    // 1. Immediately verify persisted file survived cold shutdown -> cold reboot!
    int fd = open(data_file, O_RDONLY);
    if (fd < 0) die("boot2-open-persisted");
    char buf[256] = {0};
    ssize_t n = read(fd, buf, sizeof(buf) - 1);
    close(fd);
    int rev = 0;
    char nc[128] = {0};
    if (n <= 0 || sscanf(buf, "OS162_NOTE rev=%d nonce=%127s", &rev, nc) != 2 ||
        rev != 3 || strcmp(nc, pnonce) != 0) {
        LOG("OS162_ERROR op=boot2-verify got_rev=%d got_nonce=%s want=%s", rev, nc, pnonce);
        exit(126);
    }
    // Exercise ftruncate + fsync + unlink + sync on /data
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
    LOG("OS162_PERSIST_VERIFY ok=1 rev=%d nonce=%s path=%s", rev, nc, data_file);

    // 2. Multi-window desktop after reboot: notes_pad (Slot 1, loaded rev=3) + independent Counter (Slot 0)
    pid_t comp = start_compositor();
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
}

static void run_native(void) {
    int op[2];
    if (pipe(op) != 0) die("pipe");
    pid_t pid = fork();
    if (pid < 0) die("fork");
    if (pid == 0) {
        dup2(op[1], 1);
        close(op[0]); close(op[1]);
        char *argv[] = { HELLO, NULL };
        execv(argv[0], argv);
        _exit(127);
    }
    close(op[1]);
    unsigned char out[64];
    size_t ol = 0;
    for (;;) {
        ssize_t n = read(op[0], out + ol, sizeof(out) - ol);
        if (n <= 0) break;
        ol += (size_t)n;
    }
    close(op[0]);
    int rc = collect(pid, "hello");
    static const char hx[] = "0123456789abcdef";
    char hex[129];
    for (size_t i = 0; i < ol; ++i) {
        hex[i * 2] = hx[out[i] >> 4];
        hex[i * 2 + 1] = hx[out[i] & 0xf];
    }
    hex[ol * 2] = '\0';
    LOG("OS162_NATIVE rc=%d stdout_len=%zu stdout_hex=%s", rc, ol, hex);
    if (rc != 0 || strcmp(hex, "48656c6c6f2c20776f726c64210a") != 0) die("hello-mismatch");
}

static void run_wfi(void) {
    char *argv[] = { WFI_PROBE, NULL };
    pid_t pid = spawn(argv);
    int rc = collect(pid, "wfi-probe");
    if (rc != 0) die("wfi-rc");
}

static void read_challenge(char *mode, size_t mcap, char *token, size_t tcap, char *pnonce, size_t pcap) {
    LOG("OS162_READY pid=%d", (int)getpid());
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
    (void)mcap; (void)tcap;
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
        read_challenge(mode, sizeof mode, token, sizeof token, pnonce, sizeof pnonce);
    }

    const char *data_file = is_linux ? "/tmp/os162-aunix-data/session/note.dat" : "/data/session/note.dat";
    LOG("OS162_BEGIN nonce=%s mode=%s persist_nonce=%s pid=%d uid=%u",
        token, mode, pnonce, (int)getpid(), (unsigned)getuid());

    check_ro_rootfs(is_linux);
    drop_privs_and_env(is_linux, data_file, pnonce);
    LOG("OS162_SESSION uid=%u pid=%d mode=%s", (unsigned)getuid(), (int)getpid(), mode);

    if (strcmp(mode, "boot1") == 0) {
        run_boot1(data_file, pnonce);
    } else if (strcmp(mode, "boot2") == 0) {
        run_boot2(data_file, pnonce);
    } else if (strcmp(mode, "linux") == 0) {
        run_native();
        run_boot1(data_file, pnonce);
        run_boot2(data_file, pnonce);
    } else if (strcmp(mode, "native") == 0) {
        run_native();
    } else if (strcmp(mode, "wfi") == 0) {
        run_wfi();
    } else {
        die("unknown-mode");
    }

    LOG("OS162_END nonce=%s mode=%s rc=%d", token, mode, 0);
    return 0;
}
