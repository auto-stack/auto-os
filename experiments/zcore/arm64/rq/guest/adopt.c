/* PLAN-160 (K-05 E). Minimal PR_SET_CHILD_SUBREAPER wrapper.
 * Runs argv[1..] as a direct child and reaps BOTH the direct child and any
 * orphaned descendants (such as auto-spawned `auto-ui-tool rqhost`), printing
 * deterministic waitpid status records before exiting. */
#define _GNU_SOURCE
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/prctl.h>
#include <sys/wait.h>
#include <unistd.h>

#define LOG(fmt, ...) do { \
    char _b[512]; \
    int _n = snprintf(_b, sizeof _b, fmt "\n", __VA_ARGS__); \
    if (_n > 0) (void)write(1, _b, (size_t)(_n < (int)sizeof _b ? _n : (int)sizeof _b - 1)); \
} while (0)

int main(int argc, char **argv) {
    if (argc < 2) return 64;
    if (prctl(PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0) != 0) {
        LOG("OS160_ADOPT error=subreaper errno=%d", errno);
        return 125;
    }
    pid_t direct = fork();
    if (direct < 0) {
        LOG("OS160_ADOPT error=fork errno=%d", errno);
        return 125;
    }
    if (direct == 0) {
        execv(argv[1], argv + 1);
        _exit(127);
    }
    LOG("OS160_ADOPT spawn pid=%d path=%s", (int)direct, argv[1]);
    int direct_rc = -1;
    int any_desc_bad = 0;
    int desc_count = 0;
    for (;;) {
        int st = 0;
        pid_t p = waitpid(-1, &st, 0);
        if (p < 0) {
            if (errno == EINTR) continue;
            if (errno == ECHILD) break;
            LOG("OS160_ADOPT error=waitpid errno=%d", errno);
            return 125;
        }
        int rc = WIFEXITED(st) ? WEXITSTATUS(st) : 128 + WTERMSIG(st);
        const char *role = (p == direct) ? "child" : "descendant";
        LOG("OS160_ADOPT reap pid=%d status=%d rc=%d role=%s", (int)p, st, rc, role);
        if (p == direct) {
            direct_rc = rc;
        } else {
            desc_count++;
            if (rc != 0) any_desc_bad = rc;
        }
    }
    LOG("OS160_ADOPT done direct_rc=%d descendants=%d bad_desc=%d", direct_rc, desc_count, any_desc_bad);
    if (direct_rc != 0) return direct_rc;
    return any_desc_bad;
}
