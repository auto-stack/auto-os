/* Own the auto-spawned session host when ui-desktop exits before it.
 * This observer never signals a child or changes the launch/transport contract. */
#define _GNU_SOURCE
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/prctl.h>
#include <sys/wait.h>
#include <unistd.h>

int main(int argc, char **argv) {
    if (argc < 2) return 2;
    if (prctl(PR_SET_CHILD_SUBREAPER, 1L, 0L, 0L, 0L)) {
        perror("PR_SET_CHILD_SUBREAPER");
        return 1;
    }
    pid_t launcher = fork();
    if (launcher == -1) {
        perror("fork");
        return 1;
    }
    if (launcher == 0) {
        execv(argv[1], argv + 1);
        perror("execv");
        _exit(127);
    }

    int children = 0, failed = 0;
    while (1) {
        int status;
        pid_t pid = waitpid(-1, &status, 0);
        if (pid < 0) {
            if (errno == EINTR) continue;
            if (errno == ECHILD) break;
            perror("waitpid");
            return 1;
        }
        int rc = WIFEXITED(status) ? WEXITSTATUS(status) : 128 + WTERMSIG(status);
        fprintf(stderr, "OS125_WAIT role=%s pid=%d rc=%d\n",
                pid == launcher ? "launcher" : "adopted", (int)pid, rc);
        if (rc) failed = 1;
        children++;
    }
    /* Only the automatic RQ path uses this wrapper. Both must be accounted for. */
    return failed || children != 2;
}
