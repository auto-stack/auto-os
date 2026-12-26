/* PLAN-127, Linux x86-64 only. Headers describe the ABI. No libc or startup files.
 * Use a separate ROOTPROC per case, especially for undispatched syscalls. */
#define _GNU_SOURCE
#include <asm/unistd.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/fb.h>
#include <linux/input.h>
#include <linux/prctl.h>
#include <stddef.h>
#include <stdint.h>
#include <sys/epoll.h>
#include <sys/file.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/un.h>

__asm__(".text\n.global _start\n_start:\n"
        "mov %rsp, %rdi\nand $-16, %rsp\ncall run\nud2\n");

static long raw(long nr, long a, long b, long c, long d, long e, long f) {
    register long r10 __asm__("r10") = d;
    register long r8 __asm__("r8") = e;
    register long r9 __asm__("r9") = f;
    __asm__ volatile("syscall" : "+a"(nr)
                     : "D"(a), "S"(b), "d"(c), "r"(r10), "r"(r8), "r"(r9)
                     : "rcx", "r11", "memory", "cc");
    return nr;
}
#define S0(n) raw(__NR_##n,0,0,0,0,0,0)
#define S1(n,a) raw(__NR_##n,(long)(a),0,0,0,0,0)
#define S2(n,a,b) raw(__NR_##n,(long)(a),(long)(b),0,0,0,0)
#define S3(n,a,b,c) raw(__NR_##n,(long)(a),(long)(b),(long)(c),0,0,0)
#define S4(n,a,b,c,d) raw(__NR_##n,(long)(a),(long)(b),(long)(c),(long)(d),0,0)
#define S5(n,a,b,c,d,e) raw(__NR_##n,(long)(a),(long)(b),(long)(c),(long)(d),(long)(e),0)
#define OPEN_NEW (O_RDWR | O_CREAT | O_EXCL)

static _Noreturn void finish(int code) {
    S1(exit_group, code);
    __builtin_trap();
}
static int equal(const char *p, const char *q) {
    while (*p && *p == *q) { ++p; ++q; }
    return *p == *q;
}
static char *append(char *p, const char *s) {
    while (*s) *p++ = *s++;
    return p;
}
static char *decimal(char *p, long n) {
    unsigned long u = (unsigned long)n;
    if (n < 0) { *p++ = '-'; u = 0UL - u; }
    char tmp[24];
    int count = 0;
    do { tmp[count++] = '0' + (u % 10); u /= 10; } while (u);
    while (count) *p++ = tmp[--count];
    return p;
}
/* Only internal, short literal labels reach the formatter. */
static long report(const char *label, long value) {
    char buf[128];
    char *p = append(buf, "OS127_PROBE ");
    p = append(p, label);
    *p++ = '=';
    p = decimal(p, value);
    *p++ = '\n';
    if (S3(write, 1, buf, p - buf) != p - buf) finish(3);
    return value;
}

static int identity(void) {
    long uid = report("uid.before", S0(geteuid));
    if (uid == 0) {
        uid = 1000;
        if (report("uid.setuid", S1(setuid, uid))) return 0;
    }
    long r = report("uid.real", S0(getuid));
    long e = report("uid.effective", S0(geteuid));
    return uid > 0 && r == uid && e == uid;
}

static int socket_check(void) {
    long fd = report("socket.af_unix_stream", S3(socket, AF_UNIX, SOCK_STREAM, 0));
    return fd >= 0 && S1(close, fd) == 0;
}

static int locks(void) {
    long a = report("flock.first_fd", S3(open, "claim", OPEN_NEW, 0600));
    long b = report("flock.second_fd", S2(open, "claim", O_RDWR));
    if (a < 0 || b < 0 || a == b) return 0;
    long own = report("flock.acquire", S2(flock, a, LOCK_EX | LOCK_NB));
    long busy = report("flock.compete", S2(flock, b, LOCK_EX | LOCK_NB));
    long release = report("flock.unlock", S2(flock, a, LOCK_UN));
    long retry = report("flock.retry", S2(flock, b, LOCK_EX | LOCK_NB));
    S1(close, b);
    S1(close, a);
    return own == 0 && busy == -EWOULDBLOCK && release == 0 && retry == 0;
}

typedef volatile uint32_t *Frame;
static Frame map_frame(int create) {
    long fd = report("mmap.fd", S3(open, "frame", create ? OPEN_NEW : O_RDWR, 0600));
    if (fd < 0) return NULL;
    if (create && report("mmap.ftruncate", S2(ftruncate, fd, 4096))) return NULL;
    long addr = raw(__NR_mmap, 0, 4096, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    report("mmap.addr", addr);
    if (S1(close, fd) || addr <= 0) return NULL;
    return (Frame)addr;
}

static int mappings(void) {
    Frame a = map_frame(1), b = map_frame(0);
    if (!a || !b || a == b) return 0;
    *a = 1271;
    long seen_b = report("mmap.second_read", *b);
    *b = 1272;
    long seen_a = report("mmap.first_read", *a);
    S2(munmap, b, 4096);
    S2(munmap, a, 4096);
    return seen_b == 1271 && seen_a == 1272;
}

static int reap(long child, int code) {
    int status = -1;
    long pid = report("wait.pid", S4(wait4, child, &status, 0, 0));
    report("wait.raw", status);
    return pid == child && status == (code << 8);
}

static int wait_check(void) {
    long child = S0(fork);
    if (!child) finish(7);
    if (report("wait.child", child) < 0) return 0;
    int ok = reap(child, 7);
    long again = report("wait.repeat", S4(wait4, child, 0, 0, 0));
    return ok && again == -ECHILD;
}

static int subreaper(void) {
    int enabled = -1;
    if (report("subreaper.set", S2(prctl, PR_SET_CHILD_SUBREAPER, 1))) return 0;
    if (report("subreaper.get", S2(prctl, PR_GET_CHILD_SUBREAPER, &enabled))) return 0;
    if (report("subreaper.enabled", enabled) != 1) return 0;
    int p[2];
    if (S1(pipe, p)) return 0;
    long child = S0(fork);
    if (!child) {
        S1(close, p[0]);
        long grandchild = S0(fork);
        if (!grandchild) finish(9);
        finish(S3(write, p[1], &grandchild, sizeof grandchild) == sizeof grandchild ? 0 : 1);
    }
    S1(close, p[1]);
    if (child < 0 || !reap(child, 0)) return 0;
    long grandchild;
    if (S3(read, p[0], &grandchild, sizeof grandchild) != sizeof grandchild) return 0;
    return report("subreaper.grandchild", grandchild) > 0 && reap(grandchild, 9);
}

/* Create both files after fork. Pipes only order observations, so this case
 * still measures the file semantics when the Unix socket API is missing. */
static int paired(void) {
    int out[2], back[2];
    if (S1(pipe, out) || S1(pipe, back)) return 0;
    long child = S0(fork);
    char token = 0;
    if (!child) {
        S1(close, out[0]);
        S1(close, back[1]);
        long fd = S3(open, "claim", OPEN_NEW, 0600);
        if (fd < 0 || report("pair.owner_lock", S2(flock, fd, LOCK_EX | LOCK_NB))) finish(1);
        Frame a = map_frame(1);
        if (!a) finish(2);
        *a = 1271;
        if (S3(write, out[1], "A", 1) != 1 || S3(read, back[0], &token, 1) != 1) finish(3);
        /* Exit without an explicit LOCK_UN or close. */
        finish(token == 'B' && report("pair.owner_read", *a) == 1272 ? 0 : 4);
    }
    if (report("pair.owner_pid", child) < 0) return 0;
    S1(close, out[1]);
    S1(close, back[0]);
    if (S3(read, out[0], &token, 1) != 1 || token != 'A') return 0;
    long fd = S2(open, "claim", O_RDWR);
    long busy = report("pair.compete", S2(flock, fd, LOCK_EX | LOCK_NB));
    Frame b = map_frame(0);
    long seen = report("pair.contender_read", b ? (long)*b : -1L);
    if (b) *b = 1272;
    if (S3(write, back[1], "B", 1) != 1) return 0;
    int ok = reap(child, 0);
    long retry = report("pair.after_exit", S2(flock, fd, LOCK_EX | LOCK_NB));
    return ok && fd >= 0 && busy == -EWOULDBLOCK && seen == 1271 && retry == 0;
}

static int peer(long sock, long pid) {
    struct ucred cred = { -1, (uid_t)-1, (gid_t)-1 };
    socklen_t len = sizeof cred;
    long rc = report("peer.getsockopt", S5(getsockopt, sock, SOL_SOCKET, SO_PEERCRED, &cred, &len));
    report("peer.expected_pid", pid);
    report("peer.pid", cred.pid);
    report("peer.uid", cred.uid);
    report("peer.gid", cred.gid);
    report("peer.len", len);
    return !rc && len == sizeof cred && cred.pid == pid && cred.uid != 0
        && cred.uid == S0(geteuid) && cred.gid == S0(getegid);
}

/* Pass a single fd and byte together. CMSG alignment and the receiver's
 * ability to use the actual transferred description are both observable. */
static int transfer(long sock, int send_fd) {
    char byte = send_fd >= 0 ? 'A' : 0;
    struct iovec io = { &byte, 1 };
    union {
        struct cmsghdr align;
        unsigned char data[CMSG_SPACE(sizeof(int))];
    } aux = {0};
    struct msghdr msg = { .msg_iov = &io, .msg_iovlen = 1,
                          .msg_control = aux.data, .msg_controllen = sizeof aux.data };
    struct cmsghdr *c = CMSG_FIRSTHDR(&msg);
    if (send_fd >= 0) {
        c->cmsg_level = SOL_SOCKET;
        c->cmsg_type = SCM_RIGHTS;
        c->cmsg_len = CMSG_LEN(sizeof(int));
        __builtin_memcpy(CMSG_DATA(c), &send_fd, sizeof send_fd);
        return report("rights.sendmsg", S3(sendmsg, sock, &msg, MSG_NOSIGNAL)) == 1;
    }
    if (report("rights.recvmsg", S3(recvmsg, sock, &msg, 0)) != 1 || byte != 'A') return 0;
    c = CMSG_FIRSTHDR(&msg);
    if (!c || msg.msg_flags & MSG_CTRUNC || c->cmsg_len != CMSG_LEN(sizeof(int)) ||
        msg.msg_controllen < c->cmsg_len || c->cmsg_level != SOL_SOCKET ||
        c->cmsg_type != SCM_RIGHTS) return 0;
    int fd;
    __builtin_memcpy(&fd, CMSG_DATA(c), sizeof fd);
    if (report("rights.received_fd", fd) < 0) return 0;
    if (S3(read, fd, &byte, 1) != 1 || report("rights.file_byte", byte) != 'X') return 0;
    if (S3(write, fd, "Y", 1) != 1 || S1(close, fd)) return 0;
    return S3(write, sock, "B", 1) == 1;
}

static int rights(void) {
    struct sockaddr_un addr = { .sun_family = AF_UNIX, .sun_path = "rq.sock" };
    long pid = S0(getpid);
    long listener = report("rights.socket", S3(socket, AF_UNIX, SOCK_STREAM, 0));
    if (listener < 0 || report("rights.bind", S3(bind, listener, &addr, sizeof addr)) ||
        report("rights.listen", S2(listen, listener, 1))) return 0;
    long child = S0(fork);
    if (!child) {
        S1(close, listener);
        long sock = S3(socket, AF_UNIX, SOCK_STREAM, 0);
        if (sock < 0 || report("rights.connect", S3(connect, sock, &addr, sizeof addr))) finish(1);
        int ok = peer(sock, pid);
        int received = transfer(sock, -1);
        S1(close, sock);
        finish(ok && received ? 0 : 2);
    }
    if (report("rights.child", child) < 0) return 0;
    long sock = report("rights.accept", S3(accept, listener, 0, 0));
    if (sock < 0) return 0;
    int ok = peer(sock, child);
    /* These descriptors cannot be inherited by the receiver. */
    int fd = S3(open, "shared", OPEN_NEW, 0600);
    if (fd < 0 || S3(write, fd, "X", 1) != 1 || S3(lseek, fd, 0, SEEK_SET) != 0) return 0;
    int verify = S2(open, "shared", O_RDONLY);
    if (verify < 0 || S1(unlink, "shared")) return 0;
    int sent = transfer(sock, fd);
    S1(close, fd);
    char reply = 0;
    if (!sent || S3(read, sock, &reply, 1) != 1) ok = 0;
    S1(close, sock);
    report("rights.reply", reply);
    if (!reap(child, 0)) ok = 0;
    char data[2] = {0};
    long n = report("rights.size", S3(read, verify, data, 2));
    report("rights.changed_byte", data[1]);
    return ok && reply == 'B' && n == 2 && data[0] == 'X' && data[1] == 'Y';
}

static int fb(void) {
    struct fb_var_screeninfo v = {0};
    struct fb_fix_screeninfo f = {0};
    long fd = report("fb.open", S2(open, "/dev/fb0", O_RDWR));
    if (fd < 0) return 0;
    long a = report("fb.var", S3(ioctl, fd, FBIOGET_VSCREENINFO, &v));
    long b = report("fb.fix", S3(ioctl, fd, FBIOGET_FSCREENINFO, &f));
    report("fb.width", v.xres);
    report("fb.height", v.yres);
    report("fb.bpp", v.bits_per_pixel);
    report("fb.stride", f.line_length);
    report("fb.length", f.smem_len);
    S1(close, fd);
    return !a && !b && v.xres && v.yres && v.bits_per_pixel &&
        (uint64_t)f.line_length * 8 >= (uint64_t)v.xres * v.bits_per_pixel &&
        (uint64_t)f.line_length * v.yres <= f.smem_len;
}

static int input(void) {
    int version = 0;
    long fd = report("input.event0", S2(open, "/dev/input/event0", O_RDONLY | O_NONBLOCK));
    if (fd < 0) return 0;
    long rc = report("input.ioctl", S3(ioctl, fd, EVIOCGVERSION, &version));
    S1(close, fd);
    return !rc && report("input.version", version) > 0;
}

static int drm(void) {
    long fd = report("drm.card0", S2(open, "/dev/dri/card0", O_RDWR));
    return fd >= 0 && !S1(close, fd);
}

static int shm(void) {
    char path[64];
    *decimal(append(path, "/dev/shm/os127-"), S0(getpid)) = 0;
    long fd = report("shm.create", S3(open, path, OPEN_NEW, 0600));
    if (fd < 0) return 0;
    return !S1(close, fd) && !S1(unlink, path);
}

static int devices(void) {
    int ok = report("fb.pass", fb());
    ok &= report("input.pass", input());
    ok &= report("drm.pass", drm());
    ok &= report("shm.pass", shm());
    return ok;
}

static int epoll_check(void) {
    int p[2];
    long ep = report("epoll.create", S1(epoll_create1, 0));
    if (ep < 0 || S1(pipe, p)) return 0;
    struct epoll_event ev = { .events = EPOLLIN, .data.u64 = 127 };
    if (report("epoll.add", S4(epoll_ctl, ep, EPOLL_CTL_ADD, p[0], &ev))) return 0;
    if (S3(write, p[1], "E", 1) != 1) return 0;
    ev = (struct epoll_event){0};
    long n = report("epoll.wait", S4(epoll_wait, ep, &ev, 1, 50));
    report("epoll.events", ev.events);
    report("epoll.tag", ev.data.u64);
    return n == 1 && (ev.events & EPOLLIN) && ev.data.u64 == 127;
}

static int eventfd_check(void) {
    uint64_t value = 0;
    long fd = report("eventfd.create", S2(eventfd2, 127, O_NONBLOCK));
    return fd >= 0 && S3(read, fd, &value, 8) == 8 && report("eventfd.read", value) == 127;
}

static int socketpair_check(void) {
    int sv[2] = {-1, -1};
    char b = 0;
    return !report("socketpair.create", S4(socketpair, AF_UNIX, SOCK_STREAM, 0, sv))
        && S3(write, sv[0], "A", 1) == 1 && S3(read, sv[1], &b, 1) == 1 && b == 'A';
}

static int in_private_dir(int (*fn)(void)) {
    char path[64];
    *decimal(append(path, "/tmp/os127-"), S0(getpid)) = 0;
    if (report("dir.mkdir", S2(mkdir, path, 0700)) || report("dir.chdir", S1(chdir, path))) return 0;
    int ok = fn();
    S1(unlink, "claim");
    S1(unlink, "frame");
    S1(unlink, "shared");
    S1(unlink, "rq.sock");
    if (S1(chdir, "/") || report("dir.rmdir", S1(rmdir, path))) return 0;
    return ok;
}

static int as_user(int (*fn)(void)) {
    int valid = identity();
    int observed = in_private_dir(fn);
    return valid && observed;
}

_Noreturn void run(long *stack) {
    const char *arg = stack[0] > 1 ? (const char *)stack[2] : "basic";
    int basic = equal(arg, "basic");
    int ok = 1, count = 0;
#define CASE(name, group, test) do { \
    if (((group) && basic) || equal(arg, name)) { \
        report(name ".begin", S0(getpid)); \
        ok &= report(name ".pass", (test)); \
        ++count; \
    } \
} while (0)
    CASE("uid", 1, identity());
    CASE("socket", 1, socket_check());
    CASE("flock", 1, in_private_dir(locks));
    CASE("mmap", 1, in_private_dir(mappings));
    CASE("devices", 1, devices());
    CASE("wait", 1, wait_check());
    CASE("fb", 0, fb());
    CASE("input", 0, input());
    CASE("drm", 0, drm());
    CASE("shm", 0, shm());
    CASE("pair", 0, as_user(paired));
    CASE("rights", 0, as_user(rights));
    CASE("subreaper", 0, subreaper());
    CASE("epoll", 0, epoll_check());
    CASE("eventfd", 0, eventfd_check());
    CASE("socketpair", 0, socketpair_check());
    report("cases", count);
    if (!count) finish(2);
    finish(ok ? 0 : 1);
}
