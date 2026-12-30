/* PLAN-156. The negative DSO uses exactly the same exported ABI. */
#include <stdint.h>

#ifdef BAD_TLS
#define LOCAL
#else
#define LOCAL _Thread_local
#endif

static LOCAL volatile int slot = 31;
static LOCAL volatile int empty;
static volatile unsigned constructors;
static volatile uint32_t multiplier = 33;
static volatile unsigned char padding[4097];

__attribute__((constructor)) static void initialize(void) {
    ++constructors;
}

volatile int *probe_slot(void) { return &slot; }
volatile int *probe_empty(void) { return &empty; }
unsigned probe_constructors(void) { return constructors; }

uint32_t probe_fold(const char *token) {
    uint32_t result = 156;
    for (; *token; token++) result = result * multiplier + (unsigned char)*token;
    return result;
}

unsigned probe_bss(void) {
    unsigned result = 0;
    for (unsigned i = 0; i < sizeof padding; i++) result |= padding[i];
    return result;
}
