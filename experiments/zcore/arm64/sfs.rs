// Use the exact rcore-fs libraries built for the pinned dev xtask.
use rcore_fs::vfs::FileSystem;
use rcore_fs_fuse::zip::{unzip_dir, zip_dir};
use rcore_fs_sfs::SimpleFileSystem;
use std::{env, fs::{File, OpenOptions}, path::Path, sync::{Arc, Mutex}};

fn main() {
    let args: Vec<_> = env::args_os().collect();
    assert_eq!(args.len(), 4);
    let disk = OpenOptions::new().create_new(true).read(true).write(true)
        .open(&args[2]).unwrap();
    // Same capacity and serializer as xtask/src/linux/image.rs::fuse.
    {
        let fs = SimpleFileSystem::create(Arc::new(Mutex::new(disk)), 1 << 30).unwrap();
        zip_dir(Path::new(&args[1]), fs.root_inode()).unwrap();
        fs.sync().unwrap();
    }
    let disk = File::open(&args[2]).unwrap();
    let fs = SimpleFileSystem::open(Arc::new(Mutex::new(disk))).unwrap();
    unzip_dir(Path::new(&args[3]), fs.root_inode()).unwrap();
}
