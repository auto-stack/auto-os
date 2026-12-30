"""Explicit preparation. Publish only after readback."""
import argparse
import hashlib
import shutil
import subprocess as sp
import time
from pathlib import Path
from profile156 import (P, ARM, HERE, STORE, BASE, BUNDLE, PREFIX, G, SO, LOCK,
                        STATIC, ab, read, sha, write, require, tree, source, scope, fresh,
                        mutate, plain, ref, transform, load)

CC = '23jyj7s1b10awhkkilbfxsaq3g9i1gdi-gcc-wrapper-15.3.0'
LDWRAP = 's9niqs1smi2c86ydxiibhsjb3d0j2nfn-binutils-wrapper-2.46'
CORE = '3l7ygqcc6v0rbi9d4j1m6phi6sz86j98-coreutils-9.11'
GCC = 'xkiwzypbq8hx090nlmw5cj7fa67dmp15-gcc-15.3.0'
BIN = 'ac3ddg14dikmbbjcsdbc4jk7whpf01dk-binutils-2.46'
DEV = 'nszd9lbafzjxyzmn5gnbw528057as0h5-glibc-2.42-100-dev'


def call(*cmd):
    print('+', *cmd, flush=True)
    sp.run(cmd, check=True)


def compile_gnu(dest):
    out = fresh(dest/'gnu')
    path = ':'.join('/nix/store/'+x+'/bin' for x in (CC,LDWRAP,CORE))
    bwrap = ['bwrap','--unshare-all','--die-with-parent','--ro-bind',STORE,'/nix/store',
             '--dev','/dev','--proc','/proc','--tmpfs','/tmp','--ro-bind',HERE/'guest','/src',
             '--bind',out,'/out','--clearenv','--setenv','PATH',path,'--setenv','LC_ALL','C',
             '--setenv','NIX_DONT_SET_RPATH_aarch64_unknown_linux_gnu','1','--chdir','/out','/nix/store/'+CC+'/bin/gcc']
    call(*bwrap,'--version')
    opts = ['-std=gnu11','-g','-O0','-march=armv8-a','-Wall','-Wextra','-Werror',
            '-pthread','-Wl,--as-needed,--enable-new-dtags,-z,now','-Wl,-t','-v']
    for sub in ('','bad/'):
        lib = '/out/'+sub+'lib'
        (out/sub/'bin').mkdir(parents=True)
        (out/sub/'lib').mkdir()
        call(*bwrap,*opts,'-fPIC','-shared','-Wl,-soname,'+SO,'-Wl,-rpath,'+G,
             *(['-DBAD_TLS'] if sub else []),'/src/lib.c','-o',lib+'/'+SO)
        call(*bwrap,*opts,'-fPIE','-pie','-Wl,-rpath,'+PREFIX+sub+'lib:'+G,
             '/src/elf.c','/src/ipc.c','-L'+lib,'-l:'+SO,'-o','/out/'+sub+'bin/probe')
    for name in tree(out):
        call('readelf','-hW','-lW','-dW','-rW','-VW',out/name)
    data = (out/'bin/probe').read_bytes()
    for name in ('nointerp','wrongarch','nolib'):
        (out/'bin'/name).write_bytes(mutate(data,name))
    return out


def install(src, dest, mode=0o555):
    dest.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(plain(src),dest)
    dest.chmod(mode)


def payload(dest, old):
    require(old == ab.P and old.resolve(strict=True) == old, 'wrong A/B scope')
    lock = old/'batch02/manifest.json'
    require(sha(lock) == LOCK, 'baseline lock')
    prior = read(lock)
    sources = source()
    gnu = compile_gnu(dest)
    root = fresh(dest/'sfs-root')
    vdb = fresh(dest/'vdb')
    for name in ('tmp','dev'):
        (root/name).mkdir()
    files = {}
    for name,digest in BASE.items():
        lib = STORE / name.removeprefix('/nix/store/')
        raw = sp.check_output(['debugfs','-R','cat '+name,BUNDLE/'root.raw'])
        require(hashlib.sha256(raw).hexdigest() == sha(lib) == digest, 'Nix library')
        install(lib,root/name[1:])
        files[name] = digest
        call('readelf','-hW','-lW','-dW','-rW','-VW',lib)
    for name,digest in tree(gnu).items():
        files[PREFIX+name] = digest
        install(gnu/name, root/PREFIX[1:]/name)
        install(gnu/name, vdb/name)
    with (dest/'generated.h').open('x') as header:
        print('static const char files[][2][180] = {',file=header)
        for name,digest in sorted(files.items()):
            print('{"%s","%s"},' % (name,digest),file=header)
        print('{{0},{0}}};',file=header)
    opts = []
    for name in STATIC:
        item = 'bin/'+name
        src = Path(prior['stage']['root'])/item
        digest = prior['stage']['files'][item]
        require(sha(src)==digest,'static control')
        opts.append('-D'+name.split('-')[0].upper()+'_SHA="'+digest+'"')
        install(src,root/item)
        if name == 'hello-ac.elf':
            install(src,vdb/item)
    sup = dest/'supervise'
    call('gcc','-g','-O0','-std=c11','-Wall','-Wextra','-Werror','-ffreestanding','-fPIE',
         '-nostdlib','-static-pie','-Wl,--build-id=none,-z,max-page-size=4096',
         '-fno-stack-protector','-fno-asynchronous-unwind-tables','-mgeneral-regs-only',
         '-I',dest,*opts,HERE/'guest/supervise.c','-o',sup)
    elf = sp.check_output(['readelf','-lWr',sup])
    require(b'R_AARCH64' not in elf and b'INTERP' not in elf,'static PIE')
    for base in [root,vdb]:
        install(sup,base/'bin/supervise')
        install(old/'stage/payload/marker',base/'marker',0o444)
        for directory in [base,*base.rglob('*')]:
            if directory.is_dir():
                directory.chmod(0o755)
    disk = dest/'payload.ext4'
    with disk.open('xb') as f:
        f.truncate(16<<20)
    call('mke2fs','-q','-t','ext4','-O','^has_journal','-L','os156','-d',vdb,disk)
    disk.chmod(0o400)
    call('e2fsck','-fn',disk)
    for name,digest in tree(vdb).items():
        data = sp.check_output(['debugfs','-R','cat /'+name,disk])
        require(hashlib.sha256(data).hexdigest()==digest,'ext4 '+name)
    need = {CC,LDWRAP,DEV,CORE,GCC,BIN,Path(G).parent.name}
    require(sha(P/'nix-closure.json')=='01cb3f9273ad9c495320936142645de45b5dcf363178ee67a0651fe38498c20b',
            'Nix lock')
    nix = {Path(e['path']).name:e['narHash'] for e in read(P/'nix-closure.json')
           if Path(e['path']).name in need}
    require(need==set(nix),'tool closure')
    a = dict(prior['aunix'],bundle=str(BUNDLE),payload=ref(disk))
    del a['export']
    require(source()==sources, 'guest changed during build')
    return dict(plan=156, prior=LOCK, toolchain=nix, sources=sources, limits=ab.LIMITS,
                stage=dict(root=str(root),files=tree(root),guest=files,vdb=tree(vdb)),
                hello=dict(sha256=prior['hello']['sha256']),aunix=a)


if __name__ == '__main__':
    start = time.monotonic()
    parser = argparse.ArgumentParser()
    parser.add_argument('action',choices=['payload','kernel'])
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--source',type=Path)
    parser.add_argument('--payload',type=Path)
    parser.add_argument('--variant',choices=['ab','development','c'])
    args = parser.parse_args()
    scope()
    dest = fresh(args.out)
    if args.action == 'payload':
        m = payload(dest,args.source)
    else:
        import kernel
        m = load(args.payload)
        require(m['sources']==source() and 'zcore' not in m,'wrong payload')
        m['zcore'] = kernel.build(dest,m,args.variant)
    m['seconds'] = time.monotonic()-start
    import admission
    admission.verify(m,base=args.action=="payload")
    m["seconds"] = time.monotonic()-start
    write(dest/'manifest.json',transform(m,True))
    print(dest,sha(dest/'manifest.json'),m['seconds'])
