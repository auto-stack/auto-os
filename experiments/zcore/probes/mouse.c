/* PLAN-127. A real QMP relative movement of (+37,-21), left down, left up.
 * Optionally pass "keys" and also send the A key down and up.
 * gcc -std=c11 -Os -Wall -Wextra -Werror -ffreestanding -fno-stack-protector \
 *     -fPIE -nostdlib -static-pie -Wl,--build-id=none mouse.c -o mouse
 */
#define _GNU_SOURCE
#include <asm/unistd.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <time.h>

__asm__(".text\n.global _start\n_start:\n"
        "mov %rsp,%rdi\nand $-16,%rsp\ncall run\nud2\n");

static long raw(long n, long a, long b, long c) {
    __asm__ volatile("syscall" : "+a"(n) : "D"(a), "S"(b), "d"(c)
                     : "rcx", "r11", "memory", "cc");
    return n;
}
#define S(n,a,b,c) raw(__NR_##n,(long)(a),(long)(b),(long)(c))
#define LOG(str) S(write,1,str,sizeof(str)-1)

static _Noreturn void stop(int rc) {
    if (rc) LOG("OS127_MOUSE FAIL\n");
    S(exit_group,rc,0,0);
    __builtin_trap();
}

static int device(const char *path) {
    long fd = S(open,path,O_RDONLY | O_NONBLOCK,0);
    int version = 0;
    struct input_event e;
    if (fd < 0 || S(ioctl,fd,EVIOCGVERSION,&version) || version != EV_VERSION)
        stop(2);
    if (S(read,fd,&e,sizeof e) != -EAGAIN) stop(3);
    return fd;
}

void run(long *stack) {
    const char *option = (const char *)stack[2];
    int keys = stack[0] == 2;
    if (stack[0] < 1 || stack[0] > 2 ||
        (keys && (option[0] != 'k' || option[1] != 'e' || option[2] != 'y' ||
                  option[3] != 's' || option[4] != 0))) stop(4);
    int fd[2] = { device("/dev/input/event0"), -1 };
    if (keys) fd[1] = device("/dev/input/event1");
    int down[2] = {0}, done[2] = {0};
    long dx = 0, dy = 0;
    LOG("OS127_MOUSE READY\n");
    for (int tick = 0; tick < 200; ++tick) {
        for (int dev = 0; dev <= keys; ++dev) {
            struct input_event ev[16];
            long n = S(read,fd[dev],ev,sizeof ev);
            if (n == -EAGAIN) continue;
            if (n <= 0 || n % sizeof *ev) stop(5);
            for (long j = 0; j < n / (long)sizeof *ev; ++j) {
                const struct input_event *e = ev + j;
                if (e->type == EV_REL && !dev) {
                    if (e->code == REL_X) dx += e->value;
                    if (e->code == REL_Y) dy += e->value;
                } else if (e->type == EV_KEY && e->code == (dev ? KEY_A : BTN_LEFT)) {
                    if (down[dev] == 0 && e->value == 1) down[dev] = 1;
                    else if (down[dev] == 1 && e->value == 0) down[dev] = 2;
                    else stop(6);
                } else if (e->type == EV_SYN) {
                    if (e->code == SYN_DROPPED) stop(7);
                    if (e->code == SYN_REPORT && down[dev] == 2) done[dev] = 1;
                }
            }
        }
        if (done[0] && (!keys || done[1])) {
            if (dx != 37 || dy != -21) stop(8);
            for (int i = 0; i <= keys; ++i) if (S(close,fd[i],0,0)) stop(9);
            if (keys) LOG("OS127_KEY PASS key=A down=1 up=1\n");
            LOG("OS127_MOUSE PASS dx=37 dy=-21 down=1 up=1\n");
            stop(0);
        }
        struct timespec sleep_time = { 0, 20000000 };
        if (S(nanosleep,&sleep_time,0,0)) stop(10);
    }
    stop(11);
}
