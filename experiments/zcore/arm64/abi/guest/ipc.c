/* PLAN-156 V-08..12. One dynamic probe per case, root at entry. All files
 * live in this guest's private runtime directory. Children write one row at
 * a time, ordered by protocol barriers or by waitpid, never by sleeps. */
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include <errno.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <unistd.h>

extern const char *probe_mode;
enum { USER = 1000, PAGE = 4096, SLOTS = 12 };
static const char *which, *nonce;
static char runtime[72], app[88];
static struct sockaddr_un addr = { .sun_family = AF_UNIX };

static _Noreturn void fail(int line, const char *what) {
    int e = errno;
    char s[320];
    int n = snprintf(s, sizeof s, "IPC_FAIL %s pid=%d line=%d errno=%d %s\n",
                     which, getpid(), line, e, what);
    if (n > 0 && n < (int)sizeof s && write(2, s, n) != n) _exit(98);
    _exit(97);
}
#define MUST(expr) do { if (!(expr)) fail(__LINE__, #expr); } while (0)
#define REJECT(expr, err) do { errno = 0; MUST((expr) == -1 && errno == (err)); } while (0)

static void row(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
static void row(const char *fmt, ...) {
    char text[384];
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(text, sizeof text, fmt, ap);
    va_end(ap);
    MUST(n > 0 && n < (int)sizeof text && write(1, text, n) == n);
}

static void shut(int fd) { MUST(close(fd) == 0); }
static void put(int fd, char c) { MUST(write(fd, &c, 1) == 1); }
static void take(int fd, char c) {
    char got;
    MUST(read(fd, &got, 1) == 1 && got == c);
}
static void eof(int fd) {
    char c;
    MUST(read(fd, &c, 1) == 0);
}
static pid_t spawn(void) {
    pid_t p = fork();
    MUST(p >= 0);
    return p;
}
static void reap(pid_t p) {
    int status = -1;
    MUST(waitpid(p, &status, 0) == p && status == 0);
}
static void ids(unsigned id) {
    MUST(getuid() == id && geteuid() == id && getgid() == id && getegid() == id);
}
static void directory(const char *path) {
    struct stat st;
    MUST(mkdir(path, 0700) == 0 && stat(path, &st) == 0);
    MUST(S_ISDIR(st.st_mode) && (st.st_mode & 0777) == 0700 && st.st_uid == USER);
}
static void setup(void) {
    MUST(setgid(USER) == 0 && setuid(USER) == 0);
    ids(USER);
    MUST(setenv("XDG_RUNTIME_DIR", runtime, 1) == 0);
    directory(getenv("XDG_RUNTIME_DIR"));
    directory(app);
    MUST(chdir(app) == 0);
}
static int file(const char *name, int create) {
    int flags = create ? O_RDWR | O_CREAT | O_EXCL : O_RDWR;
    int fd = open(name, flags, 0600);
    struct stat st;
    MUST(fd >= 0 && fstat(fd, &st) == 0 && S_ISREG(st.st_mode));
    MUST(st.st_uid == USER && (st.st_mode & 0777) == 0600);
    return fd;
}
static void remove_name(const char *s) { MUST(unlink(s) == 0); }
static void again(const char *role) {
    MUST(setenv("OS156_REEXEC", role, 1) == 0);
    const char *exe = "/run/os153/bin/probe";
    execl(exe, exe, which, nonce, probe_mode, (char *)NULL);
    fail(__LINE__, "exec probe");
}

static int stream(void) {
    int s = socket(AF_UNIX, SOCK_STREAM, 0);
    MUST(s >= 0);
    return s;
}
static int server(void) {
    int s = stream();
    MUST(bind(s, (struct sockaddr *)&addr, sizeof addr) == 0 && listen(s, 1) == 0);
    return s;
}
static int client(void) {
    int s = stream();
    MUST(connect(s, (struct sockaddr *)&addr, sizeof addr) == 0);
    return s;
}
static struct ucred peer(int s, pid_t pid, unsigned id) {
    struct ucred u = { -1, (uid_t)-1, (gid_t)-1 };
    socklen_t n = sizeof u;
    MUST(getsockopt(s, SOL_SOCKET, SO_PEERCRED, &u, &n) == 0);
    MUST(n == sizeof u && n == 12 && u.pid == pid && u.uid == id && u.gid == id);
    return u;
}

/* V-08. The helper fork precedes setgid/setuid. It reaches the same
 * listener without opening the private directory to other users. */
static void uds(void) {
    int ready[2];
    MUST(pipe(ready) == 0);
    pid_t root = spawn();
    if (!root) {
        shut(ready[1]);
        take(ready[0], 'R');
        shut(ready[0]);
        ids(0);
        int s = client();
        struct ucred u = peer(s, getppid(), USER);
        MUST(u.uid != geteuid());
        eof(s);
        shut(s);
        row("reject-client pid=%d peer=%d/%u/%u bytes=0 eof=1\n",
            getpid(), u.pid, u.uid, u.gid);
        _exit(0);
    }
    shut(ready[0]);
    setup();
    REJECT(setuid(0), EPERM);
    ids(USER);
    int listener = server(), other = stream();
    REJECT(bind(other, (struct sockaddr *)&addr, sizeof addr), EADDRINUSE);
    shut(other);
    put(ready[1], 'R');
    shut(ready[1]);
    int bad = accept(listener, NULL, NULL);
    MUST(bad >= 0);
    struct ucred foreign = peer(bad, root, 0);
    MUST(foreign.uid != geteuid());
    shut(bad);
    reap(root);
    row("reject-server pid=%d peer=%d/%u/%u setuid0=EPERM bind=EADDRINUSE\n",
        getpid(), foreign.pid, foreign.uid, foreign.gid);

    pid_t child = spawn();
    if (!child) {
        shut(listener);
        ids(USER);
        again("uds");
    }
    int s = accept(listener, NULL, NULL);
    MUST(s >= 0);
    struct ucred u = peer(s, child, USER);
    MUST(u.uid == geteuid());
    take(s, 'A');
    put(s, 'B');
    take(s, 'C');
    eof(s);
    reap(child);
    row("server pid=%d peer=%d/%u/%u len=%zu stream=ABC eof=1 wait=%d/0\n",
        getpid(), u.pid, u.uid, u.gid, sizeof u, child);
    shut(s);
    shut(listener);
    remove_name(addr.sun_path);
}
static void uds_exec(void) {
    ids(USER);
    int s = client();
    struct ucred u = peer(s, getppid(), USER);
    MUST(u.uid == geteuid());
    put(s, 'A');
    take(s, 'B');
    put(s, 'C');
    row("client pid=%d peer=%d/%u/%u len=%zu exec=1000/1000\n",
        getpid(), u.pid, u.uid, u.gid, sizeof u);
    shut(s);
}

static void acquire(int fd) { MUST(flock(fd, LOCK_EX | LOCK_NB) == 0); }
static void busy(int fd) { REJECT(flock(fd, LOCK_EX | LOCK_NB), EWOULDBLOCK); }
static void unlock(int fd) { MUST(flock(fd, LOCK_UN) == 0); }

union ancillary {
    struct cmsghdr align;
    unsigned char data[CMSG_SPACE(sizeof(int))];
};
_Static_assert(sizeof(struct msghdr) == 56 && sizeof(struct cmsghdr) == 16 &&
               CMSG_LEN(sizeof(int)) == 20 && CMSG_SPACE(sizeof(int)) == 24,
               "AArch64 GNU LP64 socket ABI");
static ssize_t offer(int s, int fd, char byte) {
    union ancillary aux = {0};
    struct iovec io = { &byte, 1 };
    struct msghdr msg = { .msg_iov = &io, .msg_iovlen = 1,
                          .msg_control = aux.data, .msg_controllen = sizeof aux.data };
    struct cmsghdr *h = CMSG_FIRSTHDR(&msg);
    h->cmsg_len = CMSG_LEN(sizeof(int));
    h->cmsg_level = SOL_SOCKET;
    h->cmsg_type = SCM_RIGHTS;
    memcpy(CMSG_DATA(h), &fd, sizeof fd);
    return sendmsg(s, &msg, MSG_NOSIGNAL);
}
static int receive(int s, char expected, int truncate_control) {
    char byte = 0;
    union ancillary aux = {0};
    struct iovec io = { &byte, 1 };
    struct msghdr msg = { .msg_iov = &io, .msg_iovlen = 1 };
    if (!truncate_control) {
        msg.msg_control = aux.data;
        msg.msg_controllen = sizeof aux.data;
    }
    MUST(recvmsg(s, &msg, MSG_CMSG_CLOEXEC) == 1 && byte == expected);
    struct cmsghdr *h = CMSG_FIRSTHDR(&msg);
    if (truncate_control) {
        MUST((msg.msg_flags & MSG_CTRUNC) && !h && msg.msg_controllen == 0);
        return -1;
    }
    MUST(!(msg.msg_flags & MSG_CTRUNC) && h && h->cmsg_level == SOL_SOCKET);
    MUST(h->cmsg_type == SCM_RIGHTS && h->cmsg_len == CMSG_LEN(sizeof(int)));
    MUST(msg.msg_controllen == sizeof aux.data && CMSG_NXTHDR(&msg, h) == NULL);
    int fd;
    memcpy(&fd, CMSG_DATA(h), sizeof fd);
    MUST(fd >= 0 && fcntl(fd, F_GETFD) == FD_CLOEXEC);
    return fd;
}

/* V-09. Bound the receiver's fd allocation range, then inspect every
 * allocatable table entry. Negative transfers also test the queue's last
 * reference with a separate open of the same inode. */
static unsigned table(void) {
    unsigned mask = 0;
    for (int fd = 0; fd < SLOTS; ++fd) {
        int flags = fcntl(fd, F_GETFD);
        if (flags >= 0) mask |= 1u << fd;
        else MUST(errno == EBADF);
    }
    return mask;
}
static void rights_exec(const char *role) {
    int s, gate, marked, keep;
    MUST(sscanf(role, "rights:%d:%d:%d:%d", &s, &gate, &marked, &keep) == 4);
    ids(USER);
    REJECT(fcntl(marked, F_GETFD), EBADF);
    MUST(fcntl(keep, F_GETFD) == 0 && lseek(keep, 0, SEEK_CUR) == 2);
    shut(keep);
    struct rlimit limit = { SLOTS, SLOTS }, actual;
    MUST(prlimit(0, RLIMIT_NOFILE, &limit, NULL) == 0);
    MUST(prlimit(0, RLIMIT_NOFILE, NULL, &actual) == 0 && actual.rlim_cur == SLOTS);
    MUST(s >= 0 && gate >= 0 && s < SLOTS && gate < SLOTS && s != gate);
    unsigned before = table();
    MUST((before & (1u << s)) && (before & (1u << gate)));
    row("exec pid=%d closed=%d kept=%d offset=2\n", getpid(), marked, keep);
    put(s, 'B');
    take(gate, 'T');
    receive(s, 'T', 1);
    unsigned truncated = table();
    MUST(truncated == before);
    put(s, 'T');
    take(gate, 'D');
    shut(s); /* queued fd was never received */
    unsigned after = table();
    MUST(after == (before & ~(1u << s)));
    row("receiver pid=%d socket=%d gate=%d ctrunc=1 queued-close=1 table=%u/%u/%u\n",
        getpid(), s, gate, before, truncated, after);
    shut(gate);
}
static void rights(void) {
    int gate[2];
    MUST(pipe(gate) == 0);
    int listener = server();
    pid_t child = spawn();
    if (!child) {
        shut(gate[1]);
        shut(listener);
        int s = client();
        struct ucred u = peer(s, getppid(), USER);
        take(gate[0], 'A');
        int fd = receive(s, 'A', 0);
        take(fd, 'X');
        put(fd, 'Y');
        int keep = dup(fd);
        MUST(keep >= 0 && fcntl(keep, F_GETFD) == 0 && fcntl(fd, F_GETFD) == FD_CLOEXEC);
        row("recv pid=%d peer=%d fd=%d dup=%d cmsg=1/1/20/24 byte=A file=XY cloexec=1/0\n",
            getpid(), u.pid, fd, keep);
        char role[80];
        int n = snprintf(role, sizeof role, "rights:%d:%d:%d:%d", s, gate[0], fd, keep);
        MUST(n > 0 && n < (int)sizeof role);
        again(role);
    }
    shut(gate[0]);
    int s = accept(listener, NULL, NULL);
    MUST(s >= 0);
    peer(s, child, USER);
    shut(listener);
    remove_name(addr.sun_path);
    int fd = file("wire", 1);
    put(fd, 'X');
    MUST(lseek(fd, 0, SEEK_SET) == 0);
    int verify = file("wire", 0), shared = dup(fd);
    MUST(shared >= 0);
    remove_name("wire");
    REJECT(offer(s, -1, '!'), EBADF);
    MUST(offer(s, fd, 'A') == 1);
    shut(fd);
    put(gate[1], 'A');
    take(s, 'B');
    MUST(lseek(shared, 0, SEEK_CUR) == 2 && fcntl(shared, F_GETFD) == 0);
    char xy[3];
    MUST(read(verify, xy, sizeof xy) == 2 && xy[0] == 'X' && xy[1] == 'Y');
    shut(shared);
    shut(verify);
    row("send pid=%d peer=%d bad=EBADF reply=B file=%c%c offset=2\n",
        getpid(), child, xy[0], xy[1]);

    for (int i = 0; i < 2; ++i) {
        char action = i ? 'D' : 'T';
        int held = file("held", 1), rival = file("held", 0);
        remove_name("held");
        acquire(held);
        MUST(offer(s, held, action) == 1);
        shut(held);
        busy(rival);
        put(gate[1], action);
        if (i) reap(child);
        else take(s, 'T');
        acquire(rival);
        shut(rival);
        row("queue action=%c before=EWOULDBLOCK after=0\n", action);
    }
    shut(gate[1]);
    shut(s);
}

/* V-10 and V-12. Never encode page contents in the ordering channel. */
typedef volatile uint32_t *Words;
static int enough(int fd, size_t bytes) {
    struct stat st;
    MUST(fstat(fd, &st) == 0);
    return st.st_size >= (off_t)bytes;
}
static Words pages(int fd, size_t length, off_t offset, int flags) {
    MUST(enough(fd, length + (size_t)offset));
    void *p = mmap(NULL, length, PROT_READ | PROT_WRITE, flags, fd, offset);
    MUST(p != MAP_FAILED);
    return p;
}
static void unmap(Words w, size_t n) { MUST(munmap((void *)w, n) == 0); }
static int sized(const char *name, size_t size) {
    int fd = file(name, 1);
    MUST(ftruncate(fd, size) == 0);
    return fd;
}

struct channel { int tx, rx; };
/* Two unidirectional barriers. Close all unused ends so a failed child
 * cannot leave the other process waiting on its own writer. */
static pid_t paired(struct channel *link) {
    int a[2], b[2];
    MUST(pipe(a) == 0 && pipe(b) == 0);
    pid_t child = spawn();
    link->tx = child ? a[1] : b[1];
    link->rx = child ? b[0] : a[0];
    shut(child ? a[0] : a[1]);
    shut(child ? b[1] : b[0]);
    return child;
}
static void mapping(void) {
    enum { SIZE = PAGE * 2, NEXT = PAGE / sizeof(uint32_t) };
    struct channel ch;
    pid_t child = paired(&ch);
    if (!child) {
        take(ch.rx, 'A');
        int fd = file("frame", 0);
        Words w = pages(fd, SIZE, 0, MAP_SHARED);
        Words second = pages(fd, PAGE, PAGE, MAP_SHARED);
        shut(fd);
        MUST(w[NEXT] == 909 && *second == 909);
        put(ch.tx, 'B');
        take(ch.rx, 'C');
        uint32_t seen = w[0];
        MUST(seen == 1271 && *second == 909);
        w[0] = 1272;
        MUST(*second == 909 && w[NEXT] == 909);
        row("reader pid=%d offset=%d page2=%u read=%u wrote=%u\n",
            getpid(), PAGE, *second, seen, w[0]);
        unmap(w, SIZE);
        unmap(second, PAGE);
        put(ch.tx, 'D');
        _exit(0);
    }
    int fd = sized("frame", SIZE);
    Words w = pages(fd, SIZE, 0, MAP_SHARED);
    shut(fd);
    w[NEXT] = 909;
    put(ch.tx, 'A');
    take(ch.rx, 'B');
    remove_name("frame");
    w[0] = 1271;
    put(ch.tx, 'C');
    take(ch.rx, 'D');
    MUST(w[0] == 1272 && w[NEXT] == 909);
    row("writer pid=%d peer=%d unlinked=1 read=%u page2=%u\n",
        getpid(), child, w[0], w[NEXT]);
    unmap(w, SIZE);
    shut(ch.tx);
    shut(ch.rx);
    reap(child);

    fd = sized("frame", SIZE);
    Words fresh = pages(fd, SIZE, 0, MAP_SHARED);
    for (size_t i = 0; i < SIZE / sizeof(*fresh); ++i) MUST(fresh[i] == 0);
    Words private = pages(fd, PAGE, 0, MAP_PRIVATE);
    *private = 777;
    uint32_t value = 1;
    MUST(pread(fd, &value, sizeof value, 0) == sizeof value);
    MUST(*private == 777 && !fresh[0] && !value);
    errno = 0;
    MUST(mmap(NULL, PAGE, PROT_READ, MAP_SHARED, fd, 1) == MAP_FAILED && errno == EINVAL);
    row("fresh bytes=%d zero=1 private=%u shared=%u file=%u misaligned=EINVAL\n",
        SIZE, *private, *fresh, value);
    unmap(private, PAGE);
    unmap(fresh, SIZE);
    shut(fd);
    fd = file("frame", 0);
    MUST(!enough(fd, SIZE + 1));
    row("short declared=%d actual=%d admitted=0\n", SIZE + 1, SIZE);
    shut(fd);
    remove_name("frame");
}

/* V-10: two independently exec'ed children leave a live mapping at
 * termination. Fork both before creating any backing file or mapping. */
static const char *const backing[] = { "normal", "fatal" };

static void leave_view(const char *role) {
    int n, rx, tx;
    MUST(sscanf(role, "view:%d:%d:%d", &n, &rx, &tx) == 3 && (n == 0 || n == 1));
    ids(USER);
    take(rx, 'A');
    int fd = file(backing[n], 0);
    Words w = pages(fd, PAGE, 0, MAP_SHARED);
    shut(fd);
    put(tx, 'B');
    take(rx, 'C');
    MUST(*w == 9101u + n);
    *w += 10;
    row("view pid=%d role=%s unlinked=1 wrote=%u\n", getpid(), backing[n], *w);
    if (n) {
        __asm__ volatile(".inst 0x00000000");
        _exit(121);
    }
    _exit(0);
}

static void lifetime(void) {
    struct channel ch[2];
    pid_t kids[2];
    Words live[2];
    for (int i = 0; i < 2; ++i) {
        kids[i] = paired(&ch[i]);
        if (!kids[i]) {
            if (i) {
                shut(ch[0].rx);
                shut(ch[0].tx);
            }
            char role[64];
            snprintf(role, sizeof role, "view:%d:%d:%d", i, ch[i].rx, ch[i].tx);
            again(role);
        }
    }
    for (int i = 0; i < 2; ++i) {
        int fd = sized(backing[i], PAGE);
        live[i] = pages(fd, PAGE, 0, MAP_SHARED);
        shut(fd);
        put(ch[i].tx, 'A');
        take(ch[i].rx, 'B');
        remove_name(backing[i]);
        *live[i] = 9101u + i;
        put(ch[i].tx, 'C');
        int status = -1;
        MUST(waitpid(kids[i], &status, 0) == kids[i]);
        MUST(i ? WIFSIGNALED(status) && WTERMSIG(status) == SIGILL : status == 0);
        MUST(*live[i] == 9111u + i);
        row("survivor pid=%d wait=%d status=%d read=%u\n", getpid(), kids[i],
            status, *live[i]);
        shut(ch[i].rx);
        shut(ch[i].tx);
    }
    *live[0] += 100;
    *live[1] += 100;
    MUST(*live[0] == 9211 && *live[1] == 9212);
    row("last pid=%d live=%u/%u\n", getpid(), *live[0], *live[1]);
    /* The last two mappings are released by process exit as well. */
}

static void same_file(int fd, int other) {
    struct stat a, b;
    MUST(fstat(fd, &a) == 0 && fstat(other, &b) == 0);
    MUST(a.st_ino == b.st_ino && a.st_dev == b.st_dev);
}

/* V-11. Keep the inode named and the competing open live across exits. */
static void locks(void) {
    int a = file("claim", 1), b = file("claim", 0), other = file("other", 1);
    same_file(a, b);
    acquire(a);
    busy(b);
    acquire(other);
    shut(other);
    remove_name("other");
    struct channel ch;
    pid_t owner = paired(&ch);
    if (!owner) {
        shut(a);
        int c = file("claim", 0);
        same_file(b, c);
        shut(b);
        busy(c);
        put(ch.tx, 'A');
        take(ch.rx, 'B');
        busy(c);
        put(ch.tx, 'C');
        take(ch.rx, 'D');
        acquire(c);
        row("contender pid=%d busy=EWOULDBLOCK dup-close=EWOULDBLOCK unlocked=0 exit=held\n",
            getpid());
        _exit(0); /* neither close nor LOCK_UN */
    }
    take(ch.rx, 'A');
    int keep = dup(a);
    MUST(keep >= 0);
    shut(a);
    put(ch.tx, 'B');
    take(ch.rx, 'C');
    unlock(keep);
    put(ch.tx, 'D');
    reap(owner);
    shut(ch.tx);
    shut(ch.rx);
    acquire(b);
    row("holder pid=%d first=%d local=EWOULDBLOCK other=0 after-exit=0\n",
        getpid(), owner);
    unlock(b);

    /* The next owner acquires through an inherited open. Its parent
     * retains the last copy of that same description across wait. */
    pid_t second = spawn();
    if (!second) {
        shut(b);
        acquire(keep);
        _exit(0);
    }
    reap(second);
    busy(b);
    shut(keep);
    acquire(b);
    row("handoff owner=%d surviving=EWOULDBLOCK last-close=0\n", second);
    shut(b);
    remove_name("claim");
}

/* V-12. A client and server exchange two different underlying files in
 * one connection. Each direction reads the partner's store, even when
 * neither endpoint has a descriptor or name left for the second file. */
static void session_server(int listener, pid_t client_pid, unsigned round) {
    int s = accept(listener, NULL, NULL);
    MUST(s >= 0);
    struct ucred who = peer(s, client_pid, USER);
    shut(listener);
    unsigned seed = 8000 + round * 100;
    int fd = sized("named", PAGE);
    Words frame = pages(fd, PAGE, 0, MAP_SHARED);
    shut(fd);
    MUST(!*frame);
    *frame = seed + 1;
    put(s, 'A');
    take(s, 'B');
    uint32_t named = *frame;
    MUST(named == seed + 2);
    unmap(frame, PAGE);
    remove_name("named");

    fd = sized("anonymous", PAGE);
    frame = pages(fd, PAGE, 0, MAP_SHARED);
    MUST(!*frame);
    remove_name("anonymous");
    MUST(offer(s, fd, 'C') == 1);
    shut(fd);
    take(s, 'D');
    *frame = seed + 3;
    put(s, 'E');
    take(s, 'F');
    MUST(*frame == seed + 4);
    row("session=%u server=%d peer=%d/%u/%u named=%u rights=%u\n",
        round, getpid(), who.pid, who.uid, who.gid, named, *frame);
    unmap(frame, PAGE);
    shut(s);
    remove_name(addr.sun_path);
}
static void session_client(pid_t owner, unsigned round) {
    int s = client();
    struct ucred who = peer(s, owner, USER);
    unsigned seed = 8000 + round * 100;
    take(s, 'A');
    int fd = file("named", 0);
    Words w = pages(fd, PAGE, 0, MAP_SHARED);
    shut(fd);
    uint32_t named = *w;
    MUST(named == seed + 1);
    *w = seed + 2;
    unmap(w, PAGE);
    put(s, 'B');
    fd = receive(s, 'C', 0);
    w = pages(fd, PAGE, 0, MAP_SHARED);
    shut(fd);
    put(s, 'D');
    take(s, 'E');
    uint32_t passed = *w;
    MUST(passed == seed + 3);
    *w = seed + 4;
    unmap(w, PAGE);
    put(s, 'F');
    eof(s);
    shut(s);
    row("session=%u client=%d peer=%d/%u/%u named=%u rights=%u eof=1\n",
        round, getpid(), who.pid, who.uid, who.gid, named, passed);
}
static void joint(void) {
    int ready[2];
    MUST(pipe(ready) == 0);
    pid_t first = spawn();
    if (!first) {
        shut(ready[0]);
        int claim = file("claim", 1);
        acquire(claim);
        int listener = server();
        put(ready[1], 'A');
        shut(ready[1]);
        session_server(listener, getppid(), 1);
        _exit(0);
    }
    shut(ready[1]);
    take(ready[0], 'A');
    shut(ready[0]);
    int rival = file("claim", 0);
    busy(rival);
    row("claim owner=%d next=%d busy=EWOULDBLOCK\n", first, getpid());
    session_client(first, 1);
    reap(first);
    int check = file("claim", 0);
    same_file(check, rival);
    shut(check);
    acquire(rival);
    row("takeover pid=%d wait=%d/0 acquired=0\n", getpid(), first);
    int listener = server();
    pid_t second = spawn();
    if (!second) {
        shut(listener);
        shut(rival);
        session_client(getppid(), 2);
        _exit(0);
    }
    session_server(listener, second, 2);
    reap(second);
    shut(rival);
    check = file("claim", 0);
    acquire(check);
    shut(check);
    remove_name("claim");
    row("clean wait=%d/0 lock=0\n", second);
}

int ipc(const char *name, const char *token) {
    which = name;
    nonce = token;
    MUST(strlen(token) == 32 && strspn(token, "0123456789abcdef") == 32);
    MUST(strlen(name) <= 8);
    snprintf(runtime, sizeof runtime, "/tmp/os156-%s-%s", token, name);
    snprintf(app, sizeof app, "%s/autoos-rq", runtime);
    snprintf(addr.sun_path, sizeof addr.sun_path, "%s/rq.sock", app);
    const char *role = getenv("OS156_REEXEC");
    if (role) {
        MUST(getenv("XDG_RUNTIME_DIR") && !strcmp(getenv("XDG_RUNTIME_DIR"), runtime));
        if (!strcmp(name, "uds") && !strcmp(role, "uds")) uds_exec();
        else if (!strcmp(name, "rights") && !strncmp(role, "rights:", 7)) rights_exec(role);
        else if (!strcmp(name, "lifetime")) leave_view(role);
        else fail(__LINE__, "bad exec role");
        return 0;
    }
    ids(0);
    row("IPC %s nonce=%s pid=%d mode=%s\n", which, nonce, getpid(), probe_mode);
    if (!strcmp(name, "uds")) {
        uds();
    } else {
        setup();
        if (!strcmp(name, "rights")) rights();
        else if (!strcmp(name, "map")) mapping();
        else if (!strcmp(name, "lock")) locks();
        else if (!strcmp(name, "joint")) joint();
        else if (!strcmp(name, "lifetime")) lifetime();
        else fail(__LINE__, "unknown IPC case");
    }
    int status;
    REJECT(waitpid(-1, &status, WNOHANG), ECHILD);
    MUST(chdir("/") == 0 && rmdir(app) == 0 && rmdir(runtime) == 0);
    row("DONE %s pid=%d uid=%u gid=%u wait=ECHILD\n",
        which, getpid(), geteuid(), getegid());
    return 0;
}
