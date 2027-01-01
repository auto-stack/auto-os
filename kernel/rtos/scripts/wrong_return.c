#include <stdint.h>

/* Link only into the host negative control. Preserve the real C side effects,
 * change only its return lane so the Auto -> C -> Auto result must differ. */
int32_t __real_port_observe(int32_t id, int32_t priority);

int32_t __wrap_port_observe(int32_t id, int32_t priority)
{
    return __real_port_observe(id, priority) + 1;
}
