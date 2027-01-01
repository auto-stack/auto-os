/* AutoKernel MMU: Persistent Hierarchical Filesystem (AKFS) over VirtIO-MMIO v2 Block. */
#ifndef AUTOKERNEL_MMU_AKFS_H
#define AUTOKERNEL_MMU_AKFS_H

#include <stdint.h>
#include <stddef.h>
#include "autokernel/ak_types.h"

#define AKFS_MAGIC       0x53464B41u /* "AKFS" */
#define AKFS_MAX_INODES  32u
#define AKFS_PATH_MAX    48u

#define AKFS_TYPE_FREE   0u
#define AKFS_TYPE_FILE   1u
#define AKFS_TYPE_DIR    2u

typedef struct {
    uint32_t magic;
    uint32_t version;
    uint32_t total_sectors;
    uint32_t max_inodes;
    uint32_t data_start_sector;
    uint32_t next_free_sector;
    uint32_t reserved[122];
} __attribute__((packed)) akfs_super_t;

_Static_assert(sizeof(akfs_super_t) == 512, "akfs_super_t must be 1 sector");

typedef struct {
    uint8_t  type;         /* AKFS_TYPE_* */
    uint8_t  flags;
    uint16_t mode;         /* POSIX mode bits */
    uint32_t size;         /* Current file byte length */
    uint32_t start_sector; /* Relative to AKFS base sector */
    uint32_t cap_sectors;  /* Allocated sector capacity */
    char     path[AKFS_PATH_MAX];
} __attribute__((packed)) akfs_inode_t;

_Static_assert(sizeof(akfs_inode_t) == 64, "akfs_inode_t must be 64 bytes");

ak_status_t akfs_mount(uint32_t base_sector);
int         akfs_is_mounted(void);

int         akfs_normalize_path(const char *cwd, const char *in_path, char *out, size_t out_sz);
int         akfs_lookup(const char *abs_path);
int         akfs_create_or_trunc(const char *abs_path, uint16_t mode, int trunc);
ak_status_t akfs_unlink(const char *abs_path);
ak_status_t akfs_stat(int ino, akfs_inode_t *out);
int64_t     akfs_read(int ino, uint32_t offset, void *buf, size_t len);
int64_t     akfs_write(int ino, uint32_t offset, const void *buf, size_t len);
int         akfs_read_whole_file(const char *abs_path, uint8_t *buf, size_t cap, size_t *out_len);

/* Enumerate direct child entries of `dir_path` starting at inode cursor `*cursor`. */
int         akfs_next_child(const char *dir_path, uint32_t *cursor, char *name_out,
                            size_t name_cap, uint32_t *ino_out, uint8_t *type_out);

extern volatile uint64_t g_akfs_writes;
extern volatile uint64_t g_akfs_creates;

#endif /* AUTOKERNEL_MMU_AKFS_H */
