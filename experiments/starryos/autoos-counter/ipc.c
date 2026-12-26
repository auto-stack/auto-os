/* OS-125 V-03: exercise the Linux operations used by the local RQ transport.
 * Build separately: gcc -std=c11 -Wall -Wextra -Werror -g -static ipc.c -o ipc
 * Run as a non-root user, or as root in an isolated guest (drops to UID 1000).
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <unistd.h>

static void check(int ok, const char *step) {
    if (!ok) {
        fprintf(stderr, "OS125_IPC_FAIL pid=%d step=%s errno=%d\n",
                (int)getpid(), step, errno);
        exit(1);
    }
}

static void check_peer(int fd, pid_t pid, uid_t uid) {
    struct ucred cred = {0};
    socklen_t len = sizeof cred;
    check(getsockopt(fd, SOL_SOCKET, SO_PEERCRED, &cred, &len) == 0, "SO_PEERCRED");
    printf("OS125_IPC pid=%d uid=%u peer_pid=%d peer_uid=%u expected_pid=%d\n",
           (int)getpid(), (unsigned)geteuid(), (int)cred.pid, (unsigned)cred.uid, (int)pid);
    check(len == sizeof cred && cred.pid == pid && cred.uid == uid &&
          getuid() == uid && geteuid() == uid && uid != 0, "peer_identity");
}

static volatile uint32_t *frame(int create) {
    int fd = open("frame", O_RDWR | (create ? O_CREAT | O_EXCL : 0), 0600);
    check(fd >= 0, "frame_open");
    if (create)
        check(ftruncate(fd, 4096) == 0, "frame_size");
    void *mem = mmap(NULL, 4096, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    check(mem != MAP_FAILED, "frame_map");
    close(fd);
    return mem;
}

static void send_byte(int fd, char value) {
    check(write(fd, &value, 1) == 1, "socket_write");
}

static void expect_byte(int fd, char value) {
    char got;
    check(read(fd, &got, 1) == 1 && got == value, "socket_read");
}

static void client(const struct sockaddr_un *addr, pid_t server, uid_t uid) {
    int fd = socket(AF_UNIX, SOCK_STREAM, 0);
    check(fd >= 0, "client_socket");
    check(connect(fd, (const struct sockaddr *)addr, sizeof *addr) == 0, "connect");
    check_peer(fd, server, uid);
    expect_byte(fd, 'A');
    int lock = open("claim", O_RDWR);
    check(lock >= 0, "client_lock_open");
    check(flock(lock, LOCK_EX | LOCK_NB) == -1 && errno == EWOULDBLOCK, "lock_contended");
    printf("OS125_IPC flock=contended\n");
    volatile uint32_t *mem = frame(0);
    check(*mem == 0x125a, "client_shared_read");
    *mem = 0x125b;
    send_byte(fd, 'B');
    expect_byte(fd, 'C');
    check(flock(lock, LOCK_EX | LOCK_NB) == 0, "lock_reacquire");
    printf("OS125_IPC flock=reacquired\n");
    close(lock);
    close(fd);
}

static char dir[] = "/tmp/os125-ipc.XXXXXX";
static pid_t owner;

static void cleanup(void) {
    if (getpid() != owner)
        return;
    unlink("rq.sock");
    unlink("frame");
    unlink("claim");
    rmdir(dir);
}

int main(void) {
    setvbuf(stdout, NULL, _IONBF, 0);
    alarm(7);
    signal(SIGPIPE, SIG_IGN);
    if (geteuid() == 0)
        check(setuid(1000) == 0, "setuid");
    uid_t uid = geteuid();
    check(uid != 0 && uid == getuid(), "nonzero_uid");
    owner = getpid();
    printf("OS125_IPC server_pid=%d uid=%u\n", (int)owner, (unsigned)uid);
    check(mkdtemp(dir) && chdir(dir) == 0, "private_dir");
    atexit(cleanup);

    struct sockaddr_un addr = {.sun_family = AF_UNIX, .sun_path = "rq.sock"};
    int listener = socket(AF_UNIX, SOCK_STREAM, 0);
    check(listener >= 0, "server_socket");
    check(bind(listener, (struct sockaddr *)&addr, sizeof addr) == 0, "bind");
    check(listen(listener, 1) == 0, "listen");
    pid_t child = fork();
    check(child >= 0, "fork");
    if (child == 0) {
        alarm(6);
        close(listener);
        client(&addr, owner, uid);
        _exit(0);
    }

    int fd = accept(listener, NULL, NULL);
    check(fd >= 0, "accept");
    close(listener);
    check_peer(fd, child, uid);

    /* Create both files after fork. The client must reopen each by name. */
    int lock = open("claim", O_CREAT | O_EXCL | O_RDWR, 0600);
    check(lock >= 0, "server_lock_open");
    check(flock(lock, LOCK_EX | LOCK_NB) == 0, "lock_acquire");
    volatile uint32_t *mem = frame(1);
    *mem = 0x125a;
    send_byte(fd, 'A');
    expect_byte(fd, 'B');
    check(*mem == 0x125b, "server_shared_read");
    printf("OS125_IPC uds=bidirectional mmap=shared\n");
    check(flock(lock, LOCK_UN) == 0, "lock_release");
    close(lock);
    send_byte(fd, 'C');
    close(fd);

    int status;
    check(waitpid(child, &status, 0) == child && WIFEXITED(status) &&
          WEXITSTATUS(status) == 0, "client_exit");
    puts("OS125_IPC_PASS");
    return 0;
}
