"""Generate a timing and identity index directly from sealed per-boot files."""
import argparse
from pathlib import Path
from profile156 import P, read, require, plain, write, ref, sha, transform


def index(directory):
    require(directory.is_relative_to(P) and directory.resolve(strict=True)==directory,"scope")
    meta = read(plain(directory/"suite.json"))
    result = {"suite":meta,"index":ref(directory/"suite.json"),"rounds":[]}
    for key, mode, case in meta["cases"]:
        require(Path(key).name==key and key not in (".",".."),"label")
        d = directory/key
        record = plain(d/"process.json")
        r = read(record)
        row = {k:r.get(k) for k in ("mode","case","pid","token","label","manifest","setup",
               "handshake","guest","cleanup","observer_end","digest_time","elapsed","error","returncode")}
        row["process"] = ref(record)
        require((r["label"],r["mode"],r["case"],r["manifest"]) ==
                (key,mode,case,meta["manifest"]), "run identity")
        row["files"] = {}
        for name,digest in r["logs"].items():
            require(Path(name).name == name and sha(plain(d/name)) == digest, "changed log")
            row["files"][name] = {"bytes":(d/name).stat().st_size,"sha256":digest}
        if row["observer_end"] is not None:
            row["after_observer"] = row["guest"]-row["observer_end"]
        result["rounds"].append(row)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("batches",nargs="+",type=Path)
    parser.add_argument("--out",required=True,type=Path)
    args = parser.parse_args()
    require(args.out.is_relative_to(P) and args.out.parent.resolve(strict=True)==args.out.parent,"scope")
    write(args.out,transform([index(d) for d in args.batches],True))
