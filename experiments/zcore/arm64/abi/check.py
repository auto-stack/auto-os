"""No preparation or VM access. Reconstruct from the frozen batch."""
import argparse
from pathlib import Path
from profile156 import load, sha, scope, require, read, SUITE
from verify156 import suite, one
import admission
import kernel


def verify(m,path,root,name,select=None):
    admission.verify(m,base=False)
    digest = sha(path)
    if name != "aunix":
        require(name != "full" or m["zcore"]["variant"]=="c","unsealed patch series")
        kernel.verify(m["zcore"],m["stage"]["files"],development=name=="diagnose")
    if name in ("baseline","diagnose"):
        meta = read(root/"suite.json")
        require(meta["manifest"]==digest and meta["suite"]==name,"wrong diagnostic suite")
        rows = [row for row in meta["cases"] if not select or row[2]==select]
        require(rows,"missing diagnostic")
        for label,mode,case in rows:
            require(mode in ("tcg","kvm") and case in SUITE+["full","exit7","fault","stderr","extra"]
                    and label==(case if name=="diagnose" else mode+"-"+case),"bad diagnosis")
            one(m,digest,root/label,label,mode,case)
    else:
        require(not select,"cannot filter an acceptance run")
        suite(m,digest,root,name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite",choices=["aunix","full","baseline","diagnose"],default="full")
    parser.add_argument("--manifest",type=Path,required=True)
    parser.add_argument("--run",type=Path,required=True)
    parser.add_argument("--case")
    args = parser.parse_args()
    scope()
    verify(load(args.manifest),args.manifest,args.run,args.suite,args.case)
