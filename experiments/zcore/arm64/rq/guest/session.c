/* PLAN-160 (K-05 E). Unified ARM64 guest supervisor for zCore & Aunix KVM.
 * Supports K-02 parity cases:
 *   native, ipc, rights, verify-independent, verify-rq, bad-independent,
 *   bad-rq, independent, rq (auto-RQHost + adopt subreaper), explicit (F8 -> SIGTERM -> HostLost),
 *   and `linux` (runs all cases in one Aunix KVM boot).
 */
#define _GNU_SOURCE
#include <ctype.h>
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
#define RT   "/tmp/os160-runtime"
#define HOME_DIR "/tmp/os160-home"
#define COMP ROOT "/bin/compositor"
#define ADOPT ROOT "/bin/adopt"
#define IPC_PROBE ROOT "/bin/ipc_probe"
#define HELLO ROOT "/bin/hello-ac.elf"
#define UI_DESKTOP ROOT "/bin/ui-desktop"
#define RQHOST_TOOL ROOT "/bin/auto-ui-tool"
#define PKG_ROOT_GOOD ROOT "/packages"
#define PKG_ROOT_BAD  ROOT "/packages-bad"
#define RELEASE  ROOT "/releases/counter.release.json"
#define FONTS_CONF ROOT "/etc/fonts.conf"
#define XKB_ROOT "/nix/store/77rf5xg2szjglbp9faj7pw32q2ayyfip-xkeyboard-config-2.47/share/X11/xkb"
#define RQ_SOCK RT "/autoos-rq/autodesk-rqhost.sock"

#define LOG(fmt, ...) do { \
    char _b[1024]; \
    int _n = snprintf(_b, sizeof _b, fmt "\n", __VA_ARGS__); \
    if (_n > 0) (void)write(1, _b, (size_t)(_n < (int)sizeof _b ? _n : (int)sizeof _b - 1)); \
} while (0)

static void die(const char *what) {
    LOG("OS160_ERROR op=%s errno=%d", what, errno);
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
    LOG("OS160_SESSION spawn pid=%d path=%s", (int)pid, argv[0]);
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
    LOG("OS160_SESSION wait role=%s pid=%d status=%d rc=%d", role, (int)pid, st, rc);
    return rc;
}

static int run_captured(char *const argv[], char *out_buf, size_t out_cap, size_t *out_len,
                        char *err_buf, size_t err_cap, size_t *err_len) {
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
    close(op[1]); close(ep[1]);
    size_t ol = 0, el = 0;
    for (;;) {
        char tmp[512];
        ssize_t n = read(op[0], tmp, sizeof tmp);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) break;
        if (out_buf && ol < out_cap) {
            size_t take = (size_t)n;
            if (ol + take > out_cap) take = out_cap - ol;
            memcpy(out_buf + ol, tmp, take);
            ol += take;
        }
    }
    for (;;) {
        char tmp[512];
        ssize_t n = read(ep[0], tmp, sizeof tmp);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) break;
        if (err_buf && el < err_cap) {
            size_t take = (size_t)n;
            if (el + take > err_cap) take = err_cap - el;
            memcpy(err_buf + el, tmp, take);
            el += take;
        }
    }
    close(op[0]); close(ep[0]);
    if (out_len) *out_len = ol;
    if (err_len) *err_len = el;
    int st = 0;
    if (waitpid(pid, &st, 0) != pid) die("waitpid-cap");
    return WIFEXITED(st) ? WEXITSTATUS(st) : 128 + WTERMSIG(st);
}

static void hex_encode(const unsigned char *src, size_t n, char *dst) {
    static const char hx[] = "0123456789abcdef";
    for (size_t i = 0; i < n; ++i) {
        dst[i * 2] = hx[src[i] >> 4];
        dst[i * 2 + 1] = hx[src[i] & 0xf];
    }
    dst[n * 2] = '\0';
}

static void case_native(void) {
    unsigned char out[64], err[64];
    size_t ol = 0, el = 0;
    char *argv[] = { HELLO, NULL };
    int rc = run_captured(argv, (char *)out, sizeof out, &ol, (char *)err, sizeof err, &el);
    char oh[129], eh[129];
    hex_encode(out, ol, oh);
    hex_encode(err, el, eh);
    LOG("OS160_HELLO rc=%d stdout_len=%zu stdout_hex=%s stderr_len=%zu stderr_hex=%s",
        rc, ol, oh, el, eh);
    if (rc != 0 || ol != 14 || el != 0 ||
        strcmp(oh, "48656c6c6f2c20776f726c64210a") != 0) {
        die("hello-regression");
    }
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
        "--verify-only", NULL
    };
    int rc = run_captured(argv, out, sizeof out - 1, &ol, err, sizeof err - 1, &el);
    out[ol] = '\0';
    err[el] = '\0';
    for (size_t i = 0; i < el; ++i)
        if (err[i] == '\n' || err[i] == '\r') err[i] = ' ';
    if (!bad) {
        LOG("OS160_VERIFY kind=good mode=%s rc=%d spawns=0 detail=%.200s", render_mode, rc, err);
        if (rc != 0) die("verify-good");
    } else {
        bool has_child = strstr(out, "[render]") != NULL || strstr(err, "[render]") != NULL ||
                         strstr(out, "[rqhost]") != NULL || strstr(err, "[rqhost]") != NULL;
        LOG("OS160_VERIFY kind=bad mode=%s rc=%d spawns=%d detail=%.200s",
            render_mode, rc, has_child ? 1 : 0, err);
        if (rc == 0 || has_child) die("verify-bad");
    }
}

static const char *find_tablet_dev(bool is_linux) {
    if (!is_linux) return "/dev/input/event0";
    static char path[64];
    for (int i = 0; i < 16; ++i) {
        snprintf(path, sizeof path, "/dev/input/event%d", i);
        int fd = open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
        if (fd < 0) continue;
        unsigned char evbits[(EV_MAX + 7) / 8];
        memset(evbits, 0, sizeof evbits);
        if (ioctl(fd, EVIOCGBIT(0, sizeof evbits), evbits) >= 0) {
            if (evbits[EV_ABS / 8] & (1u << (EV_ABS % 8))) {
                close(fd);
                return path;
            }
        }
        close(fd);
    }
    return "/dev/input/event0";
}

static const char *find_keyboard_dev(bool is_linux) {
    if (!is_linux) return "/dev/input/event1";
    static char path[64];
    for (int i = 0; i < 16; ++i) {
        snprintf(path, sizeof path, "/dev/input/event%d", i);
        int fd = open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
        if (fd < 0) continue;
        unsigned char keybits[(KEY_MAX + 7) / 8];
        memset(keybits, 0, sizeof keybits);
        if (ioctl(fd, EVIOCGBIT(EV_KEY, sizeof keybits), keybits) >= 0) {
            if (keybits[KEY_F8 / 8] & (1u << (KEY_F8 % 8))) {
                close(fd);
                return path;
            }
        }
        close(fd);
    }
    return "/dev/input/event0";
}

static void explicit_wait_f8(const char *kbd_path, pid_t host, pid_t client) {
    int k = open(kbd_path, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (k < 0) die("kbd-open");
    LOG("OS160_EXPLICIT kbd_ready dev=%s host=%d client=%d", kbd_path, (int)host, (int)client);
    for (;;) {
        int st = 0;
        if (waitpid(client, &st, WNOHANG) != 0 || waitpid(host, &st, WNOHANG) != 0)
            die("explicit-ended-before-f8");
        struct input_event ev[16];
        ssize_t n = read(k, ev, sizeof ev);
        if (n < 0 && errno != EAGAIN && errno != EINTR) die("kbd-read");
        for (ssize_t j = 0; j < n / (ssize_t)sizeof ev[0]; ++j) {
            if (ev[j].type == EV_KEY && ev[j].code == KEY_F8 && ev[j].value == 1) {
                LOG("OS160_EXPLICIT f8_kill host=%d sig=15", (int)host);
                if (kill(host, SIGTERM) != 0) die("kill-explicit-host");
                close(k);
                return;
            }
        }
        usleep(10000);
    }
}

static pid_t start_compositor(void) {
    char *argv[] = { COMP, NULL };
    pid_t display = spawn(argv);
    for (int i = 0; access(RT "/wayland-0", F_OK) != 0; ++i) {
        int st = 0;
        if (waitpid(display, &st, WNOHANG) != 0 || i >= 400) die("compositor-ready");
        usleep(15000);
    }
    return display;
}

static void stop_compositor(pid_t display) {
    if (kill(display, SIGTERM) != 0) die("kill-compositor");
    int rc = collect(display, "compositor");
    if (rc != 128 + SIGTERM) die("compositor-wait");
}

static void run_graphic_mode(const char *mode, bool is_linux, pid_t display) {
    bool is_explicit = strcmp(mode, "explicit") == 0;
    bool is_rq = is_explicit || strcmp(mode, "rq") == 0;
    bool auto_rq = is_rq && !is_explicit;

    pid_t host = -1;
    if (is_explicit) {
        char *hargv[] = { RQHOST_TOOL, "rqhost", NULL };
        host = spawn(hargv);
        for (int i = 0; access(RQ_SOCK, F_OK) != 0; ++i) {
            int st = 0;
            if (waitpid(host, &st, WNOHANG) != 0 || i >= 400) die("explicit-host-ready");
            usleep(15000);
        }
        LOG("OS160_EXPLICIT host_ready pid=%d sock=%s", (int)host, RQ_SOCK);
    }

    int rounds = is_explicit ? 1 : 2;
    for (int round = 1; round <= rounds; ++round) {
        if (auto_rq) {
            /* Ensure previous auto-spawned rqhost socket is gone so each round proves fresh auto-spawn. */
            (void)unlink(RQ_SOCK);
        }
        LOG("OS160_SESSION round=%d mode=%s", round, mode);
        char *argv_adopt[] = {
            ADOPT, UI_DESKTOP, "--launch-installed", "counter",
            "--render-mode", (char *)(is_rq ? "rq" : "independent"),
            "--packages-root", PKG_ROOT_GOOD,
            "--release-manifest", RELEASE, NULL
        };
        char **argv = auto_rq ? argv_adopt : (argv_adopt + 1);
        pid_t child = spawn(argv);
        if (is_explicit) {
            const char *kbd = find_keyboard_dev(is_linux);
            explicit_wait_f8(kbd, host, child);
            int hrc = collect(host, "explicit-host");
            if (hrc != 128 + SIGTERM) die("explicit-host-rc");
        }
        int rc = collect(child, auto_rq ? "adopt" : "launcher");
        if (!is_explicit && rc != 0) die("launcher-rc");
        /* In explicit mode, client exits after HostLost (rc may be 0 or non-zero); log & continue. */
        if (is_explicit) {
            LOG("OS160_EXPLICIT client_done rc=%d", rc);
        }
        /* Confirm compositor still alive after round. */
        int cst = 0;
        if (waitpid(display, &cst, WNOHANG) != 0) die("compositor-died");
    }
    LOG("OS160_SESSION mode_done=%s", mode);
}

static void drop_privs_and_env(bool is_linux) {
    if (is_linux) {
        (void)chmod("/dev/fb0", 0666);
        for (int i = 0; i < 16; ++i) {
            char p[64];
            snprintf(p, sizeof p, "/dev/input/event%d", i);
            (void)chmod(p, 0666);
        }
    }
    if (setgid(1000) != 0 || setuid(1000) != 0 || getuid() != 1000 || geteuid() != 1000)
        die("drop-privs");
    if (setuid(0) != -1 || errno != EPERM) die("priv-regained");

    (void)mkdir(RT, 0700);
    (void)mkdir(HOME_DIR, 0700);
    must_env("XDG_RUNTIME_DIR", RT);
    must_env("WAYLAND_DISPLAY", "wayland-0");
    must_env("OS159_INPUT_DEV", find_tablet_dev(is_linux));
    must_env("HOME", HOME_DIR);
    must_env("FONTCONFIG_FILE", FONTS_CONF);
    must_env("XKB_CONFIG_ROOT", XKB_ROOT);
    must_env("XDG_DATA_DIRS", ROOT "/share:/usr/share");
    must_env("LANG", "C.UTF-8");
    must_env("ICED_BACKEND", "tiny-skia");
    must_env("MALLOC_ARENA_MAX", "1");
    must_env("AUTO_OS_RQHOST_LAUNCHER", RQHOST_TOOL);
    unsetenv("DISPLAY");
    unsetenv("WAYLAND_SOCKET");
}

static void read_challenge(char *nonce, size_t ncap, char *mode, size_t mcap) {
    LOG("OS160_READY pid=%d", (int)getpid());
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
    char *sp = strchr(line, ' ');
    if (!sp) die("challenge-format");
    *sp = '\0';
    snprintf(nonce, ncap, "%.*s", (int)(ncap - 1), line);
    snprintf(mode, mcap, "%.*s", (int)(mcap - 1), sp + 1);
}

int main(int argc, char **argv) {
    setvbuf(stdout, NULL, _IONBF, 0);
    setvbuf(stderr, NULL, _IONBF, 0);
    signal(SIGHUP, SIG_IGN);

    char nonce[96] = "none";
    char mode[64] = "";
    bool is_linux = false;

    if (argc >= 3) {
        snprintf(nonce, sizeof nonce, "%s", argv[1]);
        snprintf(mode, sizeof mode, "%s", argv[2]);
        is_linux = (strcmp(mode, "linux") == 0);
    } else {
        read_challenge(nonce, sizeof nonce, mode, sizeof mode);
    }

    LOG("OS160_BEGIN nonce=%s mode=%s pid=%d uid=%u", nonce, mode, (int)getpid(), (unsigned)getuid());

    drop_privs_and_env(is_linux);
    LOG("OS160_SESSION uid=%u pid=%d mode=%s", (unsigned)getuid(), (int)getpid(), mode);

    if (strcmp(mode, "native") == 0) {
        case_native();
    } else if (strcmp(mode, "ipc") == 0) {
        case_ipc("ipc");
    } else if (strcmp(mode, "rights") == 0) {
        case_ipc("rights");
    } else if (strcmp(mode, "verify-independent") == 0) {
        case_verify("independent", false);
    } else if (strcmp(mode, "verify-rq") == 0) {
        case_verify("rq", false);
    } else if (strcmp(mode, "bad-independent") == 0) {
        case_verify("independent", true);
    } else if (strcmp(mode, "bad-rq") == 0) {
        case_verify("rq", true);
    } else if (strcmp(mode, "independent") == 0 || strcmp(mode, "rq") == 0 || strcmp(mode, "explicit") == 0) {
        pid_t display = start_compositor();
        run_graphic_mode(mode, is_linux, display);
        stop_compositor(display);
    } else if (is_linux) {
        case_native();
        case_ipc("ipc");
        case_ipc("rights");
        case_verify("independent", false);
        case_verify("rq", false);
        case_verify("independent", true);
        case_verify("rq", true);
        pid_t display = start_compositor();
        run_graphic_mode("independent", true, display);
        run_graphic_mode("rq", true, display);
        run_graphic_mode("explicit", true, display);
        stop_compositor(display);
    } else {
        die("unknown-mode");
    }

    LOG("OS160_END nonce=%s mode=%s rc=0", nonce, mode);
    return 0;
}
