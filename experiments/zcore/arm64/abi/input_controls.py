"""V-01 offline controls for the new inputs. Never publish a mutated package."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import time

from profile156 import (BAD, LD, LIBC, LOCK, P, PREFIX, PROBE, SO, ab, load, plain,
                        read, ref, require, sha, tree)
import admission
import kernel


def _reject(check, expected, name, before, after):
    require(before != after, 'ineffective mutation '+name)
    start = time.monotonic()
    try:
        check()
    except ValueError as error:
        if str(error) != expected:
            raise
        return dict(target=name, before=before, after=after, expected=expected,
                    rejection=str(error), seconds=time.monotonic()-start)
    raise AssertionError('accepted invalid input '+name)


def _copy_payload(m, dest):
    copy = deepcopy(m)
    original = Path(m['stage']['root']).parent
    for name in ('sfs-root', 'gnu', 'vdb'):
        shutil.copytree(original/name, dest/name)
    for name in ('supervise', 'generated.h', 'payload.ext4'):
        shutil.copy2(plain(original/name), dest/name)
    copy['stage']['root'] = str(dest/'sfs-root')
    copy['aunix']['payload']['path'] = str(dest/'payload.ext4')
    return copy


def _payload(m, dest, images):
    copy = _copy_payload(m, dest)
    root = dest/'sfs-root'
    require(admission.verify(copy, base=False) == images, 'isolated payload control')
    files = copy['stage']['files']
    lib, other = PREFIX+'lib/'+SO, BAD+'lib/'+SO
    require(images[lib]['soname'] == images[other]['soname'] == [SO] and
            images[lib]['exports'] == images[other]['exports'] and
            images[lib]['tls'] and not images[other]['tls'], 'same ABI, different TLS')
    require(Path(LIBC).name in images[PROBE]['needed'] and
            Path(LD).name not in images[PROBE]['needed'] and
            images[LIBC]['needed'] == [Path(LD).name], 'transitive libc dependency')

    # Drop an actual transitive member from both the isolated SFS input and
    # its manifest. Keep the interpreter name in the executable intact.
    missing = deepcopy(copy)
    digest = missing['stage']['guest'].pop(LD)
    require(missing['stage']['files'].pop(LD[1:]) == digest, 'loader identity')
    loader = root/LD[1:]
    loader.rename(dest/'held-loader')
    require(tree(root) == missing['stage']['files'], 'loader omission')
    results = {'missing-dependency': _reject(lambda: admission.verify(missing, base=False),
               'guest closure', LD, digest, None)}
    (dest/'held-loader').rename(loader)

    # Exercise the ELF checks below the outer hash gate. Start from the
    # accepted copy each time. EM_X86_64 is distinct from V-02's EM_NONE.
    raw = (root/PROBE[1:]).read_bytes()
    require(raw[18:20] == b'\xb7\0', 'AArch64 source')
    for case, name, replacement, expected in (
            ('architecture', PROBE, raw[:18]+b'\x3e\0'+raw[20:], 'EM_AARCH64'),
            ('same-name-library', lib, (root/other[1:]).read_bytes(), 'dependency/TLS '+lib)):
        target = root/name[1:]
        target.rename(dest/'held-object')
        with target.open('xb') as out:
            out.write(replacement)
        target.chmod(0o555)
        changed = hashlib.sha256(replacement).hexdigest()
        require(tree(root) == {**files, name[1:]: changed}, 'isolated ELF delta')
        results[case] = _reject(lambda: admission._closure(root), expected, name,
                                files[name[1:]], changed)
        (dest/'held-object').replace(target)
    require(tree(root) == files and admission._closure(root) == images, 'ELF restoration')
    return results


def _sfs(z, files, dest):
    lock = plain(ab.P/'batch02/manifest.json')
    require(sha(lock) == LOCK, 'historical manifest')
    prior = read(lock)['zcore']
    old = plain(ab.P/'sfs/embedded.img')
    require(ref(old) == prior['embedded'] and prior['files'] != files and
            kernel.sfs_contents(old.read_bytes())[0] == prior['files'], 'historical SFS identity')
    copy = deepcopy(z)
    original = Path(z['esp']['path']).parent
    for name in kernel.MARKERS:
        target = dest/(name+'.img')
        shutil.copy2(plain(original/target.name), target)
        copy[name]['path'] = str(target)
        directory = name+'-readback'
        shutil.copytree(original/directory, dest/directory)
    (dest/'readback').mkdir()
    os_file = dest/'readback/os'
    shutil.copy2(plain(original/'readback/os'), os_file)
    require(sha(os_file) == z['boot']['os'], 'isolated kernel identity')
    kernel.check_images(copy, dest, files)

    # Keep the new manifest's file policy, but rebind the image SHA to the
    # real A/B disk. Rejection must be by parsed SFS contents, not the hash.
    image = dest/'embedded.img'
    image.rename(dest/'held-image')
    shutil.copy2(old, image)
    image.chmod(0o400)
    copy['embedded'] = ref(image)
    require(copy['embedded']['sha256'] == prior['embedded']['sha256'], 'old SFS substitution')
    result = _reject(lambda: kernel.check_images(copy, dest, files), 'embedded SFS files',
                     image.name, z['embedded']['sha256'], copy['embedded']['sha256'])
    (dest/'held-image').replace(image)
    copy['embedded'] = ref(image)
    kernel.check_images(copy, dest, files)
    return result


def verify(m):
    """Check one frozen AB or C manifest and return JSON-ready observations."""
    start = time.monotonic()
    images = admission.verify(m, base=False)
    z = m['zcore']
    kernel.verify(z, m['stage']['files'])
    require((P/'tmp').resolve(strict=True) == P/'tmp', 'private scratch directory')
    with TemporaryDirectory(dir=P/'tmp', prefix='input-controls-') as tmp:
        dest = Path(tmp)
        results = _payload(m, dest, images)
        results['old-sfs'] = _sfs(z, m['stage']['files'], dest)
    return dict(variant=z['variant'], original=True, isolated=True, controls=results,
                seconds=time.monotonic()-start)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--manifest', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(verify(load(args.manifest)), indent=2, sort_keys=True))
