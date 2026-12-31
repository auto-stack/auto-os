/* PLAN-159 V-02 probe: VirtIO-GPU (/dev/fb0), VirtIO-Input (/dev/input/event0),
 * and Wayland event-loop ABI (memfd+seals, epoll, eventfd2, timerfd, socketpair, getdents64). */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/fb.h>
#include <linux/input.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/epoll.h>
#include <sys/eventfd.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/syscall.h>
#include <sys/timerfd.h>
#include <time.h>
#include <unistd.h>

#define LOG(fmt, ...) fprintf(stderr, "OS159_PROBE " fmt "\n", __VA_ARGS__)
enum { WIDTH = 800, HEIGHT = 600 };
static uint32_t fb_buf[HEIGHT][WIDTH];

static void die(const char *what) {
    LOG("fail=%s errno=%d", what, errno);
    exit(1);
}

static int probe_fb(void) {
    int fb = open("/dev/fb0", O_RDWR | O_CLOEXEC);
    if (fb < 0) die("fb-open");
    struct fb_var_screeninfo vinfo;
    struct fb_fix_screeninfo finfo;
    memset(&vinfo, 0, sizeof vinfo);
    memset(&finfo, 0, sizeof finfo);
    if (ioctl(fb, FBIOGET_VSCREENINFO, &vinfo) != 0) die("fb-vinfo");
    if (ioctl(fb, FBIOGET_FSCREENINFO, &finfo) != 0) die("fb-finfo");
    if (vinfo.xres != WIDTH || vinfo.yres != HEIGHT || vinfo.bits_per_pixel != 32 ||
        finfo.line_length != WIDTH * 4) {
        LOG("fail=fb-mode xres=%u yres=%u bpp=%u line=%u",
            vinfo.xres, vinfo.yres, vinfo.bits_per_pixel, finfo.line_length);
        exit(1);
    }
    /* Four distinct ARGB8888 quadrants so QMP screendump verifies exact RGB + stride. */
    for (int y = 0; y < HEIGHT; ++y) {
        for (int x = 0; x < WIDTH; ++x) {
            uint32_t c;
            if (y < HEIGHT / 2 && x < WIDTH / 2) c = 0xffd03030;      /* top-left: red */
            else if (y < HEIGHT / 2) c = 0xff30b040;                  /* top-right: green */
            else if (x < WIDTH / 2) c = 0xff3060d8;                   /* bottom-left: blue */
            else c = 0xffe0c020;                                      /* bottom-right: yellow */
            fb_buf[y][x] = c;
        }
    }
    ssize_t wrote = pwrite(fb, fb_buf, sizeof fb_buf, 0);
    if (wrote != (ssize_t)sizeof fb_buf) die("fb-pwrite");
    close(fb);
    LOG("fb=ok w=%u h=%u bpp=%u line=%u",
        vinfo.xres, vinfo.yres, vinfo.bits_per_pixel, finfo.line_length);
    return 0;
}

static int probe_input(void) {
    const char *dev = getenv("OS159_INPUT_DEV");
    if (!dev) dev = "/dev/input/event0";
    int fd = open(dev, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) die("input-open");
    /* Verify empty non-blocking read returns EAGAIN (negative control against dummy data). */
    struct input_event ev[16];
    ssize_t init_n = read(fd, ev, sizeof ev);
    if (init_n >= 0 || errno != EAGAIN) {
        LOG("fail=input-initial-not-empty n=%zd errno=%d", init_n, errno);
        exit(1);
    }
    LOG("input_wait=ready dev=%s", dev);
    int seen_x = -1, seen_y = -1;
    int seen_down = 0, seen_up = 0;
    for (int iter = 0; iter < 1500; ++iter) {
        ssize_t n = read(fd, ev, sizeof ev);
        if (n < 0 && (errno == EAGAIN || errno == EINTR)) {
            usleep(10000);
            continue;
        }
        if (n <= 0 || n % (ssize_t)sizeof(struct input_event)) die("input-read");
        for (size_t i = 0; i < (size_t)n / sizeof(struct input_event); ++i) {
            if (ev[i].type == EV_ABS && ev[i].code == ABS_X) seen_x = (ev[i].value * WIDTH) / 32768;
            if (ev[i].type == EV_ABS && ev[i].code == ABS_Y) seen_y = (ev[i].value * HEIGHT) / 32768;
            if (ev[i].type == EV_KEY && ev[i].code == BTN_LEFT) {
                if (ev[i].value == 1) seen_down = 1;
                else if (ev[i].value == 0) seen_up = 1;
            }
        }
        if (seen_x >= 0 && seen_y >= 0 && seen_down && seen_up) break;
    }
    close(fd);
    if (!(seen_x >= 0 && seen_y >= 0 && seen_down && seen_up)) {
        LOG("fail=input-timeout x=%d y=%d down=%d up=%d", seen_x, seen_y, seen_down, seen_up);
        exit(1);
    }
    LOG("input=ok x=%d y=%d down=%d up=%d", seen_x, seen_y, seen_down, seen_up);
    return 0;
}

static int probe_abi(void) {
    /* 1. memfd_create + F_ADD_SEALS / F_GET_SEALS + mmap + negative seal test */
    int mfd = (int)syscall(SYS_memfd_create, "os159-test", MFD_CLOEXEC | MFD_ALLOW_SEALING);
    if (mfd < 0) die("memfd-create");
    if (ftruncate(mfd, 4096) != 0) die("memfd-trunc");
    char *m = mmap(NULL, 4096, PROT_READ | PROT_WRITE, MAP_SHARED, mfd, 0);
    if (m == MAP_FAILED) die("memfd-mmap");
    memcpy(m, "OS159MEMFD", 10);
    munmap(m, 4096);
    if (fcntl(mfd, F_ADD_SEALS, F_SEAL_SHRINK | F_SEAL_GROW | F_SEAL_SEAL) != 0) die("memfd-seal");
    int seals = fcntl(mfd, F_GET_SEALS);
    if ((seals & (F_SEAL_SHRINK | F_SEAL_GROW | F_SEAL_SEAL)) !=
        (F_SEAL_SHRINK | F_SEAL_GROW | F_SEAL_SEAL)) die("memfd-get-seals");
    /* Negative control: sealed memfd must reject further F_ADD_SEALS with EPERM */
    if (fcntl(mfd, F_ADD_SEALS, F_SEAL_WRITE) == 0 || errno != EPERM) die("memfd-seal-neg");
    char back[16] = {0};
    if (pread(mfd, back, 10, 0) != 10 || memcmp(back, "OS159MEMFD", 10) != 0) die("memfd-readback");
    close(mfd);

    /* 2. epoll + eventfd2 + timerfd + socketpair + negative epoll ctl */
    int ep = epoll_create1(EPOLL_CLOEXEC);
    if (ep < 0) die("epoll-create1");
    struct epoll_event ev = { .events = EPOLLIN, .data.u32 = 99 };
    /* Negative control: adding invalid fd must fail with EBADF */
    if (epoll_ctl(ep, EPOLL_CTL_ADD, 999, &ev) == 0 || errno != EBADF) die("epoll-badfd-neg");

    int efd = eventfd(0, EFD_CLOEXEC | EFD_NONBLOCK);
    if (efd < 0) die("eventfd2");
    ev.events = EPOLLIN; ev.data.u32 = 1;
    if (epoll_ctl(ep, EPOLL_CTL_ADD, efd, &ev) != 0) die("epoll-add-efd");
    uint64_t one = 3;
    if (write(efd, &one, sizeof one) != (ssize_t)sizeof one) die("eventfd-write");
    struct epoll_event out[4];
    int n = epoll_pwait(ep, out, 4, 1000, NULL);
    if (n != 1 || out[0].data.u32 != 1) die("epoll-wait-efd");
    uint64_t got = 0;
    if (read(efd, &got, sizeof got) != (ssize_t)sizeof got || got != 3) die("eventfd-read");
    epoll_ctl(ep, EPOLL_CTL_DEL, efd, NULL);
    close(efd);

    int tfd = timerfd_create(CLOCK_MONOTONIC, TFD_CLOEXEC | TFD_NONBLOCK);
    if (tfd < 0) die("timerfd-create");
    struct itimerspec its;
    memset(&its, 0, sizeof its);
    its.it_value.tv_nsec = 20 * 1000 * 1000; /* 20ms */
    if (timerfd_settime(tfd, 0, &its, NULL) != 0) die("timerfd-set");
    ev.events = EPOLLIN; ev.data.u32 = 2;
    if (epoll_ctl(ep, EPOLL_CTL_ADD, tfd, &ev) != 0) die("epoll-add-tfd");
    n = epoll_pwait(ep, out, 4, 2000, NULL);
    if (n != 1 || out[0].data.u32 != 2) die("epoll-wait-tfd");
    uint64_t exp = 0;
    if (read(tfd, &exp, sizeof exp) != (ssize_t)sizeof exp || exp < 1) die("timerfd-read");
    close(tfd);

    int sv[2] = {-1, -1};
    if (socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0, sv) != 0) die("socketpair");
    ev.events = EPOLLIN; ev.data.u32 = 3;
    if (epoll_ctl(ep, EPOLL_CTL_ADD, sv[1], &ev) != 0) die("epoll-add-sp");
    if (write(sv[0], "ping", 4) != 4) die("sp-write");
    n = epoll_pwait(ep, out, 4, 1000, NULL);
    if (n != 1 || out[0].data.u32 != 3) die("epoll-wait-sp");
    char sbuf[8] = {0};
    if (read(sv[1], sbuf, 4) != 4 || memcmp(sbuf, "ping", 4) != 0) die("sp-read");
    close(sv[0]); close(sv[1]); close(ep);

    /* 3. getdents64 d_type check on /dev */
    DIR *d = opendir("/dev");
    if (!d) die("opendir-dev");
    bool saw_dir = false, saw_chr = false;
    struct dirent *de;
    while ((de = readdir(d)) != NULL) {
        if (strcmp(de->d_name, "input") == 0 && de->d_type == DT_DIR) saw_dir = true;
        if (strcmp(de->d_name, "fb0") == 0 && de->d_type == DT_CHR) saw_chr = true;
    }
    closedir(d);
    if (!saw_dir || !saw_chr) {
        LOG("fail=d_type saw_dir=%d saw_chr=%d", saw_dir, saw_chr);
        exit(1);
    }

    LOG("abi=ok seals=%d", seals);
    return 0;
}

int main(int argc, char **argv) {
    setvbuf(stderr, NULL, _IONBF, 0);
    if (argc != 2) {
        LOG("fail=usage argc=%d", argc);
        return 64;
    }
    if (strcmp(argv[1], "fb") == 0) return probe_fb();
    if (strcmp(argv[1], "input") == 0) return probe_input();
    if (strcmp(argv[1], "abi") == 0) return probe_abi();
    if (strcmp(argv[1], "all") == 0) {
        probe_abi();
        probe_fb();
        probe_input();
        LOG("all=%s", "ok");
        return 0;
    }
    LOG("fail=unknown mode=%s", argv[1]);
    return 64;
}
