"""Cold boots only. Never prepare, restore a snapshot or rebuild on a miss."""
import argparse
import secrets
import time
import traceback
from pathlib import Path
from profile156 import (ab, TOOLS, CASES, SUITE, scope, fresh, load, sha, write, require)
from run import boot


def matrix(suite, mode, case):
    if suite == "full":
        return CASES
    if suite == "aunix":
        return CASES[:1]
    if suite == "baseline":
        return [(m + "-" + c, m, c) for m in ("tcg", "kvm") for c in ("hello", "load")]
    require(suite == "diagnose" and mode in ("kvm","tcg") and case, "diagnostic only")
    cases = case.split(",")
    require(all(c in SUITE + ["full", "exit7", "stderr", "extra", "fault"] for c in cases)
            and len(set(cases)) == len(cases), "unknown or duplicate case")
    return [(c,mode,c) for c in cases]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite", choices=["aunix", "baseline", "diagnose", "full"], required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mode")
    parser.add_argument("--case")
    args = parser.parse_args()
    start = time.monotonic()
    scope()
    m = load(args.manifest)
    digest = sha(args.manifest)
    cases = matrix(args.suite,args.mode,args.case)
    import admission
    admission.verify(m,base=False)
    if args.suite != "aunix":
        import kernel
        variant = m["zcore"]["variant"]
        if args.suite != "diagnose":
            require(variant == ("c" if args.suite == "full" else "ab"),"wrong patch series")
        kernel.verify(m["zcore"],m["stage"]["files"],development=args.suite=="diagnose")
    out = fresh(args.out)
    from verify156 import one, validate_batch
    meta = dict(manifest=digest,suite=args.suite,cases=cases,limits=ab.LIMITS)
    batch = None
    if args.suite == "full":
        # Commit to an independent challenge for each slot before any boot.
        batch = dict(id=secrets.token_hex(16),
                     tokens={label:secrets.token_hex(16) for label,_,_ in cases})
        validate_batch(batch)
        meta["batch"] = batch
    write(out/"suite.json",meta)
    import profile156
    seen,last = set(),0
    failed = False
    for label,mode,case in cases:
        d = fresh(out/label)
        try:
            print(label,mode,case,"starting",flush=True)
            boot(m,d,label,mode,case,digest,TOOLS,batch=batch)
            if args.suite in ("full","aunix"):
                record = one(m,digest,d,label,mode,case,batch=batch)
                last = profile156.legacy.distinct(seen,last,record)
            print(label,"returned",time.monotonic()-start,flush=True)
        except Exception:
            failed = True
            if args.suite != 'baseline':
                raise
            traceback.print_exc()
    require(not failed, "incomplete baseline")


if __name__ == "__main__":
    main()
