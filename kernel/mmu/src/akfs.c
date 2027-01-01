/* AutoKernel MMU: Persistent Hierarchical Filesystem (AKFS) backed by VirtIO-MMIO v2 Block. */
#include "akfs.h"
#include "virtio_blk.h"
#include "smp.h"
#include "uart.h"

#define AKFS_INODE_SECTORS ((AKFS_MAX_INODES * sizeof(akfs_inode_t)) / AK_BLK_SECTOR_SIZE)
#define AKFS_DEFAULT_ALLOC_SECTORS 16u /* 8 KiB contiguous allocation for newly created files */

static ak_spinlock_t g_akfs_lock = { 0u };
static uint32_t      g_fs_base_sector = 0u;
static int           g_fs_mounted = 0;
static akfs_super_t  g_sb;
static akfs_inode_t  g_inodes[AKFS_MAX_INODES];

volatile uint64_t g_akfs_writes = 0ULL;
volatile uint64_t g_akfs_creates = 0ULL;

static int s_eq(const char *a, const char *b)
{
    while (*a && *b) {
        if (*a++ != *b++) return 0;
    }
    return *a == *b;
}

static size_t s_len(const char *s)
{
    size_t n = 0;
    while (s[n]) ++n;
    return n;
}

static ak_status_t akfs_sync_metadata_locked(void)
{
    if (!g_fs_mounted) return AK_EINVAL;
    ak_status_t rc = virtio_blk_write_sector((uint64_t)g_fs_base_sector, &g_sb);
    if (rc != AK_OK) return rc;
    const uint8_t *raw = (const uint8_t *)(const void *)g_inodes;
    for (uint32_t i = 0; i < AKFS_INODE_SECTORS; ++i) {
        rc = virtio_blk_write_sector((uint64_t)g_fs_base_sector + 1u + i,
                                     raw + i * AK_BLK_SECTOR_SIZE);
        if (rc != AK_OK) return rc;
    }
    return virtio_blk_flush();
}

ak_status_t akfs_mount(uint32_t base_sector)
{
    ak_spin_lock(&g_akfs_lock);
    ak_status_t rc = virtio_blk_read_sector((uint64_t)base_sector, &g_sb);
    if (rc != AK_OK || g_sb.magic != AKFS_MAGIC || g_sb.max_inodes != AKFS_MAX_INODES) {
        g_fs_mounted = 0;
        ak_spin_unlock(&g_akfs_lock);
        return AK_EINVAL;
    }
    uint8_t *raw = (uint8_t *)(void *)g_inodes;
    for (uint32_t i = 0; i < AKFS_INODE_SECTORS; ++i) {
        rc = virtio_blk_read_sector((uint64_t)base_sector + 1u + i,
                                    raw + i * AK_BLK_SECTOR_SIZE);
        if (rc != AK_OK) {
            g_fs_mounted = 0;
            ak_spin_unlock(&g_akfs_lock);
            return rc;
        }
    }
    g_fs_base_sector = base_sector;
    g_fs_mounted = 1;
    uint32_t used = 0u;
    for (uint32_t i = 0; i < AKFS_MAX_INODES; ++i) {
        if (g_inodes[i].type != AKFS_TYPE_FREE) ++used;
    }
    ak_spin_unlock(&g_akfs_lock);

    uart_puts("[AKFS] Mounted persistent FS @ sec=");
    uart_put_u64(base_sector);
    uart_puts(" sectors="); uart_put_u64(g_sb.total_sectors);
    uart_puts(" inodes="); uart_put_u64(used);
    uart_puts("\n");
    return AK_OK;
}

int akfs_is_mounted(void)
{
    return g_fs_mounted;
}

int akfs_normalize_path(const char *cwd, const char *in_path, char *out, size_t out_sz)
{
    if (!in_path || !out || out_sz < 2u) return -1;
    char raw[96];
    size_t pos = 0u;
    if (in_path[0] != '/') {
        const char *base = (cwd && cwd[0] == '/') ? cwd : "/";
        for (size_t i = 0; base[i] && pos + 2u < sizeof(raw); ++i) {
            raw[pos++] = base[i];
        }
        if (pos == 0u || raw[pos - 1u] != '/') raw[pos++] = '/';
    }
    for (size_t i = 0; in_path[i] && pos + 1u < sizeof(raw); ++i) {
        raw[pos++] = in_path[i];
    }
    raw[pos] = '\0';

    /* Resolve '.' and '..' components into canonical absolute path */
    size_t olen = 0u;
    out[olen++] = '/';
    out[olen] = '\0';

    size_t i = 0u;
    while (raw[i]) {
        while (raw[i] == '/') ++i;
        if (!raw[i]) break;
        size_t start = i;
        while (raw[i] && raw[i] != '/') ++i;
        size_t clen = i - start;
        if (clen == 1u && raw[start] == '.') {
            continue;
        }
        if (clen == 2u && raw[start] == '.' && raw[start + 1u] == '.') {
            if (olen > 1u) {
                while (olen > 1u && out[olen - 1u] != '/') --olen;
                if (olen > 1u) --olen; /* drop trailing '/' */
                out[olen] = '\0';
            }
            continue;
        }
        if (olen > 1u) {
            if (olen + 1u >= out_sz) return -1;
            out[olen++] = '/';
        }
        if (olen + clen >= out_sz) return -1;
        for (size_t k = 0; k < clen; ++k) {
            out[olen++] = raw[start + k];
        }
        out[olen] = '\0';
    }
    return 0;
}

int akfs_lookup(const char *abs_path)
{
    if (!g_fs_mounted || !abs_path) return -1;
    ak_spin_lock(&g_akfs_lock);
    int found = -1;
    for (uint32_t i = 0; i < AKFS_MAX_INODES; ++i) {
        if (g_inodes[i].type != AKFS_TYPE_FREE && s_eq(g_inodes[i].path, abs_path)) {
            found = (int)i;
            break;
        }
    }
    ak_spin_unlock(&g_akfs_lock);
    return found;
}

int akfs_create_or_trunc(const char *abs_path, uint16_t mode, int trunc)
{
    if (!g_fs_mounted || !abs_path || s_len(abs_path) >= AKFS_PATH_MAX) return -1;
    ak_spin_lock(&g_akfs_lock);
    int idx = -1;
    for (uint32_t i = 0; i < AKFS_MAX_INODES; ++i) {
        if (g_inodes[i].type != AKFS_TYPE_FREE && s_eq(g_inodes[i].path, abs_path)) {
            idx = (int)i;
            break;
        }
    }
    if (idx >= 0) {
        if (g_inodes[idx].type != AKFS_TYPE_FILE) {
            ak_spin_unlock(&g_akfs_lock);
            return -1;
        }
        if (trunc) {
            g_inodes[idx].size = 0u;
            (void)akfs_sync_metadata_locked();
        }
        ak_spin_unlock(&g_akfs_lock);
        return idx;
    }

    int free_i = -1;
    for (uint32_t i = 0; i < AKFS_MAX_INODES; ++i) {
        if (g_inodes[i].type == AKFS_TYPE_FREE) {
            free_i = (int)i;
            break;
        }
    }
    if (free_i < 0 || g_sb.next_free_sector + AKFS_DEFAULT_ALLOC_SECTORS > g_sb.total_sectors) {
        ak_spin_unlock(&g_akfs_lock);
        return -1;
    }

    akfs_inode_t *in = &g_inodes[free_i];
    in->type = AKFS_TYPE_FILE;
    in->flags = 0u;
    in->mode = (uint16_t)(0100000u | (mode & 0777u));
    in->size = 0u;
    in->start_sector = g_sb.next_free_sector;
    in->cap_sectors = AKFS_DEFAULT_ALLOC_SECTORS;
    g_sb.next_free_sector += AKFS_DEFAULT_ALLOC_SECTORS;
    size_t plen = s_len(abs_path);
    for (size_t k = 0; k <= plen; ++k) in->path[k] = abs_path[k];

    ak_status_t rc = akfs_sync_metadata_locked();
    if (rc == AK_OK) {
        g_akfs_creates += 1ULL;
    }
    ak_spin_unlock(&g_akfs_lock);
    return (rc == AK_OK) ? free_i : -1;
}

ak_status_t akfs_unlink(const char *abs_path)
{
    if (!g_fs_mounted || !abs_path) return AK_EINVAL;
    ak_spin_lock(&g_akfs_lock);
    int idx = -1;
    for (uint32_t i = 0; i < AKFS_MAX_INODES; ++i) {
        if (g_inodes[i].type == AKFS_TYPE_FILE && s_eq(g_inodes[i].path, abs_path)) {
            idx = (int)i;
            break;
        }
    }
    if (idx < 0) {
        ak_spin_unlock(&g_akfs_lock);
        return AK_EINVAL;
    }
    g_inodes[idx].type = AKFS_TYPE_FREE;
    g_inodes[idx].size = 0u;
    g_inodes[idx].path[0] = '\0';
    ak_status_t rc = akfs_sync_metadata_locked();
    ak_spin_unlock(&g_akfs_lock);
    return rc;
}

ak_status_t akfs_stat(int ino, akfs_inode_t *out)
{
    if (!g_fs_mounted || ino < 0 || (uint32_t)ino >= AKFS_MAX_INODES || !out) return AK_EINVAL;
    ak_spin_lock(&g_akfs_lock);
    if (g_inodes[ino].type == AKFS_TYPE_FREE) {
        ak_spin_unlock(&g_akfs_lock);
        return AK_EINVAL;
    }
    *out = g_inodes[ino];
    ak_spin_unlock(&g_akfs_lock);
    return AK_OK;
}

int64_t akfs_read(int ino, uint32_t offset, void *buf, size_t len)
{
    if (!g_fs_mounted || ino < 0 || (uint32_t)ino >= AKFS_MAX_INODES || !buf) return -1;
    akfs_inode_t meta;
    if (akfs_stat(ino, &meta) != AK_OK || meta.type != AKFS_TYPE_FILE) return -1;
    if (offset >= meta.size || len == 0u) return 0;
    size_t avail = (size_t)(meta.size - offset);
    if (len > avail) len = avail;

    uint8_t sec[AK_BLK_SECTOR_SIZE];
    uint8_t *dst = (uint8_t *)buf;
    size_t done = 0u;
    while (done < len) {
        uint32_t cur_off = offset + (uint32_t)done;
        uint32_t rel_sec = cur_off / AK_BLK_SECTOR_SIZE;
        uint32_t in_sec  = cur_off % AK_BLK_SECTOR_SIZE;
        size_t chunk = AK_BLK_SECTOR_SIZE - in_sec;
        if (chunk > len - done) chunk = len - done;
        if (virtio_blk_read_sector((uint64_t)g_fs_base_sector + meta.start_sector + rel_sec, sec) != AK_OK) {
            return -1;
        }
        for (size_t k = 0; k < chunk; ++k) dst[done + k] = sec[in_sec + k];
        done += chunk;
    }
    return (int64_t)done;
}

int64_t akfs_write(int ino, uint32_t offset, const void *buf, size_t len)
{
    if (!g_fs_mounted || ino < 0 || (uint32_t)ino >= AKFS_MAX_INODES || !buf) return -1;
    ak_spin_lock(&g_akfs_lock);
    if (g_inodes[ino].type != AKFS_TYPE_FILE) {
        ak_spin_unlock(&g_akfs_lock);
        return -1;
    }
    uint32_t max_bytes = g_inodes[ino].cap_sectors * AK_BLK_SECTOR_SIZE;
    if (offset >= max_bytes) {
        ak_spin_unlock(&g_akfs_lock);
        return -1;
    }
    if (len > max_bytes - offset) len = max_bytes - offset;
    uint32_t start_sec = g_inodes[ino].start_sector;

    uint8_t sec[AK_BLK_SECTOR_SIZE];
    const uint8_t *src = (const uint8_t *)buf;
    size_t done = 0u;
    while (done < len) {
        uint32_t cur_off = offset + (uint32_t)done;
        uint32_t rel_sec = cur_off / AK_BLK_SECTOR_SIZE;
        uint32_t in_sec  = cur_off % AK_BLK_SECTOR_SIZE;
        size_t chunk = AK_BLK_SECTOR_SIZE - in_sec;
        if (chunk > len - done) chunk = len - done;
        uint64_t abs_sec = (uint64_t)g_fs_base_sector + start_sec + rel_sec;
        if (in_sec != 0u || chunk != AK_BLK_SECTOR_SIZE) {
            if (virtio_blk_read_sector(abs_sec, sec) != AK_OK) {
                ak_spin_unlock(&g_akfs_lock);
                return -1;
            }
        }
        for (size_t k = 0; k < chunk; ++k) sec[in_sec + k] = src[done + k];
        if (virtio_blk_write_sector(abs_sec, sec) != AK_OK) {
            ak_spin_unlock(&g_akfs_lock);
            return -1;
        }
        done += chunk;
    }
    if (offset + (uint32_t)done > g_inodes[ino].size) {
        g_inodes[ino].size = offset + (uint32_t)done;
    }
    (void)akfs_sync_metadata_locked();
    g_akfs_writes += 1ULL;
    ak_spin_unlock(&g_akfs_lock);
    return (int64_t)done;
}

int akfs_read_whole_file(const char *abs_path, uint8_t *buf, size_t cap, size_t *out_len)
{
    int ino = akfs_lookup(abs_path);
    if (ino < 0) return -1;
    akfs_inode_t st;
    if (akfs_stat(ino, &st) != AK_OK || st.type != AKFS_TYPE_FILE || st.size > cap) return -1;
    uint32_t full_secs = st.size / AK_BLK_SECTOR_SIZE;
    uint32_t tail_bytes = st.size % AK_BLK_SECTOR_SIZE;
    if (full_secs > 0u) {
        if (virtio_blk_read_sectors((uint64_t)g_fs_base_sector + st.start_sector, buf, full_secs) != AK_OK) {
            return -1;
        }
    }
    if (tail_bytes > 0u) {
        uint8_t tail_sec[AK_BLK_SECTOR_SIZE];
        if (virtio_blk_read_sector((uint64_t)g_fs_base_sector + st.start_sector + full_secs, tail_sec) != AK_OK) {
            return -1;
        }
        for (uint32_t k = 0; k < tail_bytes; ++k) {
            buf[(size_t)full_secs * AK_BLK_SECTOR_SIZE + k] = tail_sec[k];
        }
    }
    if (out_len) *out_len = st.size;
    return 0;
}

int akfs_next_child(const char *dir_path, uint32_t *cursor, char *name_out,
                    size_t name_cap, uint32_t *ino_out, uint8_t *type_out)
{
    if (!g_fs_mounted || !dir_path || !cursor || !name_out) return 0;
    size_t dlen = s_len(dir_path);
    int is_root = (dlen == 1u && dir_path[0] == '/');

    ak_spin_lock(&g_akfs_lock);
    while (*cursor < AKFS_MAX_INODES) {
        uint32_t i = (*cursor)++;
        if (g_inodes[i].type == AKFS_TYPE_FREE) continue;
        const char *p = g_inodes[i].path;
        if (s_eq(p, dir_path)) continue;

        const char *rest = NULL;
        if (is_root) {
            if (p[0] == '/' && p[1] != '\0') rest = p + 1;
        } else {
            size_t k = 0;
            while (k < dlen && p[k] == dir_path[k]) ++k;
            if (k == dlen && p[dlen] == '/' && p[dlen + 1u] != '\0') {
                rest = p + dlen + 1u;
            }
        }
        if (!rest) continue;

        /* Direct child only (no '/' inside rest) */
        int has_slash = 0;
        size_t rlen = 0u;
        while (rest[rlen]) {
            if (rest[rlen] == '/') { has_slash = 1; break; }
            ++rlen;
        }
        if (has_slash || rlen + 1u > name_cap) continue;

        for (size_t k = 0; k <= rlen; ++k) name_out[k] = rest[k];
        if (ino_out) *ino_out = i + 1u;
        if (type_out) *type_out = g_inodes[i].type;
        ak_spin_unlock(&g_akfs_lock);
        return 1;
    }
    ak_spin_unlock(&g_akfs_lock);
    return 0;
}
