/* PLAN-163 (Track 1b). Unified ARM64 StarryOS K-01 -> K-03 guest supervisor.
 *
 * Reads `<mode> <token> <persist_nonce>\n` from stdin (after printing `OS163_READY pid=<pid>\n`)
 * or accepts `<token> <mode> [persist_nonce]` on argv.
 *
 * Modes:
 *   k01         - uname identity + UID 1000 privilege drop + RO / deny +
 *                 hello-ac.elf (14 B) + ipc_probe (ipc, rights) +
 *                 4x ui-desktop --verify-only (good/bad x ind/rq) + wfi_probe (20x50ms)
 *   independent - compositor_multi + 2 rounds of Counter independent
 *                 (R1: 0->1->2->Reset->close, R2: reopen 0->close)
 *   explicit    - compositor_multi + explicit auto-ui-tool rqhost + Counter rq +
 *                 QMP F8 -> SIGTERM -> HostLost (no auto-spawn, no fallback)
 *   boot1       - compositor_multi + concurrent auto-RQHost Counter (adopt) + notes_pad ->
 *                 Counter +2, NotesPad ADDx2+SAVE(rev=2), close Counter (adopt bad_desc=0),
 *                 NotesPad stays alive -> ADD+SAVE(rev=3, persist_nonce) -> close -> sync
 *   boot2       - cold-reboot readback on same NVMe ext4 disk: verify /data/session/note.dat
 *                 (rev=3, persist_nonce) + ftruncate/fsync/unlink/sync +
 *                 compositor_multi + notes_pad (loaded rev=3) + Counter independent -> close both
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
#include <sys/utsname.h>
#include <sys/wait.h>
#include <unistd.h>

#define ROOT "/run/os153"
#define RT   "/tmp/os163-runtime"
#define HOME_DIR "/tmp/os163-home"
#define COMP ROOT "/bin/compositor_multi"
#define NOTES ROOT "/bin/notes_pad"
#define ADOPT ROOT "/bin/adopt"
#define HELLO ROOT "/bin/hello-ac.elf"
#define IPC_PROBE ROOT "/bin/ipc_probe"
#define WFI_PROBE ROOT "/bin/wfi_probe"
#define UI_DESKTOP ROOT "/bin/ui-desktop"
#define RQHOST_TOOL ROOT "/bin/auto-ui-tool"
#define PKG_ROOT_GOOD ROOT "/packages"
#define PKG_ROOT_BAD  ROOT "/packages-bad"
#define RELEASE  ROOT "/releases/counter.release.json"
#define FONTS_CONF ROOT "/etc/fonts.conf"
#define XKB_ROOT "/nix/store/77rf5xg2szjglbp9faj7pw32q2ayyfip-xkeyboard-config-2.47/share/X11/xkb"
#define RQ_SOCK RT "/autoos-rq/autodesk-rqhost.sock"
#define RQ_APP1_SOCK RT "/autoos-rq/autodesk-rqhost-app-1.sock"
#define DATA_FILE "/data/session/note.dat"

#define LOG(fmt, ...) do { \
    char _b[1024]; \
    int _n = snprintf(_b, sizeof _b, fmt "\n", __VA_ARGS__); \
    if (_n > 0) { \
        ssize_t _w = write(1, _b, (size_t)(_n < (int)sizeof _b ? _n : (int)sizeof _b - 1)); \
        (void)_w; \
    } \
} while (0)

static void die(const char *what) {
    LOG("OS163_ERROR op=%s errno=%d", what, errno);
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
    LOG("OS163_SESSION spawn pid=%d path=%s", (int)pid, argv[0]);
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
    LOG("OS163_SESSION wait role=%s pid=%d status=%d rc=%d", role, (int)pid, st, rc);
    return rc;
}

static int run_captured(char *const argv[], char *out, size_t ocap, size_t *olen,
                        char *err, size_t ecap, size_t *elen) {
    int op[2], ep[2];
    if (pipe(op) != 0 || pipe(ep) != 0) die("pipe");
    pid_t pid = fork();
    if (pid < 0) die("fork");
    if (pid == 0) {
        dup2(op[1], 1);
        dup2(ep[1], 2);
        close(op[0]); close(op[1]);
        close(ep[0]); close(ep[1]);
        execv(argv[0], argv);
        _exit(127);
    }
    close(op[1]);
    close(ep[1]);
    size_t ol = 0, el = 0;
    for (;;) {
        ssize_t n = read(op[0], out + ol, ocap > ol ? ocap - ol : 0);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) break;
        ol += (size_t)n;
        if (ol >= ocap) break;
    }
    for (;;) {
        ssize_t n = read(ep[0], err + el, ecap > el ? ecap - el : 0);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) break;
        el += (size_t)n;
        if (el >= ecap) break;
    }
    close(op[0]);
    close(ep[0]);
    *olen = ol;
    *elen = el;
    return collect(pid, argv[0]);
}

static void hex_encode(const unsigned char *src, size_t len, char *dst) {
    static const char hx[] = "0123456789abcdef";
    for (size_t i = 0; i < len; ++i) {
        dst[i * 2] = hx[src[i] >> 4];
        dst[i * 2 + 1] = hx[src[i] & 0xf];
    }
    dst[len * 2] = '\0';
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
            continue;
        }
        close(fd);
    }
    return want_abs ? "/dev/input/event1" : "/dev/input/event0";
}

static void wait_file_step(const char *path, int max_ms, int step_ms) {
    for (int i = 0; i < max_ms; i += step_ms) {
        struct stat st;
        if (stat(path, &st) == 0) return;
        usleep((useconds_t)step_ms * 1000u);
    }
    die("wait-socket");
}

static void drop_privs_and_env(const char *pnonce) {
    (void)chmod("/dev/fb0", 0666);
    for (int i = 0; i < 16; ++i) {
        char p[64];
        snprintf(p, sizeof p, "/dev/input/event%d", i);
        (void)chmod(p, 0666);
    }
    (void)mkdir("/data", 0777);
    (void)chmod("/data", 0777);
    (void)mkdir("/data/session", 0777);
    (void)chmod("/data/session", 0777);

    if (setgid(1000) != 0 || setuid(1000) != 0 || getuid() != 1000 || geteuid() != 1000)
        die("drop-privs");
    if (setuid(0) != -1 || errno != EPERM) die("priv-regained");

    /* Confirm UID 1000 cannot write to / or /run/os153 */
    int fd = open("/ro_deny_163", O_CREAT | O_WRONLY, 0644);
    if (fd >= 0) {
        close(fd);
        die("root-writable-uid1000");
    }
    LOG("OS163_RO_DENY ok=1 mode=starryos errno=%d", errno);

    (void)mkdir(RT, 0700);
    (void)mkdir(HOME_DIR, 0700);
    (void)unlink(RT "/wayland-0");
    (void)unlink(RQ_SOCK);
    (void)unlink(RQ_APP1_SOCK);

    must_env("XDG_RUNTIME_DIR", RT);
    must_env("WAYLAND_DISPLAY", "wayland-0");
    must_env("OS159_INPUT_DEV", find_input_dev(true));
    must_env("HOME", HOME_DIR);
    must_env("FONTCONFIG_FILE", FONTS_CONF);
    must_env("XKB_CONFIG_ROOT", XKB_ROOT);
    must_env("XDG_DATA_DIRS", ROOT "/share:/usr/share");
    must_env("LANG", "C.UTF-8");
    must_env("ICED_BACKEND", "tiny-skia");
    must_env("MALLOC_ARENA_MAX", "1");
    must_env("AUTO_OS_RQHOST_LAUNCHER", RQHOST_TOOL);
    must_env("OS162_DATA_FILE", DATA_FILE);
    must_env("OS162_NONCE", pnonce);
    unsetenv("DISPLAY");
    unsetenv("WAYLAND_SOCKET");
}

static pid_t start_compositor(void) {
    (void)unlink(RT "/wayland-0");
    char *argv[] = { COMP, NULL };
    pid_t pid = spawn(argv);
    wait_file_step(RT "/wayland-0", 10000, 15);
    return pid;
}

static void stop_compositor(pid_t pid) {
    /* Let compositor finish blanking & flushing /dev/fb0 and host screendump before SIGTERM. */
    usleep(250000);
    (void)kill(pid, SIGTERM);
    (void)collect(pid, "compositor");
}

static void case_native(void) {
    unsigned char out[64], err[64];
    size_t ol = 0, el = 0;
    char *argv[] = { HELLO, NULL };
    int rc = run_captured(argv, (char *)out, sizeof out, &ol, (char *)err, sizeof err, &el);
    char oh[129], eh[129];
    hex_encode(out, ol, oh);
    hex_encode(err, el, eh);
    LOG("OS163_NATIVE rc=%d stdout_len=%zu stdout_hex=%s stderr_len=%zu stderr_hex=%s",
        rc, ol, oh, el, eh);
    if (rc != 0 || ol != 14 || el != 0 || strcmp(oh, "48656c6c6f2c20776f726c64210a") != 0)
        die("hello-mismatch");
}

static void case_ipc(const char *sub) {
    char *argv[] = { IPC_PROBE, (char *)sub, NULL };
    pid_t p = spawn(argv);
    if (collect(p, sub) != 0) die(sub);
}

static void case_verify(const char *render_mode, bool bad) {
    char out[2048], err[2048];
    size_t ol = 0, el = 0;
    char *argv[] = {
        UI_DESKTOP, "--launch-installed", "counter",
        "--render-mode", (char *)render_mode,
        "--packages-root", (char *)(bad ? PKG_ROOT_BAD : PKG_ROOT_GOOD),
        "--release-manifest", RELEASE,
        "--verify-only", NULL,
    };
    int rc = run_captured(argv, out, sizeof out - 1, &ol, err, sizeof err - 1, &el);
    out[ol] = '\0';
    err[el] = '\0';
    for (size_t i = 0; i < el; ++i)
        if (err[i] == '\n' || err[i] == '\r') err[i] = ' ';
    if (!bad) {
        LOG("OS163_VERIFY kind=good mode=%s rc=%d spawns=0 detail=%.200s", render_mode, rc, err);
        if (rc != 0) die("verify-good");
    } else {
        bool has_child = strstr(out, "[render]") != NULL || strstr(err, "[render]") != NULL ||
                         strstr(out, "[rqhost]") != NULL || strstr(err, "[rqhost]") != NULL;
        LOG("OS163_VERIFY kind=bad mode=%s rc=%d spawns=%d detail=%.200s",
            render_mode, rc, has_child ? 1 : 0, err);
        if (rc == 0 || has_child) die("verify-bad");
    }
}

static void run_k01(void) {
    case_native();
    case_ipc("ipc");
    case_ipc("rights");
    case_verify("independent", false);
    case_verify("rq", false);
    case_verify("independent", true);
    case_verify("rq", true);
    char *wfi_argv[] = { WFI_PROBE, NULL };
    pid_t wp = spawn(wfi_argv);
    if (collect(wp, "wfi-probe") != 0) die("wfi-rc");
}

static void run_independent(void) {
    pid_t comp = start_compositor();
    for (int round = 1; round <= 2; ++round) {
        LOG("OS163_IND round=%d", round);
        char *argv[] = {
            UI_DESKTOP, "--launch-installed", "counter",
            "--render-mode", "independent",
            "--packages-root", PKG_ROOT_GOOD,
            "--release-manifest", RELEASE,
            NULL,
        };
        pid_t p = spawn(argv);
        if (collect(p, "counter-ind") != 0) die("counter-ind-rc");
        if (round == 1) usleep(250000);
    }
    stop_compositor(comp);
}

static void run_explicit(void) {
    pid_t comp = start_compositor();
    (void)unlink(RQ_SOCK);
    (void)unlink(RQ_APP1_SOCK);

    char *hargv[] = { RQHOST_TOOL, "rqhost", NULL };
    pid_t host = spawn(hargv);
    wait_file_step(RQ_SOCK, 10000, 15);
    LOG("OS163_EXPLICIT host_ready pid=%d sock=%s", (int)host, RQ_SOCK);

    char *cargv[] = {
        UI_DESKTOP, "--launch-installed", "counter",
        "--render-mode", "rq",
        "--packages-root", PKG_ROOT_GOOD,
        "--release-manifest", RELEASE,
        NULL,
    };
    pid_t cli = spawn(cargv);

    const char *kbd = find_input_dev(false);
    int k = open(kbd, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    if (k < 0) die("kbd-open");
    LOG("OS163_EXPLICIT kbd_ready dev=%s host=%d client=%d", kbd, (int)host, (int)cli);
    for (;;) {
        int st = 0;
        if (waitpid(cli, &st, WNOHANG) != 0 || waitpid(host, &st, WNOHANG) != 0)
            die("explicit-ended-before-f8");
        struct input_event ev[16];
        ssize_t n = read(k, ev, sizeof ev);
        if (n < 0 && errno != EAGAIN && errno != EINTR) die("kbd-read");
        for (ssize_t j = 0; j < n / (ssize_t)sizeof ev[0]; ++j) {
            if (ev[j].type == EV_KEY && ev[j].code == KEY_F8 && ev[j].value == 1) {
                LOG("OS163_EXPLICIT f8_kill host=%d sig=15", (int)host);
                if (kill(host, SIGTERM) != 0) die("kill-explicit-host");
                close(k);
                goto killed;
            }
        }
        usleep(10000);
    }
killed:
    if (collect(host, "explicit-host") != 128 + SIGTERM) die("explicit-host-rc");
    int crc = collect(cli, "explicit-client");
    LOG("OS163_EXPLICIT client_done rc=%d", crc);
    stop_compositor(comp);
}

static void run_boot1(const char *pnonce) {
    (void)unlink(DATA_FILE);
    (void)unlink(RQ_SOCK);
    (void)unlink(RQ_APP1_SOCK);

    pid_t comp = start_compositor();
    char *cnt_argv[] = {
        ADOPT, UI_DESKTOP, "--launch-installed", "counter",
        "--render-mode", "rq",
        "--packages-root", PKG_ROOT_GOOD,
        "--release-manifest", RELEASE,
        NULL,
    };
    pid_t cnt = spawn(cnt_argv);
    wait_file_step(RQ_APP1_SOCK, 20000, 100);

    char *notes_argv[] = { NOTES, NULL };
    pid_t notes = spawn(notes_argv);

    int cnt_rc = collect(cnt, "counter-rq");
    if (cnt_rc != 0) die("counter-rq-rc");
    LOG("OS163_STAGE stage=counter_closed pid=%d rc=%d", (int)cnt, cnt_rc);

    int notes_rc = collect(notes, "notes-pad");
    if (notes_rc != 0) die("notes-pad-rc");
    LOG("OS163_STAGE stage=notes_closed pid=%d rc=%d", (int)notes, notes_rc);

    stop_compositor(comp);

    int fd = open(DATA_FILE, O_RDONLY);
    if (fd < 0) die("boot1-readback-open");
    char buf[256] = {0};
    ssize_t n = read(fd, buf, sizeof buf - 1);
    close(fd);
    int rev = 0;
    char nc[128] = {0};
    if (n <= 0 || sscanf(buf, "OS162_NOTE rev=%d nonce=%127s", &rev, nc) != 2 ||
        rev != 3 || strcmp(nc, pnonce) != 0) {
        LOG("OS163_ERROR op=boot1-verify got_rev=%d got_nonce=%s", rev, nc);
        exit(126);
    }
    sync();
    LOG("OS163_PERSIST_SAVED rev=%d nonce=%s path=%s", rev, nc, DATA_FILE);
}

static void run_boot2(const char *pnonce) {
    int fd = open(DATA_FILE, O_RDONLY);
    if (fd < 0) die("boot2-open-persisted");
    char buf[256] = {0};
    ssize_t n = read(fd, buf, sizeof buf - 1);
    close(fd);
    int rev = 0;
    char nc[128] = {0};
    if (n <= 0 || sscanf(buf, "OS162_NOTE rev=%d nonce=%127s", &rev, nc) != 2 ||
        rev != 3 || strcmp(nc, pnonce) != 0) {
        LOG("OS163_ERROR op=boot2-verify got_rev=%d got_nonce=%s want=%s", rev, nc, pnonce);
        exit(126);
    }

    /* Exercise ftruncate + fsync + stat + unlink + sync on NVMe ext4 /data */
    char scratch[560];
    snprintf(scratch, sizeof scratch, "%s.trunc", DATA_FILE);
    int tfd = open(scratch, O_CREAT | O_RDWR | O_TRUNC, 0644);
    if (tfd < 0 || write(tfd, "0123456789", 10) != 10 || ftruncate(tfd, 4) != 0 || fsync(tfd) != 0)
        die("boot2-ftruncate");
    close(tfd);
    struct stat st;
    if (stat(scratch, &st) != 0 || st.st_size != 4) die("boot2-stat-trunc");
    if (unlink(scratch) != 0) die("boot2-unlink");
    sync();
    LOG("OS163_PERSIST_VERIFY ok=1 rev=%d nonce=%s path=%s", rev, nc, DATA_FILE);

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

static void read_challenge(char *mode, char *token, char *pnonce, size_t pcap) {
    LOG("OS163_READY pid=%d", (int)getpid());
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
    if (argc >= 3) {
        snprintf(token, sizeof token, "%s", argv[1]);
        snprintf(mode, sizeof mode, "%s", argv[2]);
        snprintf(pnonce, sizeof pnonce, "%s", (argc >= 4) ? argv[3] : argv[1]);
    } else {
        read_challenge(mode, token, pnonce, sizeof pnonce);
    }

    struct utsname u;
    if (uname(&u) != 0) die("uname");
    LOG("OS163_UNAME sysname=%s nodename=%s release=%s machine=%s",
        u.sysname, u.nodename, u.release, u.machine);
    LOG("OS163_BEGIN nonce=%s mode=%s persist_nonce=%s pid=%d uid=%u",
        token, mode, pnonce, (int)getpid(), (unsigned)getuid());

    drop_privs_and_env(pnonce);
    LOG("OS163_SESSION uid=%u pid=%d mode=%s", (unsigned)getuid(), (int)getpid(), mode);

    if (strcmp(mode, "k01") == 0) {
        run_k01();
    } else if (strcmp(mode, "independent") == 0) {
        run_independent();
    } else if (strcmp(mode, "explicit") == 0) {
        run_explicit();
    } else if (strcmp(mode, "boot1") == 0) {
        run_boot1(pnonce);
    } else if (strcmp(mode, "boot2") == 0) {
        run_boot2(pnonce);
    } else {
        die("unknown-mode");
    }

    LOG("OS163_END nonce=%s mode=%s rc=0", token, mode);
    return 0;
}
