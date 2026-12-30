/* PLAN-156, V-02..07. One direct GNU PIE exec per case. */
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include <elf.h>
#include <errno.h>
#include <fcntl.h>
#include <link.h>
#include <linux/futex.h>
#include <pthread.h>
#include <sched.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/auxv.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

extern int ipc(const char *, const char *);
extern unsigned probe_constructors(void), probe_bss(void);
extern uint32_t probe_fold(const char *);
extern volatile int *probe_slot(void), *probe_empty(void);
extern char _start[];
const char *probe_mode;
static int on_linux;
#define GOOD "/run/os153/"
#define BAD  "/run/os153/bad/"
#define GNU_LIB "/nix/store/y8g2m8zha8fdwd6klf3jngqndf9nv9j2-glibc-2.42-100/lib/"
#define PRIVATE_DSO "lib/libos156probe.so.1"

static void log_line(int fd, const char *fmt, ...) __attribute__((format(printf, 2, 3)));
static void log_line(int fd, const char *fmt, ...) {
    char buf[512];
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(buf, sizeof buf, fmt, ap);
    va_end(ap);
    if (n < 0 || (size_t)n >= sizeof buf || write(fd, buf, n) != n) _exit(125);
}

#define REQUIRE(expr) do { if (!(expr)) { \
    log_line(2, "elf.c line=%d errno=%d expected=%s\n", __LINE__, errno, #expr); \
    _exit(124); \
} } while (0)
#define LINE(...) log_line(1, __VA_ARGS__)

static void tick(void) {
    struct timespec pause = {0, 2000000};
    REQUIRE(syscall(SYS_nanosleep, &pause, NULL) == 0);
}

/* Only Aunix supplies procfs. A read of another thread's syscall may race its
 * context switch, so the observer repeats while the gate still holds. */
static void read_proc(const char *path, char *buf, size_t cap) {
    int fd = open(path, O_RDONLY);
    REQUIRE(fd >= 0);
    size_t off = 0;
    for (;;) {
        REQUIRE(off + 1 < cap);
        ssize_t n = read(fd, buf + off, cap - 1 - off);
        REQUIRE(n >= 0);
        if (!n) break;
        off += n;
    }
    buf[off] = 0;
    REQUIRE(close(fd) == 0);
}

static void pass(int fd, char value) {
    REQUIRE(write(fd, &value, 1) == 1);
}
static void take(int fd, char value) {
    char got;
    REQUIRE(read(fd, &got, 1) == 1 && got == value);
}

/* V-02. Bind the actual function addresses to the executable PT_LOADs and on
 * Aunix to the mapped file paths. Include the kernel's vDSO separately. */
enum { APP, LIB, LIBC, LOADER, VDSO, OBJECTS };
struct image {
    const char *name;
    unsigned long base, phdr, count, entry, lo, hi, pc, map_lo, map_hi;
};
static struct image images[OBJECTS];
static volatile int app_data = 19;
static volatile unsigned char app_bss[4097];

static int examine(struct dl_phdr_info *info, size_t bytes, void *arg) {
    (void)bytes;
    int bad = *(const int *)arg;
    const char *name = info->dlpi_name;
    int id;
    if (!*name) {
        id = APP;
        name = bad ? BAD "bin/probe" : GOOD "bin/probe";
    } else if (!strcmp(name, bad ? BAD PRIVATE_DSO : GOOD PRIVATE_DSO)) id = LIB;
    else if (!strcmp(name, GNU_LIB "libc.so.6")) id = LIBC;
    else if (!strcmp(name, GNU_LIB "ld-linux-aarch64.so.1")) id = LOADER;
    else if (!strcmp(name, "linux-vdso.so.1")) id = VDSO;
    else {
        log_line(2, "unexpected DSO %s\n", name);
        _exit(123);
    }
    struct image *im = &images[id];
    REQUIRE(!im->name);
    im->name = name;
    im->base = info->dlpi_addr;
    im->phdr = (unsigned long)info->dlpi_phdr;
    im->count = info->dlpi_phnum;
    const Elf64_Ehdr *eh = (const Elf64_Ehdr *)im->base;
    REQUIRE(eh->e_type == ET_DYN && eh->e_machine == EM_AARCH64);
    REQUIRE(eh->e_phoff + im->base == im->phdr && eh->e_phnum == im->count);
    im->entry = eh->e_entry;
    if (id == APP) im->pc = (unsigned long)_start;
    if (id == LIB) im->pc = (unsigned long)probe_fold;
    if (id == LIBC) im->pc = (unsigned long)getpid;
    if (id == LOADER) im->pc = im->base + im->entry;
    for (size_t i = 0; i < im->count; ++i) {
        const Elf64_Phdr *p = &info->dlpi_phdr[i];
        if (p->p_type != PT_LOAD) continue;
        REQUIRE(p->p_filesz <= p->p_memsz && p->p_align &&
                (p->p_vaddr % p->p_align) == (p->p_offset % p->p_align));
        if (!(p->p_flags & PF_X)) continue;
        unsigned long lo = im->base + p->p_vaddr, hi = lo + p->p_memsz;
        if (id == VDSO) im->pc = lo;
        if (lo <= im->pc && im->pc < hi) {
            im->lo = lo;
            im->hi = hi;
        }
    }
    REQUIRE(im->lo && im->hi);
    return 0;
}

static void inspect_images(int bad) {
    REQUIRE(dl_iterate_phdr(examine, &bad) == 0);
    for (int i = 0; i < VDSO; i++) REQUIRE(images[i].name);
    REQUIRE(images[VDSO].base == getauxval(AT_SYSINFO_EHDR));
    if (!on_linux) return;
    char maps[16384];
    read_proc("/proc/self/maps", maps, sizeof maps);
    for (char *row = strtok(maps, "\n"); row; row = strtok(NULL, "\n")) {
        unsigned long lo, hi;
        char perms[5], path[180];
        if (sscanf(row, "%lx-%lx %4s %*s %*s %*s %179s", &lo, &hi, perms, path) != 4 ||
            perms[2] != 'x') continue;
        for (int i = 0; i < OBJECTS; i++) {
            struct image *im = &images[i];
            if (!im->name || im->pc < lo || im->pc >= hi) continue;
            REQUIRE(!strcmp(path, i == VDSO ? "[vdso]" : im->name));
            REQUIRE(!im->map_hi);
            im->map_lo = lo;
            im->map_hi = hi;
        }
    }
    for (int i = 0; i < OBJECTS; i++) REQUIRE(images[i].map_hi);
}

static void load(char **argv, char **envp) {
    inspect_images(0);
    if (on_linux) {
        pass(8, 'M');
        take(9, 'K');  /* parent has inspected /proc/<child>/maps */
    }
    for (int i = 0; i < OBJECTS; i++) {
        const struct image *im = &images[i];
        if (!im->name) continue;
        LINE("object %s %lu %lu %lu %lu %lu %lu %lu %lu %lu\n", im->name,
             im->base, im->phdr, im->count, im->entry, im->lo, im->hi,
             im->pc, im->map_lo, im->map_hi);
    }
    REQUIRE(getenv("OS156") && !strcmp(getenv("OS156"), argv[2]));
    while (*envp) envp++;
    const Elf64_auxv_t *av = (const Elf64_auxv_t *)(envp + 1);
    size_t n = 0;
    while (n < 64 && av[n].a_type != AT_NULL) n++;
    REQUIRE(n < 64 && av[n].a_un.a_val == 0);
    unsigned long sp = (unsigned long)argv - sizeof(void *);
    const char *execfn = (const char *)getauxval(AT_EXECFN);
    REQUIRE(execfn && !strcmp(execfn, argv[0]));
    const volatile unsigned char *random = (const void *)getauxval(AT_RANDOM);
    REQUIRE(random);
    /* Read all 16 bytes without exposing their contents in the transcript. */
    unsigned nread = 0;
    for (; nread < 16; nread++) (void)random[nread];
    LINE("aux %lu %s %lu %lu %lu %lu %lu %lu %lu %u %lu %lu %lu %zu\n", sp, execfn,
         getauxval(AT_BASE), getauxval(AT_ENTRY), getauxval(AT_PHDR),
         getauxval(AT_PHENT), getauxval(AT_PHNUM), getauxval(AT_PAGESZ),
         (unsigned long)random, nread, getauxval(AT_HWCAP), getauxval(AT_HWCAP2),
         getauxval(AT_SYSINFO_EHDR), n);
    const int keys[] = {AT_UID, AT_EUID, AT_GID, AT_EGID};
    unsigned ids[] = {getuid(), geteuid(), getgid(), getegid()};
    for (int i = 0; i < 4; i++) {
        errno = 0;
        REQUIRE(getauxval(keys[i]) == ids[i] && !errno);
    }
    unsigned zero = 0;
    for (size_t i = 0; i < sizeof app_bss; i++) zero |= app_bss[i];
    LINE("data %s %u %u %u %u %d %u %u %u %u\n", getenv("OS156"),
         ids[0], ids[1], ids[2], ids[3], app_data, zero, probe_constructors(),
         probe_bss(), probe_fold(argv[2]));
}

/* V-03. The same barriers order access to the deliberately shared bad DSO.
 * Capture integer addresses and values while all three threads still live. */
static _Thread_local volatile int local = 17, local_zero;
struct snapshot {
    unsigned long tp, addr[4];
    int value[4];
};
static struct slot {
    int pid, tid;
    struct snapshot before, written, after;
} slots[3];
static pthread_barrier_t gate;

static void barrier(void) {
    int rc = pthread_barrier_wait(&gate);
    REQUIRE(rc == 0 || rc == PTHREAD_BARRIER_SERIAL_THREAD);
}

static void sample(struct snapshot *s) {
    volatile int *p[4] = {&local, &local_zero, probe_slot(), probe_empty()};
    __asm__ volatile("mrs %0, tpidr_el0" : "=r"(s->tp) :: "memory");
    for (int i = 0; i < 4; i++) {
        s->addr[i] = (unsigned long)p[i];
        s->value[i] = *p[i];
    }
}

static void *tls_worker(void *arg) {
    int me = (int)(uintptr_t)arg;
    struct slot *s = &slots[me];
    s->pid = getpid();
    s->tid = gettid();
    sample(&s->before);
    barrier();
    for (int i = 0; i < 3; i++) {
        if (me == i) {
            local = 100 + me;
            local_zero = 200 + me;
            *probe_slot() = 300 + me;
            *probe_empty() = 400 + me;
            sample(&s->written);
        }
        barrier();
    }
    tick();
    sample(&s->after);
    barrier();
    return NULL;
}

static void print_snapshot(const char *stage, const struct snapshot *s) {
    LINE("%s %lu %lu %lu %lu %lu %d %d %d %d\n", stage, s->tp,
         s->addr[0], s->addr[1], s->addr[2], s->addr[3],
         s->value[0], s->value[1], s->value[2], s->value[3]);
}

static void tls(int bad) {
    inspect_images(bad);
    LINE("source %s %s %u\n", images[APP].name, images[LIB].name, probe_constructors());
    pthread_t workers[2];
    REQUIRE(!pthread_barrier_init(&gate, NULL, 3));
    REQUIRE(!pthread_create(&workers[0], NULL, tls_worker, (void *)1));
    REQUIRE(!pthread_create(&workers[1], NULL, tls_worker, (void *)2));
    tls_worker(NULL);
    REQUIRE(!pthread_join(workers[0], NULL));
    REQUIRE(!pthread_join(workers[1], NULL));
    REQUIRE(!pthread_barrier_destroy(&gate));
    for (int i = 0; i < 3; i++) {
        struct slot *s = &slots[i];
        LINE("thread %d %d %d\n", i, s->pid, s->tid);
        print_snapshot("before", &s->before);
        print_snapshot("written", &s->written);
        print_snapshot("after", &s->after);
    }
}

/* Guest Linux evidence that the waiter is asleep in the *target* syscall.
 * zCore has no procfs. Its checker uses the corresponding kernel queue events.
 * A delay there only orders the contenders, it is never a proof of waiting. */
struct observation { long nr; unsigned long addr, op, value, mask; };

static void observe(struct observation *out, pid_t tid, unsigned long addr,
                    int command, unsigned value) {
    if (!on_linux) {
        tick();
        return;
    }
    char call_path[96], state_path[96], buf[8192];
    snprintf(call_path, sizeof call_path, "/proc/self/task/%d/syscall", tid);
    snprintf(state_path, sizeof state_path, "/proc/self/task/%d/status", tid);
    for (int tries = 0; tries < 500; ++tries) {
        read_proc(call_path, buf, sizeof buf);
        if (sscanf(buf, "%ld %lx %lx %lx %*s %*s %lx", &out->nr, &out->addr,
                   &out->op, &out->value, &out->mask) == 5 &&
            out->nr == SYS_futex && out->value == value &&
            (addr ? out->addr == addr && out->op == (unsigned long)command
                  : (out->op & FUTEX_CMD_MASK) == FUTEX_WAIT_BITSET)) {
            read_proc(state_path, buf, sizeof buf);
            if (strstr(buf, "\nState:\tS ")) return;
        }
        tick();
    }
    REQUIRE(0 && "futex waiter not observed");
}

static void print_observation(pid_t tid, const struct observation *obs) {
    if (on_linux)
        LINE("asleep %d %ld %lu %lu %lu %lu\n", tid, obs->nr,
             obs->addr, obs->op, obs->value, obs->mask & 0xffffffffUL);
}

/* V-04. Worker 2 is the only thread able to release worker 1 for the first
 * join. It then waits for the main thread to acknowledge that join. */
static int release_first[2], inspect_join[2], post_join[2];
static struct observation blocked_join;
static pid_t leader, survivor;

static int invalid_child(void *arg) {
    (void)arg;
    _exit(122);
}

static void *join_worker(void *arg) {
    int i = (int)(uintptr_t)arg;
    slots[i].pid = getpid();
    slots[i].tid = gettid();
    barrier();
    if (i == 1) {
        take(release_first[0], 'R');
    } else {
        take(inspect_join[0], 'I');
        observe(&blocked_join, leader, 0, 0, slots[1].tid);
        pass(release_first[1], 'R');
        take(post_join[0], 'J');
        survivor = gettid();
    }
    return (void *)(uintptr_t)(1000 + i);
}

static void threads(void) {
    static _Alignas(16) unsigned char stack[65536];
    int rc = clone(invalid_child, stack + sizeof stack, CLONE_THREAD | CLONE_VM, NULL);
    int error = errno;
    REQUIRE(rc == -1 && error == EINVAL);
    leader = gettid();
    pthread_t one, two;
    REQUIRE(pipe(release_first) == 0 && pipe(inspect_join) == 0 && pipe(post_join) == 0);
    REQUIRE(!pthread_barrier_init(&gate, NULL, 3));
    REQUIRE(!pthread_create(&one, NULL, join_worker, (void *)1));
    REQUIRE(!pthread_create(&two, NULL, join_worker, (void *)2));
    barrier();
    void *a, *b;
    int busy = pthread_tryjoin_np(one, &a);
    REQUIRE(busy == EBUSY);
    pass(inspect_join[1], 'I');
    REQUIRE(!pthread_join(one, &a));
    pass(post_join[1], 'J');
    REQUIRE(!pthread_join(two, &b));
    REQUIRE(!pthread_barrier_destroy(&gate));
    LINE("workers %d %d %d %d %d %d %d %d\n", rc, error, leader,
         slots[1].pid, slots[1].tid, slots[2].pid, slots[2].tid, busy);
    print_observation(leader, &blocked_join);
    LINE("joined %lu %d %lu\n", (unsigned long)a, survivor, (unsigned long)b);
}

/* V-05. The word never changes. A successful wait must be accounted for by
 * a wake, not by detecting an intervening store. */
static uint32_t word = 29;
static int waiting_tid, wait_result;

static int fut(int op, unsigned val, const struct timespec *time, unsigned mask) {
    long rc = syscall(SYS_futex, &word, op | FUTEX_PRIVATE_FLAG, val, time, NULL, mask);
    return rc == -1 ? -errno : (int)rc;
}

static void *waiter(void *arg) {
    waiting_tid = gettid();
    barrier();
    wait_result = fut((int)(uintptr_t)arg, word, NULL, 1);
    return NULL;
}

static void wake_test(int op) {
    const int bit = op == FUTEX_WAIT_BITSET;
    int wake = bit ? FUTEX_WAKE_BITSET : FUTEX_WAKE;
    pthread_t worker;
    struct observation asleep = {0};
    REQUIRE(!pthread_barrier_init(&gate, NULL, 2));
    REQUIRE(!pthread_create(&worker, NULL, waiter, (void *)(uintptr_t)op));
    barrier();
    observe(&asleep, waiting_tid, (unsigned long)&word, op | FUTEX_PRIVATE_FLAG, word);
    print_observation(waiting_tid, &asleep);
    if (bit) {
        int ignored = fut(wake, 1, NULL, 2);
        LINE("mismatch 2 %d\n", ignored);
        REQUIRE(ignored == 0);
    }
    int woke = fut(wake, 1, NULL, 1);
    for (int i = 0; !bit && !woke && i < 100; i++) {
        tick();
        woke = fut(wake, 1, NULL, 1);
    }
    REQUIRE(woke == 1);
    REQUIRE(!pthread_join(worker, NULL));
    REQUIRE(!pthread_barrier_destroy(&gate));
    LINE("wake %d %d %lu %u %d %d %d\n", op, waiting_tid, (unsigned long)&word,
         word, woke, wait_result, fut(wake, 1, NULL, 1));
}

static long now_ns(void) {
    struct timespec t;
    REQUIRE(!clock_gettime(CLOCK_MONOTONIC, &t));
    return t.tv_sec * 1000000000L + t.tv_nsec;
}

static void timeout_test(int op) {
    long start = now_ns(), deadline = start + 5000000L;
    long arg = op == FUTEX_WAIT ? deadline - start : deadline;
    struct timespec ts = {arg / 1000000000L, arg % 1000000000L};
    int result = fut(op, word, &ts, 1);
    long end = now_ns();
    LINE("timeout %d %ld %ld %ld %ld %d %d\n", op, start, arg, deadline,
         end, result, fut(FUTEX_WAKE, 1, NULL, 0));
}

static void futex(void) {
    wake_test(FUTEX_WAIT);
    wake_test(FUTEX_WAIT_BITSET);
    int wrong = fut(FUTEX_WAIT, word + 1, NULL, 0);
    int mask = fut(FUTEX_WAIT_BITSET, word, NULL, 0);
    LINE("errors %d %d %d\n", wrong, mask, fut(FUTEX_WAKE_BITSET, 1, NULL, 0));
    timeout_test(FUTEX_WAIT);
    timeout_test(FUTEX_WAIT_BITSET);
}

/* V-06. Encode syscall errors as negative errno and report the unmodified
 * status independently of the decoded signal. */
static int collect(pid_t child, int opts, int *status) {
    int got = wait4(child, status, opts, NULL);
    return got == -1 ? -errno : got;
}

static pid_t spawn(void) {
    pid_t child = fork();
    REQUIRE(child >= 0);
    return child;
}

static void children(void) {
    int start[2], status = -1;
    REQUIRE(!pipe(start));
    pid_t child = spawn();
    if (!child) {
        take(start[0], '7');
        _exit(7);
    }
    int pending = collect(child, WNOHANG, &status);
    int any = collect(-1, WNOHANG, &status);
    pass(start[1], '7');
    int got = collect(child, 0, &status);
    int twice = collect(child, 0, NULL);
    int none = collect(-1, WNOHANG, NULL);
    LINE("wait %d %d %d %d %d %d %d\n", child, pending, any, got, status, twice, none);
    child = spawn();
    if (!child) {
        __asm__ volatile(".inst 0x00000000");
        _exit(121);
    }
    got = collect(child, 0, &status);
    LINE("udf %d %d %d %d %d\n", child, got, status, WTERMSIG(status), !!WCOREDUMP(status));
    pid_t first = spawn();
    if (!first) {
        pass(start[1], 'A');
        _exit(3);
    }
    take(start[0], 'A');
    if (on_linux) {
        char path[96], buf[8192];
        snprintf(path, sizeof path, "/proc/%d/status", first);
        for (int tries = 0; ; tries++) {
            read_proc(path, buf, sizeof buf);
            if (strstr(buf, "\nState:\tZ ")) break;
            REQUIRE(tries < 500);
            tick();
        }
    } else tick(); /* checker also requires first EXIT before second EXIT */
    pid_t second = spawn();
    if (!second) _exit(5);
    int sa = -1, sb = -1;
    int b = collect(second, 0, &sb);
    int a = collect(first, 0, &sa);
    LINE("reverse %d %d %d %d %d %d %d\n", first, second, b, sb, a, sa,
         collect(-1, WNOHANG, NULL));
}

/* V-07. Keep the middle process and its child independently gated so that
 * wait4 cannot accidentally succeed before the child is reparented. */
static void adopt(void) {
    int before = -1, enabled = -1, parent_gate[2], child_gate[2], report[2];
    REQUIRE(!prctl(PR_GET_CHILD_SUBREAPER, &before, 0L, 0L, 0L));
    REQUIRE(!prctl(PR_SET_CHILD_SUBREAPER, 1L, 0L, 0L, 0L));
    REQUIRE(!prctl(PR_GET_CHILD_SUBREAPER, &enabled, 0L, 0L, 0L));
    REQUIRE(!pipe(parent_gate) && !pipe(child_gate) && !pipe(report));
    pid_t pair[2];
    pid_t middle = spawn();
    if (!middle) {
        pid_t leaf = spawn();
        if (!leaf) {
            for (int phase = 0; phase < 2; ++phase) {
                if (phase) take(child_gate[0], 'C');
                pair[0] = getpid();
                pair[1] = getppid();
                REQUIRE(write(report[1], pair, sizeof pair) == (ssize_t)sizeof pair);
            }
            _exit(9);
        }
        take(parent_gate[0], 'P');
        _exit(0);
    }
    REQUIRE(read(report[0], pair, sizeof pair) == (ssize_t)sizeof pair);
    int leaf = pair[0], old_parent = pair[1];
    int early = collect(leaf, WNOHANG, NULL);
    pass(parent_gate[1], 'P');
    int sm = -1, sl = -1;
    int m = collect(middle, 0, &sm);
    pass(child_gate[1], 'C');
    REQUIRE(read(report[0], pair, sizeof pair) == (ssize_t)sizeof pair);
    int l = collect(leaf, 0, &sl);
    LINE("adopt %d %d %d %d %d %d %d %d %d %d %d %d %d\n", before, enabled,
         middle, leaf, old_parent, early, m, sm, pair[0], pair[1], l, sl,
         collect(-1, WNOHANG, NULL));
}

int main(int argc, char **argv, char **envp) {
    REQUIRE(argc == 4);
    const char *name = argv[1], *token = argv[2];
    probe_mode = argv[3];
    on_linux = !strcmp(probe_mode, "linux");
    REQUIRE(on_linux || !strcmp(probe_mode, "zcore"));
    REQUIRE(strlen(token) == 32 && strspn(token, "0123456789abcdef") == 32);
    int bad = !strcmp(name, "badtls");
    REQUIRE(!strcmp(argv[0], bad ? BAD "bin/probe" : GOOD "bin/probe"));
    if (strcmp(name, "load") && strcmp(name, "tls") && !bad && strcmp(name, "threads") &&
        strcmp(name, "futex") && strcmp(name, "wait") && strcmp(name, "adopt"))
        return ipc(name, token);
    LINE("case %s %s %d %s\n", name, token, getpid(), probe_mode);
    if (!strcmp(name, "load")) load(argv, envp);
    else if (!strcmp(name, "tls") || bad) tls(bad);
    else if (!strcmp(name, "threads")) threads();
    else if (!strcmp(name, "futex")) futex();
    else if (!strcmp(name, "wait")) children();
    else adopt();
    return 0;
}
