// K-03 V-05. Build separately with gcc -std=c11 -g -Wall -Wextra -Werror -static config_http.c -o config_http
#define _POSIX_C_SOURCE 200809L
#include <arpa/inet.h>
#include <errno.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define CONFIG ".config/autoos/apps/desktop/config.at"
#define DESKTOP "/api/config/desktop"
#define SERVER "/run/current-system/sw/libexec/autoos/bin/auto-os-config-back-server"

static pid_t server;
static struct timespec start;
static volatile sig_atomic_t expired;

static long elapsed(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t)) abort();
    return (t.tv_sec - start.tv_sec) * 1000 + (t.tv_nsec - start.tv_nsec) / 1000000;
}

static void alarm_handler(int signo) {
    (void)signo;
    expired = 1;
}

static void check(int ok, const char *what) {
    if (!ok || expired || elapsed() > 8000) {
        fprintf(stderr, "K03_CONFIG FAIL step=%s pid=%d ms=%ld errno=%d\n",
                what, server, elapsed(), errno);
        exit(1);
    }
}

static void pause_retry(void) {
    struct timespec delay = {0, 10000000};
    nanosleep(&delay, NULL);
}

static void cleanup(void) {
    if (server > 0) {
        kill(server, SIGKILL);
        int status;
        for (int i = 0; i < 50; ++i) {
            if (waitpid(server, &status, WNOHANG) == server) {
                fprintf(stderr, "K03_CONFIG cleanup pid=%d status=%d\n", server, status);
                return;
            }
            pause_retry();
        }
        fprintf(stderr, "K03_CONFIG cleanup pending pid=%d\n", server);
    }
}

// Only a refused connection counts as evidence that the service is down.
static int dial(void) {
    int fd = socket(AF_INET, SOCK_STREAM, 0);
    check(fd >= 0, "socket");
    struct sockaddr_in dest = {.sin_family = AF_INET, .sin_port = htons(17701),
                               .sin_addr.s_addr = htonl(INADDR_LOOPBACK)};
    if (connect(fd, (struct sockaddr *)&dest, sizeof(dest)) == 0) return fd;
    check(errno == ECONNREFUSED, "connect");
    close(fd);
    return -1;
}

static void offline(void) {
    check(dial() == -1, "endpoint still open");
    printf("K03_CONFIG GET %s refused ms=%ld\n", DESKTOP, elapsed());
}

static void request(const char *path, const char *set, int expected, const char *needle) {
    const char *method = set ? "PUT" : "GET";
    char data[128] = "", buf[4096];
    if (set) snprintf(data, sizeof(data), "{\"value\":{\"dock_position\":\"%s\"}}", set);
    // Match the installed client, including PUT without a Content-Type header.
    int n = snprintf(buf, sizeof(buf),
        "%s %s HTTP/1.1\r\nHost: 127.0.0.1:17701\r\nConnection: close\r\n"
        "Content-Length: %zu\r\n\r\n%s", method, path, strlen(data), data);
    check(n > 0 && (size_t)n < sizeof(buf), "request size");
    int fd = dial();
    check(fd >= 0, "service offline");
    for (int i = 0; i < n;) {
        ssize_t sent = write(fd, buf + i, n - i);
        check(sent > 0, "send");
        i += sent;
    }
    size_t len = 0;
    for (;;) {
        check(len < sizeof(buf) - 1, "reply size");
        ssize_t got = read(fd, buf + len, sizeof(buf) - 1 - len);
        check(got >= 0, "receive");
        if (!got) break;
        len += got;
    }
    close(fd);
    buf[len] = 0;
    int status = 0;
    char *body = strstr(buf, "\r\n\r\n");
    check(body && sscanf(buf, "HTTP/1.%*d %d", &status) == 1, "HTTP reply");
    body += 4;
    printf("K03_CONFIG pid=%d %s %s set=%s status=%d body=%s\n",
           server, method, path, set ? set : "-", status, body);
    check(status == expected && strstr(body, needle), "HTTP result");
    if (expected == 200 && set)
        check(strstr(body, "\"backup_ok\":true") != NULL, "backup result");
}

static pid_t launch(void) {
    server = fork();
    if (!server) {
        execl("/bin/sh", "sh", "-ec", ". /opt/autoos-gnu/env.sh; exec " SERVER, (char *)NULL);
        _exit(127);
    }
    check(server > 0, "spawn");
    printf("K03_CONFIG launch pid=%d ms=%ld\n", server, elapsed());
    long limit = elapsed() + 2500;
    for (;;) {
        int status;
        pid_t got = waitpid(server, &status, WNOHANG);
        if (got == server) {
            fprintf(stderr, "K03_CONFIG exited pid=%d status=%d\n", server, status);
            server = 0;
            check(0, "early exit");
        }
        check(got == 0 && elapsed() < limit, "readiness");
        int fd = dial();
        if (fd >= 0) {
            close(fd);
            break;
        }
        pause_retry();
    }
    request("/api/health", NULL, 200, "{\"ok\":true}");
    return server;
}

static void stop(void) {
    check(kill(server, SIGTERM) == 0, "SIGTERM");
    for (;;) {
        int status;
        pid_t got = waitpid(server, &status, WNOHANG);
        check(got >= 0, "waitpid");
        if (got) {
            server = 0;
            printf("K03_CONFIG reaped pid=%d status=%d ms=%ld\n", got, status, elapsed());
            check(WIFSIGNALED(status) && WTERMSIG(status) == SIGTERM, "exit status");
            break;
        }
        pause_retry();
    }
    offline();
}

static void disk(const char *path, const char *value, char *out) {
    FILE *f = fopen(path, "rb");
    check(f != NULL, "open config");
    size_t n = fread(out, 1, 1023, f);
    check(feof(f) && !ferror(f) && n && !memchr(out, 0, n), "read config");
    fclose(f);
    out[n] = 0;
    printf("K03_CONFIG file=%s bytes=%zu\n%s\n", path, n, out);
    check(strstr(out, "dock_position") && strstr(out, value), "disk value");
}

int main(void) {
    if (clock_gettime(CLOCK_MONOTONIC, &start)) return 1;
    setvbuf(stdout, NULL, _IONBF, 0);
    struct sigaction sa = {.sa_handler = alarm_handler};
    sigemptyset(&sa.sa_mask);
    check(!sigaction(SIGALRM, &sa, NULL) && signal(SIGPIPE, SIG_IGN) != SIG_ERR, "signals");
    alarm(8);
    check(!atexit(cleanup), "cleanup");
    offline();
    pid_t first = launch();
    request(DESKTOP, NULL, 200, "\"default\":true");
    check(access(CONFIG, F_OK) == -1 && errno == ENOENT, "fresh root");
    request(DESKTOP, "top", 200, "\"ok\":true");
    request(DESKTOP, NULL, 200, "\"value\":{\"dock_position\":\"top\"}");
    char saved[1024], current[1024];
    disk(CONFIG, "\"top\"", saved);
    request(DESKTOP, "left", 400, "invalid value for `dock_position`");
    disk(CONFIG, "\"top\"", current);
    check(!strcmp(current, saved), "rejected PUT changed bytes");
    stop();
    check(launch() != first, "new PID");
    request(DESKTOP, NULL, 200, "\"value\":{\"dock_position\":\"top\"}");
    request(DESKTOP, "bottom", 200, "\"ok\":true");
    request(DESKTOP, NULL, 200, "\"value\":{\"dock_position\":\"bottom\"}");
    disk(CONFIG, "\"bottom\"", current);
    disk(CONFIG ".bak", "\"top\"", current);
    check(!strcmp(current, saved), "backup bytes");
    stop();
    printf("K03_CONFIG PASS ms=%ld\n", elapsed());
    return 0;
}
