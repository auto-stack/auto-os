#!/usr/bin/env python3
"""Verify submodule pins, manifest roots, portable dependencies and import provenance."""
import argparse, hashlib, json, re, subprocess
from pathlib import Path

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
parser.add_argument('--metadata-only',action='store_true',help='Check pins and paths without requiring initialized app checkouts')
args=parser.parse_args()
root=args.root.resolve()
def git(repo,*argv):
    return subprocess.check_output(['git','-C',str(repo),'-c',f'safe.directory={repo.as_posix()}',
        '-c','core.excludesfile=',*argv],stderr=subprocess.PIPE)
data=json.loads((root/'docs/reports/v0.6-app-import.json').read_text(encoding='utf-8'))
manifest=json.loads((root/'apps.manifest').read_text(encoding='utf-8'))['apps']
assert len({a['id'] for a in manifest})==len(manifest),'Duplicate manifest ID'
registered={a['id']:a for a in manifest}
gitlinks={line.split()[3]:line.split()[1] for line in git(root,'ls-files','--stage').decode().splitlines()
          if line.startswith('160000')}
module_paths=dict(line.split(' ',1) for line in git(root,'config','-f','.gitmodules','--get-regexp',r'^submodule\..*\.path$').decode().splitlines())
assert set(module_paths.values())==set(gitlinks),'gitlinks/.gitmodules mismatch'
product_paths={}
product_urls={}
for key, path in module_paths.items():
    url=git(root,'config','-f','.gitmodules','--get',key[:-4]+'url').decode().strip()
    assert re.fullmatch(r'https://github\.com/auto-stack/[a-z0-9-]+\.git',url),f'Nonportable submodule URL {path}: {url}'
    product=url.rsplit('/',1)[1].removesuffix('.git')
    assert path == 'apps/'+product,f'Non-product submodule path {path}: expected apps/{product}'
    assert product not in product_paths,f'Duplicate product repository {product}'
    product_paths[product]=path
    product_urls[product]=url
used_ports={}
for app in manifest:
    for port in app.get('ports',[]):
        assert port not in used_ports, f'Port collision {port}: {used_ports.get(port)}/{app["id"]}'
        used_ports[port]=app['id']
results=[]
pins_path=root/'apps.pins.json'
if pins_path.is_file():
    pins_doc=json.loads(pins_path.read_text(encoding='utf-8'))
    assert pins_doc.get('schema')=='autoos-app-pins/1','Unsupported apps.pins.json schema'
    pinned=pins_doc['submodules']
    assert len({entry['name'] for entry in pinned})==len(pinned),'Duplicate pin name'
    assert len({entry['id'] for entry in pinned})==len(pinned),'Duplicate pin ID'
    assert len({entry['path'] for entry in pinned})==len(pinned),'Duplicate pin path'
    retired={entry['name'] for entry in pins_doc.get('retired',[])}
    assert not (retired & set(product_paths)),f'Retired submodule present: {sorted(retired & set(product_paths))}'
    pin_names={entry['name'] for entry in pinned}
    assert pin_names==set(product_paths),f'apps.pins.json/gitlinks mismatch: missing={sorted(set(product_paths)-pin_names)} extra={sorted(pin_names-set(product_paths))}'
    historical_names={entry['name'] for entry in data.get('apps',[])}|{entry['name'] for entry in data.get('existingSubmodules',[])}
    unaccounted=sorted(historical_names-pin_names-retired)
    assert not unaccounted,f'Unaccounted historical import entries: {unaccounted}'
    for entry in pinned:
        name=entry['name']
        path=entry['path']
        assert re.fullmatch(r'[0-9a-f]{40}',entry['commit']),f'Invalid pin commit {name}: {entry["commit"]}'
        assert path==product_paths[name]==f'apps/{name}',f'Incorrect product root for {entry["id"]}: {path}'
        assert entry['url']==product_urls[name],f'Submodule URL mismatch {name}: {product_urls[name]}'
        assert gitlinks[path]==entry['commit'],f'Incorrect gitlink {path}'
        assert entry['id'] in registered,f'Missing manifest ID {entry["id"]}'
        app=registered[entry['id']]
        assert app['kind']=='repo',f'Non-repo manifest kind for {entry["id"]}'
        assert app['repo']==entry['repo'],f'Incorrect manifest repo for {entry["id"]}: {app["repo"]}'
        repo_root=Path(*Path(app['repo']).parts[:2]).as_posix()
        assert repo_root==path,f'Incorrect product root for {entry["id"]}: {app["repo"]}'
        if not args.metadata_only:
            checkout=root/path
            assert (checkout/'.git').exists(),f'Uninitialized app checkout: {path}; initialize submodules or use --metadata-only'
            assert git(checkout,'rev-parse','HEAD').decode().strip()==entry['commit'],f'Uninitialized/mismatched {path}'
            assert not git(checkout,'status','--porcelain').strip(),f'Dirty submodule {path}'
        results.append({'repository':name,'id':entry['id'],'path':path,'commit':entry['commit']})
else:
    for app in data['apps']:
        path=registered[app['id']]['repo']; checkout=root/path
        assert path==product_paths[app['name']],f'Incorrect product root for {app["id"]}: {path}'
        assert gitlinks[path]==app['commit'],f'Incorrect gitlink {path}'
        assert registered[app['id']]['kind']=='repo'
        if args.metadata_only:
            results.append({'repository':app['name'],'path':path,'commit':app['commit']})
            continue
        assert (checkout/'.git').exists(),f'Uninitialized app checkout: {path}; initialize submodules or use --metadata-only'
        assert git(checkout,'rev-parse','HEAD').decode().strip()==app['commit'],f'Uninitialized/mismatched {path}'
        assert not git(checkout,'status','--porcelain').strip(),f'Dirty submodule {path}'
        assert registered[app['id']]['repo']==path and registered[app['id']]['kind']=='repo'
        assert (checkout/'pac.at').is_file() and (checkout/'src/front/app.at').is_file()
        pac=(checkout/'pac.at').read_text(encoding='utf-8')
        assert re.search(r'^front_port:\s*'+str(app['frontPort'])+r'\s*$',pac,re.M)
        assert re.search(r'^desktop:\s*"true"',pac,re.M)
        for relative in re.findall(r'^\s*path:\s*"([^"]+)"',pac,re.M):
            assert (checkout/relative).is_dir(),f'Unresolved dep {path}: {relative}'
        for key in ['photo_root','media_root']:
            match=re.search(r'^'+key+r':\s*"([^"]*)"',pac,re.M)
            assert not match or not match[1],f'Developer-specific media root {path}'
        provenance=json.loads((checkout/'SOURCE-IMPORT.json').read_text(encoding='utf-8'))
        file_count=0
        for source in provenance['sources']:
            for file in source['files']:
                content=git(checkout,'show',f'{app["sourceCommit"]}:{file["path"]}')
                assert hashlib.sha256(content).hexdigest()==file['sha256'],f'Source hash mismatch {path}:{file["path"]}'
                file_count+=1
        results.append({'repository':app['name'],'path':path,'commit':app['commit'],'sourceFilesVerified':file_count})
    for app in data.get('existingSubmodules',[]):
        path=product_paths[app['name']]
        assert gitlinks[path]==app['commit'],f'Incorrect existing gitlink {path}'
        if not args.metadata_only:
            assert (root/path/'.git').exists(),f'Uninitialized app checkout: {path}; initialize submodules or use --metadata-only'
            assert git(root/path,'rev-parse','HEAD').decode().strip()==app['commit']
            assert not git(root/path,'status','--porcelain').strip()
syslog=registered['039-syslog']
assert syslog['kind']=='local' and syslog['repo']=='apps/auto-syslog','System log must remain internal at its product path'
assert (root/syslog['repo']/'pac.at').exists(),'System log checkout is missing'
for app in manifest:
    if app.get('repo','').startswith('apps/'):
        path=Path(app['repo'])
        module_root=Path(*path.parts[:2]).as_posix()
        assert module_root in gitlinks or (app['kind']=='local' and module_root=='apps/auto-syslog'),f'Unregistered physical app root {app["repo"]}'
assert 'auto-system-log' not in (root/'.gitmodules').read_text(encoding='utf-8')
payload={'totalAppSubmodules':len(gitlinks),
    'result':'pass',
    'verificationMode':'metadata' if args.metadata_only else 'full',
    'checkoutsVerified':not args.metadata_only,
    'uninitialized':[p for p in gitlinks if not (root/p/'.git').exists()],
    'apps':results}
if pins_path.is_file():
    payload['pinSource']='apps.pins.json'
    payload['submodulesVerified']=len(results)
    payload['retired']=sorted(entry['name'] for entry in pins_doc.get('retired',[]))
else:
    payload['newProductsVerified']=len(results)
    payload['existingAppsVerified']=len(data.get('existingSubmodules',[]))
print(json.dumps(payload,ensure_ascii=False,indent=2))
