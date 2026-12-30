"""Read the sealed A/B inventory across removal of the original worktree."""
import argparse
from pathlib import Path
import sys
import time

ARM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ARM))
import check as native
from common import P, read, require, sha

LOCK = "2c0735a04a996b297588554c660671f0cc7a125c2cc8dbcc3350edda97e57a63"
BATCHES = ("native02", "review153-01/native", "review153-02/native", "delivery153/native")


def replay(source, batch):
    start = time.monotonic()
    require(batch in BATCHES and source == source.resolve(strict=True) == P, "historical scope")
    path = source / "batch02/manifest.json"
    require(sha(path) == LOCK, "historical manifest")
    m = read(path)
    inventory = read(native.verified(m["inventory"]))
    require(len(inventory["inputs"]) == 39 and str(native.OLD_TOOLS) in inventory["inputs"],
            "historical inputs")
    native.inputs(m)
    print("inputs", time.monotonic() - start)
    native.suite(m, LOCK, source / batch)
    print(batch, "seconds", time.monotonic() - start)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--batch", choices=BATCHES, required=True)
    args = parser.parse_args()
    replay(args.source, args.batch)
