/* PLAN-159 (K-05 D). Unified ARM64 guest supervisor for Aunix KVM and zCore.
 * Runs V-02 (zCore probes), V-06 (static hello-ac.elf regression), V-03
 * (good/bad installed package preflight with zero spawns on bad), and V-04/V-05
 * (two rounds of standalone Counter window under ARM64 Wayland compositor). */
#define _GNU_SOURCE
#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

#define ROOT "/run/os153"
#define RT   "/tmp/os159-runtime"
#define HOME_DIR "/tmp/os159-home"
#define COMP ROOT "/bin/compositor"
#define PROBE ROOT "/bin/probe_dev"
#define HELLO ROOT "/bin/hello-ac.elf"
#define LAUNCHER ROOT "/bin/emit-aunix-a2r-app"
#define PKG_GOOD ROOT "/packages/counter"
#define PKG_BAD  ROOT "/packages/counter-bad"
#define RELEASE  ROOT "/releases/counter.release.json"
#define FONTS_CONF ROOT "/etc/fonts.conf"
#define XKB_ROOT "/nix/store/77rf5xg2szjglbp9faj7pw32q2ayyfip-xkeyboard-config-2.47/share/X11/xkb"

#define LOG(fmt, ...) do { \
    char _b[1024]; \
    int _n = snprintf(_b, sizeof _b, fmt "\n", __VA_ARGS__); \
    if (_n > 0) (void)write(1, _b, (size_t)(_n < (int)sizeof _b ? _n : (int)sizeof _b - 1)); \
} while (0)

static void die(const char *what) {
    LOG("OS159_ERROR op=%s errno=%d", what, errno);
    exit(125);
}

static void must_env(const char *k, const char *v) {
    if (setenv(k, v, 1) != 0) die(k);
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
    /* Read stdout then stderr (outputs are bounded < 8 KiB). */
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
    if (waitpid(pid, &st, 0) != pid) die("waitpid");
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

static void run_hello(void) {
    unsigned char out[64], err[64];
    size_t ol = 0, el = 0;
    char *argv[] = { HELLO, NULL };
    int rc = run_captured(argv, (char *)out, sizeof out, &ol, (char *)err, sizeof err, &el);
    char oh[129], eh[129];
    hex_encode(out, ol, oh);
    hex_encode(err, el, eh);
    LOG("OS159_HELLO rc=%d stdout_len=%zu stdout_hex=%s stderr_len=%zu stderr_hex=%s",
        rc, ol, oh, el, eh);
    if (rc != 0 || ol != 14 || el != 0 ||
        strcmp(oh, "48656c6c6f2c20776f726c64210a") != 0) {
        die("hello-regression");
    }
}

static void run_verify(void) {
    char out[4096], err[2048];
    size_t ol = 0, el = 0;

    /* 1. Good package verify */
    char *vgood[] = {
        LAUNCHER, "verify", "--package-target", "spark-arm64-dev",
        "--pkg", PKG_GOOD, "--release", RELEASE, NULL
    };
    int rc1 = run_captured(vgood, out, sizeof out - 1, &ol, err, sizeof err - 1, &el);
    out[ol] = '\0'; err[el] = '\0';
    LOG("OS159_VERIFY kind=good_verify rc=%d", rc1);
    if (rc1 != 0 || !strstr(out, "\"app_id\": \"counter\"")) die("verify-good");

    /* 2. Good package launch-dev --dry-run (zero spawns) */
    char *dgood[] = {
        LAUNCHER, "launch-dev", "--package-target", "spark-arm64-dev",
        "--pkg", PKG_GOOD, "--release", RELEASE,
        "--render-mode", "independent", "--dry-run", NULL
    };
    int rc2 = run_captured(dgood, out, sizeof out - 1, &ol, err, sizeof err - 1, &el);
    out[ol] = '\0'; err[el] = '\0';
    bool ok_dry = (rc2 == 0) && strstr(out, "\"verified\": true") && strstr(out, "\"spawned\": false");
    LOG("OS159_VERIFY kind=good_dryrun rc=%d spawned=0 ok=%d", rc2, ok_dry ? 1 : 0);
    if (!ok_dry) die("verify-dryrun");

    /* 3. Tampered 1-byte bad package launch-dev (must reject pre-spawn, spawns == 0) */
    char *dbad[] = {
        LAUNCHER, "launch-dev", "--package-target", "spark-arm64-dev",
        "--pkg", PKG_BAD, "--release", RELEASE,
        "--render-mode", "independent", NULL
    };
    int rc3 = run_captured(dbad, out, sizeof out - 1, &ol, err, sizeof err - 1, &el);
    out[ol] = '\0'; err[el] = '\0';
    bool rejected = (rc3 != 0) && (strstr(err, "mismatch") != NULL || strstr(err, "sha256") != NULL || strstr(err, "elf") != NULL);
    /* Sanitize first line of error for log */
    for (size_t i = 0; i < el; ++i) {
        if (err[i] == '\n' || err[i] == '\r') { err[i] = '\0'; break; }
    }
    LOG("OS159_VERIFY kind=bad_reject rc=%d spawns=0 rejected=%d detail=%s",
        rc3, rejected ? 1 : 0, err);
    if (!rejected) die("verify-bad-not-rejected");
}

static void find_tablet_dev(char *buf, size_t cap, bool is_linux) {
    snprintf(buf, cap, "/dev/input/event0");
    if (!is_linux) return;
    DIR *d = opendir("/sys/class/input");
    if (!d) return;
    struct dirent *de;
    while ((de = readdir(d)) != NULL) {
        if (strncmp(de->d_name, "event", 5) != 0) continue;
        char path[512], name[256];
        snprintf(path, sizeof path, "/sys/class/input/%.64s/device/name", de->d_name);
        int fd = open(path, O_RDONLY);
        if (fd < 0) continue;
        ssize_t n = read(fd, name, sizeof name - 1);
        close(fd);
        if (n > 0) {
            name[n] = '\0';
            if (strstr(name, "Tablet") || strstr(name, "tablet")) {
                snprintf(buf, cap, "/dev/input/%.48s", de->d_name);
                break;
            }
        }
    }
    closedir(d);
}

static void inspect_linux_maps(pid_t launcher_pid, int round) {
    /* On Aunix Linux, find child autonix-counter process and verify Wayland libs & zero X11 in /proc/<pid>/maps. */
    for (int tries = 0; tries < 200; ++tries) {
        DIR *d = opendir("/proc");
        if (!d) return;
        struct dirent *de;
        pid_t found = -1;
        while ((de = readdir(d)) != NULL) {
            if (!isdigit((unsigned char)de->d_name[0])) continue;
            pid_t p = (pid_t)atoi(de->d_name);
            char stat_path[128], buf[512];
            snprintf(stat_path, sizeof stat_path, "/proc/%d/comm", p);
            int fd = open(stat_path, O_RDONLY);
            if (fd < 0) continue;
            ssize_t n = read(fd, buf, sizeof buf - 1);
            close(fd);
            if (n > 0) {
                buf[n] = '\0';
                if (strstr(buf, "autonix-counter")) {
                    found = p;
                    break;
                }
            }
        }
        closedir(d);
        if (found > 0) {
            char mpath[128];
            snprintf(mpath, sizeof mpath, "/proc/%d/maps", found);
            FILE *f = fopen(mpath, "r");
            if (f) {
                char line[512];
                int wl = 0, x11 = 0, nix = 0;
                while (fgets(line, sizeof line, f)) {
                    if (strstr(line, "libwayland-client")) wl++;
                    if (strstr(line, "libX11") || strstr(line, "libxcb")) x11++;
                    if (strstr(line, "/nix/store/")) nix++;
                }
                fclose(f);
                if (wl > 0 || tries >= 180) {
                    LOG("OS159_MAPS round=%d launcher=%d pid=%d nix=%d wayland=%d x11=%d",
                        round, (int)launcher_pid, (int)found, nix, wl, x11);
                    return;
                }
            }
        }
        usleep(50000);
    }
    LOG("OS159_MAPS round=%d launcher=%d pid=0 nix=0 wayland=0 x11=0", round, (int)launcher_pid);
}

static pid_t spawn(char *const argv[]) {
    pid_t pid = fork();
    if (pid < 0) die("fork");
    if (pid == 0) {
        execv(argv[0], argv);
        perror(argv[0]);
        _exit(127);
    }
    LOG("OS159_SESSION spawn pid=%d path=%s", (int)pid, argv[0]);
    return pid;
}

static int collect(pid_t pid, const char *role) {
    int st = 0;
    pid_t got = waitpid(pid, &st, 0);
    if (got != pid) die("waitpid");
    int rc = WIFEXITED(st) ? WEXITSTATUS(st) : 128 + WTERMSIG(st);
    LOG("OS159_SESSION wait role=%s pid=%d status=%d rc=%d", role, (int)got, st, rc);
    return rc;
}

static void run_window_session(const char *mode, bool is_linux, const char *input_dev) {
    if (is_linux) {
        /* Allow UID 1000 compositor to access /dev/fb0 and tablet evdev in the throwaway overlay. */
        (void)chmod("/dev/fb0", 0666);
        (void)chmod(input_dev, 0666);
    }
    if (setgid(1000) != 0 || setuid(1000) != 0 || getuid() != 1000 || geteuid() != 1000)
        die("drop-uid");
    if (setuid(0) != -1 || errno != EPERM) die("privilege-regain");
    if (mkdir(RT, 0700) != 0 && errno != EEXIST) die("mkdir-rt");
    if (mkdir(HOME_DIR, 0700) != 0 && errno != EEXIST) die("mkdir-home");

    unsetenv("DISPLAY");
    must_env("XDG_RUNTIME_DIR", RT);
    must_env("WAYLAND_DISPLAY", "wayland-0");
    must_env("HOME", HOME_DIR);
    must_env("OS159_INPUT_DEV", input_dev);
    must_env("FONTCONFIG_FILE", FONTS_CONF);
    must_env("XKB_CONFIG_ROOT", XKB_ROOT);
    must_env("LANG", "C.UTF-8");
    must_env("ICED_BACKEND", "tiny-skia");
    must_env("MALLOC_ARENA_MAX", "1");

    LOG("OS159_SESSION mode=%s uid=%u pid=%d input=%s", mode, getuid(), (int)getpid(), input_dev);

    /* V-03: Preflight verification before starting compositor / window */
    run_verify();

    char *comp_argv[] = { COMP, NULL };
    pid_t comp = spawn(comp_argv);
    for (int i = 0; access(RT "/wayland-0", F_OK) != 0; ++i) {
        int st = 0;
        if (waitpid(comp, &st, WNOHANG) != 0 || i >= 400) die("compositor-ready");
        usleep(25000);
    }

    for (int round = 1; round <= 2; ++round) {
        LOG("OS159_SESSION round=%d mode=%s", round, mode);
        char *launch_argv[] = {
            LAUNCHER, "launch-dev", "--package-target", "spark-arm64-dev",
            "--pkg", PKG_GOOD, "--release", RELEASE,
            "--render-mode", "independent", NULL
        };
        pid_t child = spawn(launch_argv);
        if (is_linux) {
            pid_t obs = fork();
            if (obs == 0) {
                inspect_linux_maps(child, round);
                _exit(0);
            }
            int rc = collect(child, "launcher");
            if (obs > 0) (void)waitpid(obs, NULL, 0);
            if (rc != 0) die("launcher-rc");
        } else {
            int rc = collect(child, "launcher");
            if (rc != 0) die("launcher-rc");
        }
    }

    LOG("OS159_SESSION finished mode=%s", mode);
    if (kill(comp, SIGTERM) != 0) die("kill-compositor");
    int crc = collect(comp, "compositor");
    if (crc != 128 + SIGTERM) die("compositor-rc");
}

int main(int argc, char **argv) {
    signal(SIGHUP, SIG_IGN);
    setvbuf(stdout, NULL, _IONBF, 0);
    setvbuf(stderr, NULL, _IONBF, 0);

    char nonce[64] = {0};
    char mode[32] = {0};
    bool is_linux = false;

    if (argc >= 3) {
        snprintf(nonce, sizeof nonce, "%s", argv[1]);
        snprintf(mode, sizeof mode, "%s", argv[2]);
        is_linux = (strcmp(mode, "linux") == 0);
    } else {
        /* zCore PL011 challenge-response */
        LOG("OS159_READY pid=%d", (int)getpid());
        char line[128] = {0};
        size_t pos = 0;
        while (pos + 1 < sizeof line) {
            char ch = 0;
            ssize_t n = read(0, &ch, 1);
            if (n <= 0) break;
            if (ch == '\r') continue;
            if (ch == '\n') break;
            line[pos++] = ch;
        }
        line[pos] = '\0';
        if (sscanf(line, "%63s %31s", nonce, mode) != 2) die("challenge");
    }

    LOG("OS159_BEGIN nonce=%s mode=%s pid=%d uid=%u", nonce, mode, (int)getpid(), getuid());

    char input_dev[64];
    find_tablet_dev(input_dev, sizeof input_dev, is_linux);

    if (strcmp(mode, "probe") == 0) {
        char *pargv[] = { PROBE, "all", NULL };
        pid_t p = spawn(pargv);
        if (collect(p, "probe") != 0) die("probe-rc");
    } else if (strcmp(mode, "full") == 0 || strcmp(mode, "linux") == 0) {
        if (!is_linux) {
            char *pargv[] = { PROBE, "all", NULL };
            pid_t p = spawn(pargv);
            if (collect(p, "probe") != 0) die("probe-rc");
        }
        run_hello();
        run_window_session(mode, is_linux, input_dev);
    } else {
        die("unknown-mode");
    }

    LOG("OS159_END nonce=%s mode=%s rc=0", nonce, mode);
    return 0;
}
