//! Used only by refresh_aux.sh on a new private SFS copy.
use rcore_fs::vfs::{FileSystem, FileType, FsError, INode};
use rcore_fs_sfs::SimpleFileSystem;
use std::collections::{BTreeMap, BTreeSet};
use std::fs::{self, OpenOptions};
use std::sync::{Arc, Mutex};

type Node = Arc<dyn INode>;
type Updates = BTreeMap<String, Vec<u8>>;

fn open(path: &str, write: bool) -> Arc<SimpleFileSystem> {
    let file = OpenOptions::new().read(true).write(write).open(path).unwrap();
    SimpleFileSystem::open(Arc::new(Mutex::new(file))).unwrap()
}

// All other directory entries, inode identities and file contents must match.
// Comparing chunks also keeps memory usage independent of the GUI ELF sizes.
fn compare(src: &Node, dst: &Node, path: &str, files: &Updates) -> usize {
    let a = src.metadata().unwrap();
    let b = dst.metadata().unwrap();
    assert_eq!(a.type_, b.type_, "{path}");
    assert_eq!(a.inode, b.inode, "{path}");
    if a.type_ == FileType::Dir {
        let names = |dir: &Node| -> BTreeSet<String> {
            dir.list().unwrap().into_iter().filter(|s| s != "." && s != "..").collect()
        };
        let mut expected = names(src);
        let mut actual = names(dst);
        if path == "/bin" {
            for name in files.keys() {
                expected.remove(name);
                assert!(actual.remove(name));
            }
        }
        assert_eq!(expected, actual, "{path}");
        return expected.into_iter().map(|name| {
            compare(&src.find(&name).unwrap(), &dst.find(&name).unwrap(),
                    &format!("{path}/{name}"), files)
        }).sum();
    }
    assert_eq!(a.size, b.size, "{path}");
    let mut x = [0; 16384];
    let mut y = [0; 16384];
    for offset in (0..a.size).step_by(x.len()) {
        let len = x.len().min(a.size - offset);
        assert_eq!(src.read_at(offset, &mut x[..len]).unwrap(), len);
        assert_eq!(dst.read_at(offset, &mut y[..len]).unwrap(), len);
        assert!(x[..len] == y[..len], "unexpected change to {path}");
    }
    1
}

fn main() {
    let mut args = std::env::args().skip(1);
    let source = args.next().unwrap();
    let copy = args.next().unwrap();
    let mut files = Updates::new();
    for spec in args {
        let (name, file) = spec.split_once('=').unwrap();
        let bytes = fs::read(file).unwrap();
        assert!(bytes.starts_with(b"\x7fELF\x02\x01") && bytes.get(18..20) == Some(&[62, 0]),
                "expected x86_64 ELF for {name}");
        assert!(files.insert(name.to_owned(), bytes).is_none());
    }
    {
        let disk = open(&copy, true);
        let bin = disk.root_inode().find("bin").unwrap();
        for (name, bytes) in &files {
            let node = match bin.find(name) {
                Ok(node) => node,
                Err(FsError::EntryNotFound) => bin.create(name, FileType::File, 0o755).unwrap(),
                Err(err) => panic!("lookup /bin/{name}: {err}"),
            };
            let meta = node.metadata().unwrap();
            assert_eq!(meta.type_, FileType::File);
            assert_eq!(meta.nlinks, 1);
            node.resize(bytes.len()).unwrap();
            assert_eq!(node.write_at(0, bytes).unwrap(), bytes.len());
            node.sync_all().unwrap();
        }
        disk.sync().unwrap();
    }
    let original = open(&source, false).root_inode();
    let updated = open(&copy, false).root_inode();
    let bin = updated.find("bin").unwrap();
    for (name, bytes) in &files {
        let node = bin.find(name).unwrap();
        assert_eq!(node.metadata().unwrap().size, bytes.len());
        let mut readback = vec![0; bytes.len()];
        assert_eq!(node.read_at(0, &mut readback).unwrap(), bytes.len());
        assert!(&readback == bytes, "readback differs for /bin/{name}");
    }
    let unchanged = compare(&original, &updated, "", &files);
    println!("OS127_REFRESH_OK verified={} unchanged={unchanged}", files.len());
}
