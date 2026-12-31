#define _GNU_SOURCE
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

static uint64_t now_ns(void) {
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0) {
        perror("clock_gettime");
        exit(2);
    }
    return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
}

int main(void) {
    const int rounds = 20;
    const long step_ms = 50;
    setvbuf(stdout, NULL, _IONBF, 0);

    printf("OS161_WFI_BEGIN rounds=%d step_ms=%ld\n", rounds, step_ms);
    uint64_t t_start = now_ns();
    uint64_t min_ns = UINT64_MAX;
    uint64_t max_ns = 0;

    for (int i = 1; i <= rounds; i++) {
        struct timespec req;
        req.tv_sec = step_ms / 1000;
        req.tv_nsec = (step_ms % 1000) * 1000000L;
        struct timespec rem;
        uint64_t t0 = now_ns();
        int rc;
        while ((rc = clock_nanosleep(CLOCK_MONOTONIC, 0, &req, &rem)) == EINTR) {
            req = rem;
        }
        if (rc != 0) {
            fprintf(stderr, "clock_nanosleep failed: rc=%d\n", rc);
            return 3;
        }
        uint64_t t1 = now_ns();
        uint64_t dt = t1 - t0;
        if (dt < min_ns) min_ns = dt;
        if (dt > max_ns) max_ns = dt;
        printf("OS161_WFI_TICK round=%d dt_ms=%.3f total_ms=%.3f\n",
               i, (double)dt / 1e6, (double)(t1 - t_start) / 1e6);
    }

    uint64_t total_ns = now_ns() - t_start;
    int ok = (total_ns >= 950000000ULL && min_ns >= 35000000ULL) ? 1 : 0;
    printf("OS161_WFI_DONE rounds=%d elapsed_ms=%.3f min_ms=%.3f max_ms=%.3f ok=%d\n",
           rounds,
           (double)total_ns / 1e6,
           (double)min_ns / 1e6,
           (double)max_ns / 1e6,
           ok);
    return ok ? 0 : 1;
}
