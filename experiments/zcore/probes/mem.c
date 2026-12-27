/* PLAN-127. Linux x86-64, glibc 2.35 headers, gcc -std=c11 -Wall -Wextra
 * -Werror -static -g mem.c -o mem. No host display or shared host paths. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>

enum { PAGE = 4096 };
static void check(int ok, const char *test) {
    if (ok) return;
    int err = errno;
    char msg[160];
    int n = snprintf(msg, sizeof(msg), "OS127_MEM FAIL step=%s errno=%d\n", test, err);
    if (n > 0 && n < (int)sizeof(msg)) (void)write(STDERR_FILENO, msg, (size_t)n);
    _exit(1);
}

static volatile uint32_t *map(int fd, off_t offset, int flags) {
    void *p = mmap(NULL, PAGE, PROT_READ | PROT_WRITE, flags, fd, offset);
    check(p != MAP_FAILED, "mmap");
    return p;
}

static void named(void) {
    char name[80];
    snprintf(name, sizeof(name), "/dev/shm/os127-mem-%ld", (long)getpid());
    int a = open(name, O_RDWR | O_CREAT | O_EXCL, 0600);
    check(a >= 0 && ftruncate(a, PAGE) == 0, "shm-create");
    int b = open(name, O_RDWR);
    check(b >= 0 && unlink(name) == 0, "shm-unlink");
    volatile uint32_t *first = map(a, 0, MAP_SHARED);
    check(close(a) == 0, "close-first");
    *first = 1271;
    volatile uint32_t *second = map(b, 0, MAP_SHARED);
    check(first != second && *second == 1271, "independent-open");
    *second = 1272;
    check(*first == 1272, "reverse-update");
    check(munmap((void *)first, PAGE) == 0 && munmap((void *)second, PAGE) == 0, "unmap");
    uint32_t x = 0;
    check(pread(b, &x, sizeof x, 0) == sizeof x && x == 1272, "writeback");
    check(close(b) == 0, "close-second");
}

static void shared(void) {
    int fd = memfd_create("os127", MFD_CLOEXEC | MFD_ALLOW_SEALING);
    check(fd >= 0 && fcntl(fd, F_GETFD) == FD_CLOEXEC, "memfd-cloexec");
    check(fcntl(fd, F_GET_SEALS) == 0 && ftruncate(fd, 2 * PAGE) == 0, "memfd-size");
    volatile uint32_t *base = map(fd, 0, MAP_SHARED);
    volatile uint32_t *part = map(fd, PAGE, MAP_SHARED);
    volatile uint32_t *anon = map(-1, 0, MAP_SHARED | MAP_ANONYMOUS);
    volatile uint32_t *priv = map(fd, PAGE, MAP_PRIVATE);
    *base = 100;
    *part = 1271;
    *anon = 3;
    *priv = 101;
    check(fcntl(fd, F_ADD_SEALS, F_SEAL_WRITE) == -1 && errno == EBUSY, "seal-active-map");
    check(close(fd) == 0, "close-before-fork");

    /* Isolate the x86-64 fork syscall from libc's clone wrapper. */
    pid_t child = (pid_t)syscall(SYS_fork);
    check(child >= 0, "fork");
    if (child == 0) {
        check(*base == 100 && *part == 1271 && *anon == 3 && *priv == 101, "child-read");
        *part = 1272;
        *anon = 4;
        *priv = 102;
        _exit(0);
    }
    int status = -1;
    check(waitpid(child, &status, 0) == child && status == 0, "wait-child");
    check(*base == 100 && *part == 1272 && *anon == 4, "fork-shared");
    check(*priv == 101, "fork-private");
    check(munmap((void *)base, PAGE) == 0 && munmap((void *)part, PAGE) == 0 &&
          munmap((void *)anon, PAGE) == 0 && munmap((void *)priv, PAGE) == 0, "fork-unmap");
}

static void seals(void) {
    int fd = memfd_create("os127-seals", MFD_ALLOW_SEALING);
    check(fd >= 0 && ftruncate(fd, PAGE) == 0, "seals-size");
    int other = dup(fd);
    check(other >= 0, "dup");
    int mask = F_SEAL_SHRINK | F_SEAL_GROW | F_SEAL_WRITE | F_SEAL_SEAL;
    check(fcntl(other, F_ADD_SEALS, mask) == 0 && fcntl(fd, F_GET_SEALS) == mask, "seal-shared");
    check(ftruncate(fd, 2 * PAGE) == -1 && errno == EPERM, "deny-grow");
    check(ftruncate(fd, 0) == -1 && errno == EPERM, "deny-shrink");
    check(write(fd, "A", 1) == -1 && errno == EPERM, "deny-write");
    check(mmap(NULL, PAGE, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0) == MAP_FAILED &&
          errno == EPERM, "deny-shared-map");
    check(fcntl(fd, F_ADD_SEALS, F_SEAL_SEAL) == -1 && errno == EPERM, "deny-reseal");
    check(close(fd) == 0 && close(other) == 0, "seals-close");
}

int main(void) {
    named();
    shared();
    seals();
    static const char msg[] = "OS127_MEM PASS named=1 writeback=1 offset=1 fork=1 private=1 seals=1\n";
    check(write(STDOUT_FILENO, msg, sizeof(msg) - 1) == sizeof(msg) - 1, "report");
    return 0;
}
