/* PLAN-160 (K-05 E). Local IPC & SCM_RIGHTS probe for K-02 parity (`ipc` case).
 * Runs under UID/GID 1000.
 *   ipc_probe ipc    -> Unix stream socket + SO_PEERCRED + flock contention + named MAP_SHARED
 *   ipc_probe rights -> socketpair + memfd + SCM_RIGHTS after sender close + MAP_SHARED
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <unistd.h>

#define LOG(fmt, ...) do { \
    char _b[512]; \
    int _n = snprintf(_b, sizeof _b, fmt "\n", __VA_ARGS__); \
    if (_n > 0) (void)write(1, _b, (size_t)(_n < (int)sizeof _b ? _n : (int)sizeof _b - 1)); \
} while (0)

static void fail(const char *what) {
    LOG("OS160_IPC_FAIL op=%s errno=%d", what, errno);
    exit(1);
}

static int run_ipc(void) {
    const char *dir = "/tmp/os160-ipc";
    (void)mkdir(dir, 0700);
    const char *sock_path = "/tmp/os160-ipc/test.sock";
    const char *lock_path = "/tmp/os160-ipc/test.lock";
    const char *shm_path  = "/tmp/os160-ipc/test.shm";
    (void)unlink(sock_path);
    (void)unlink(lock_path);
    (void)unlink(shm_path);

    /* 1. flock single-instance contention */
    int l1 = open(lock_path, O_CREAT | O_RDWR | O_CLOEXEC, 0600);
    if (l1 < 0) fail("lock-open1");
    if (flock(l1, LOCK_EX | LOCK_NB) != 0) fail("lock-ex1");

    int l2 = open(lock_path, O_RDWR | O_CLOEXEC);
    if (l2 < 0) fail("lock-open2");
    if (flock(l2, LOCK_EX | LOCK_NB) == 0 || (errno != EAGAIN && errno != EWOULDBLOCK))
        fail("lock-contend");
    if (flock(l1, LOCK_UN) != 0) fail("lock-unlock1");
    if (flock(l2, LOCK_EX | LOCK_NB) != 0) fail("lock-takeover2");
    close(l1);
    close(l2);

    /* 2. Named shared memory across processes */
    int sfd = open(shm_path, O_CREAT | O_RDWR | O_TRUNC | O_CLOEXEC, 0600);
    if (sfd < 0) fail("shm-open");
    if (ftruncate(sfd, 4096) != 0) fail("shm-trunc");
    char *pmap = mmap(NULL, 4096, PROT_READ | PROT_WRITE, MAP_SHARED, sfd, 0);
    if (pmap == MAP_FAILED) fail("shm-mmap-parent");
    memcpy(pmap, "PARENT160", 9);

    /* 3. Unix stream socket + SO_PEERCRED */
    int srv = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
    if (srv < 0) fail("sock");
    struct sockaddr_un addr;
    memset(&addr, 0, sizeof addr);
    addr.sun_family = AF_UNIX;
    strncpy(addr.sun_path, sock_path, sizeof addr.sun_path - 1);
    if (bind(srv, (struct sockaddr *)&addr, sizeof addr) != 0) fail("bind");
    if (listen(srv, 4) != 0) fail("listen");

    pid_t pid = fork();
    if (pid < 0) fail("fork");
    if (pid == 0) {
        close(srv);
        munmap(pmap, 4096);
        close(sfd);
        int cli = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
        if (cli < 0) _exit(11);
        if (connect(cli, (struct sockaddr *)&addr, sizeof addr) != 0) _exit(12);
        struct ucred cr;
        socklen_t clen = sizeof cr;
        if (getsockopt(cli, SOL_SOCKET, SO_PEERCRED, &cr, &clen) != 0) _exit(13);
        if (cr.uid != 1000 || cr.gid != 1000 || cr.pid <= 0) _exit(14);
        int cfd = open(shm_path, O_RDWR | O_CLOEXEC);
        if (cfd < 0) _exit(15);
        char *cmap = mmap(NULL, 4096, PROT_READ | PROT_WRITE, MAP_SHARED, cfd, 0);
        if (cmap == MAP_FAILED) _exit(16);
        if (memcmp(cmap, "PARENT160", 9) != 0) _exit(17);
        memcpy(cmap + 16, "CHILD160", 8);
        munmap(cmap, 4096);
        close(cfd);
        if (write(cli, "PING", 4) != 4) _exit(18);
        char ack[4];
        if (read(cli, ack, 4) != 4 || memcmp(ack, "PONG", 4) != 0) _exit(19);
        close(cli);
        _exit(0);
    }

    int acc = accept4(srv, NULL, NULL, SOCK_CLOEXEC);
    if (acc < 0) fail("accept4");
    struct ucred pcr;
    socklen_t plen = sizeof pcr;
    if (getsockopt(acc, SOL_SOCKET, SO_PEERCRED, &pcr, &plen) != 0) fail("peercred");
    if (pcr.pid != pid || pcr.uid != 1000 || pcr.gid != 1000) fail("peercred-val");
    char msg[4];
    if (read(acc, msg, 4) != 4 || memcmp(msg, "PING", 4) != 0) fail("recv-ping");
    if (memcmp(pmap + 16, "CHILD160", 8) != 0) fail("shm-child-write");
    if (write(acc, "PONG", 4) != 4) fail("send-pong");
    close(acc);
    close(srv);
    int st = 0;
    if (waitpid(pid, &st, 0) != pid || !WIFEXITED(st) || WEXITSTATUS(st) != 0) fail("child-wait");
    munmap(pmap, 4096);
    close(sfd);
    (void)unlink(sock_path);
    (void)unlink(lock_path);
    (void)unlink(shm_path);
    LOG("OS160_IPC peer_pid=%d uid=%u gid=%u flock=ok shm=ok all=ok",
        (int)pcr.pid, (unsigned)pcr.uid, (unsigned)pcr.gid);
    return 0;
}

static int run_rights(void) {
    int sp[2];
    if (socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, sp) != 0) fail("socketpair");

    int mfd = memfd_create("os160-rights", MFD_CLOEXEC);
    if (mfd < 0) fail("memfd");
    if (ftruncate(mfd, 4096) != 0) fail("memfd-trunc");
    char *p = mmap(NULL, 4096, PROT_READ | PROT_WRITE, MAP_SHARED, mfd, 0);
    if (p == MAP_FAILED) fail("memfd-mmap-send");
    memcpy(p, "RIGHTS160", 9);
    munmap(p, 4096);

    char data = 'R';
    struct iovec iov = { .iov_base = &data, .iov_len = 1 };
    union {
        char buf[CMSG_SPACE(sizeof(int))];
        struct cmsghdr align;
    } cbuf;
    memset(&cbuf, 0, sizeof cbuf);
    struct msghdr hdr;
    memset(&hdr, 0, sizeof hdr);
    hdr.msg_iov = &iov;
    hdr.msg_iovlen = 1;
    hdr.msg_control = cbuf.buf;
    hdr.msg_controllen = sizeof cbuf.buf;
    struct cmsghdr *cm = CMSG_FIRSTHDR(&hdr);
    cm->cmsg_level = SOL_SOCKET;
    cm->cmsg_type = SCM_RIGHTS;
    cm->cmsg_len = CMSG_LEN(sizeof(int));
    memcpy(CMSG_DATA(cm), &mfd, sizeof(int));
    if (sendmsg(sp[0], &hdr, 0) != 1) fail("sendmsg");
    /* Close original fd before receiver receives it! */
    close(mfd);

    char rdata = 0;
    struct iovec riov = { .iov_base = &rdata, .iov_len = 1 };
    union {
        char buf[CMSG_SPACE(sizeof(int))];
        struct cmsghdr align;
    } rcbuf;
    memset(&rcbuf, 0, sizeof rcbuf);
    struct msghdr rhdr;
    memset(&rhdr, 0, sizeof rhdr);
    rhdr.msg_iov = &riov;
    rhdr.msg_iovlen = 1;
    rhdr.msg_control = rcbuf.buf;
    rhdr.msg_controllen = sizeof rcbuf.buf;
    if (recvmsg(sp[1], &rhdr, 0) != 1 || rdata != 'R') fail("recvmsg");
    int rfd = -1;
    for (struct cmsghdr *c = CMSG_FIRSTHDR(&rhdr); c; c = CMSG_NXTHDR(&rhdr, c)) {
        if (c->cmsg_level == SOL_SOCKET && c->cmsg_type == SCM_RIGHTS) {
            memcpy(&rfd, CMSG_DATA(c), sizeof(int));
            break;
        }
    }
    if (rfd < 0) fail("no-rights-fd");
    char *q = mmap(NULL, 4096, PROT_READ | PROT_WRITE, MAP_SHARED, rfd, 0);
    if (q == MAP_FAILED) fail("memfd-mmap-recv");
    if (memcmp(q, "RIGHTS160", 9) != 0) fail("memfd-content");
    munmap(q, 4096);
    close(rfd);
    close(sp[0]);
    close(sp[1]);
    LOG("OS160_RIGHTS fd_pass=ok mmap=ok all=ok rfd=%d", rfd);
    return 0;
}

int main(int argc, char **argv) {
    if (argc != 2) return 64;
    if (strcmp(argv[1], "ipc") == 0) return run_ipc();
    if (strcmp(argv[1], "rights") == 0) return run_rights();
    return 64;
}
