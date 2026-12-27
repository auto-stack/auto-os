/* PLAN-127. x86_64 Linux timerfd: use raw syscalls so no loader is required.
 * gcc -std=c11 -Wall -Wextra -Werror -Os -ffreestanding -fno-stack-protector \
 *     -nostdlib -fPIE -static-pie -Wl,--build-id=none timer.c -o timer
 */
#define _GNU_SOURCE
#include <asm/unistd.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdint.h>
#include <sys/epoll.h>
#include <sys/timerfd.h>
#include <time.h>

__asm__(".text\n.global _start\n_start:\nand $-16,%rsp\ncall run\nud2\n");

static long raw(long n, long a, long b, long c, long d) {
    register long r10 __asm__("r10") = d;
    __asm__ volatile("syscall" : "+a"(n)
                     : "D"(a), "S"(b), "d"(c), "r"(r10)
                     : "rcx", "r11", "memory", "cc");
    return n;
}

#define SYS(n,a,b,c,d) raw(__NR_##n,(long)(a),(long)(b),(long)(c),(long)(d))
#define MSG(s) SYS(write,1,s,sizeof(s)-1,0)
#define CHECK(ok,name) do { if (!(ok)) { \
    MSG("OS127_TIMER FAIL step=" name "\n"); stop(1); \
} } while (0)

static _Noreturn void stop(int code) {
    SYS(exit_group, code, 0, 0, 0);
    __builtin_trap();
}

static long now(void) {
    struct timespec ts;
    CHECK(SYS(clock_gettime,CLOCK_MONOTONIC,&ts,0,0) == 0, "clock");
    return ts.tv_sec * 1000000000L + ts.tv_nsec;
}

void run(void) {
    CHECK(SYS(timerfd_create,CLOCK_MONOTONIC,1,0,0) == -EINVAL, "bad-flags");
    CHECK(SYS(timerfd_create,CLOCK_THREAD_CPUTIME_ID,0,0,0) == -EINVAL, "bad-clock");
    int fd = SYS(timerfd_create,CLOCK_MONOTONIC,TFD_NONBLOCK | TFD_CLOEXEC,0,0);
    CHECK(fd >= 0 && SYS(fcntl,fd,F_GETFD,0,0) == FD_CLOEXEC, "create");
    uint64_t count = 0;
    CHECK(SYS(read,fd,&count,8,0) == -EAGAIN, "disarmed");
    struct itimerspec val = { .it_value.tv_nsec = 1000000000L };
    CHECK(SYS(timerfd_settime,fd,0,&val,0) == -EINVAL, "bad-timespec");
    struct itimerspec old = {0};
    struct itimerspec off = {0};
    struct pollfd p = { .fd = fd, .events = POLLIN };
    CHECK(SYS(poll,&p,1,0,0) == 0, "empty-poll");
    long start = now();
    val.it_value.tv_nsec = 30000000;
    CHECK(!SYS(timerfd_settime,fd,0,&val,&old) &&
          old.it_value.tv_sec == 0 && old.it_value.tv_nsec == 0, "relative");
    CHECK(SYS(poll,&p,1,500,0) == 1 && p.revents == POLLIN &&
          now() >= start + 30000000, "poll");
    CHECK(SYS(read,fd,&count,7,0) == -EINVAL, "short");
    CHECK(SYS(read,fd,&count,8,0) == 8 && count == 1 &&
          SYS(read,fd,&count,8,0) == -EAGAIN, "read-once");
    CHECK(!SYS(timerfd_gettime,fd,&old,0,0) && !old.it_value.tv_sec &&
          !old.it_value.tv_nsec, "expired");
    int ep = SYS(epoll_create1,0,0,0,0);
    struct epoll_event ev = { .events = EPOLLIN | EPOLLET, .data.u64 = 0x12777127 };
    CHECK(ep >= 0 && !SYS(epoll_ctl,ep,EPOLL_CTL_ADD,fd,&ev), "epoll-create");
    for (int i=0; i < 2; ++i) {
        long deadline = now() + (i == 0 ? 25000000 : -1);
        val.it_value = (struct timespec){ deadline / 1000000000L, deadline % 1000000000L };
        CHECK(!SYS(timerfd_settime,fd,TFD_TIMER_ABSTIME,&val,0), "absolute");
        CHECK(SYS(epoll_wait,ep,&ev,1,500) == 1 && ev.events == EPOLLIN &&
              ev.data.u64 == 0x12777127 && now() >= deadline, "epoll-wake");
        CHECK(SYS(epoll_wait,ep,&ev,1,0) == 0, "edge-once");
        CHECK(SYS(read,fd,&count,8,0) == 8 && count == 1, "edge-read");
    }
    val.it_value = val.it_interval = (struct timespec){ 0, 5000000 };
    CHECK(!SYS(timerfd_settime,fd,0,&val,0), "interval");
    struct timespec pause = { 0, 35000000 };
    CHECK(!SYS(nanosleep,&pause,0,0,0), "sleep");
    CHECK(!SYS(timerfd_gettime,fd,&old,0,0) &&
          old.it_interval.tv_nsec == 5000000 && old.it_value.tv_nsec <= 5000000,
          "time-left");
    int dupfd = SYS(dup,fd,0,0,0);
    CHECK(dupfd >= 0 && SYS(read,dupfd,&count,8,0) == 8 && count >= 7,
          "periods");
    CHECK(!SYS(timerfd_settime,fd,0,&off,&old) && old.it_interval.tv_nsec == 5000000 &&
          SYS(read,dupfd,&count,8,0) == -EAGAIN, "disarm");
    CHECK(!SYS(close,dupfd,0,0,0) && !SYS(close,ep,0,0,0) &&
          !SYS(close,fd,0,0,0), "close");
    fd = SYS(timerfd_create,CLOCK_MONOTONIC,0,0,0);
    val.it_interval = off.it_interval;
    CHECK(fd >= 0 && !SYS(timerfd_settime,fd,0,&val,0) &&
          SYS(read,fd,&count,8,0) == 8 && count == 1 &&
          !SYS(close,fd,0,0,0), "blocking");
    MSG("OS127_TIMER PASS poll=1 edge=2 periodic=1 dup=1 disarm=1 blocking=1\n");
    stop(0);
}
