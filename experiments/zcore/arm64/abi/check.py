"""No preparation or VM access. Reconstruct from the frozen batch."""
import argparse
from pathlib import Path
from profile156 import load, sha, scope
from verify156 import suite


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite",choices=["aunix","full"],default="full")
    parser.add_argument("--manifest",type=Path,required=True)
    parser.add_argument("--run",type=Path,required=True)
    args = parser.parse_args()
    scope()
    m = load(args.manifest)
    suite(m,sha(args.manifest),args.run,args.suite)
