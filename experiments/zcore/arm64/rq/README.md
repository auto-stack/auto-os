# Spark ARM64 zCore Counter RQ Window & K-05 Closure (PLAN-160 / K-05 E)

This directory contains the reproducible harness, guest helpers, incremental zCore ARM64 kernel patches (`0025`–`0028`), offline verifier, and isolated mutation negative controls for **PLAN-160 (K-05 Stage E)**.

## Scope & Parity

- Reuses the frozen PLAN-159 pure-Wayland ARM64 `autonix-counter` package, 1-byte tampered `counter-bad`, `hello-ac.elf`, and `compositor` byte-for-byte.
- Builds frozen pure-Wayland AArch64 release `auto-ui-tool` (`rqhost` daemon) and `ui-desktop` (`--launch-installed`), with zero X11 `DT_NEEDED` dependencies.
- Executes the full K-02 (`PLAN-142`) parity matrix on AArch64 across Aunix ARM64 KVM, zCore ARM64 TCG (`rq`, `explicit`), and two consecutive zCore ARM64 KVM rounds × 9 cases / 10 cold boots (20 KVM cold boots total):
  1. `native` — static `hello-ac.elf` regression
  2. `ipc` — 2 cold boots (`ipc`: Unix socket + `SO_PEERCRED` + `flock` + `MAP_SHARED`; `rights`: `socketpair` + `memfd` + `SCM_RIGHTS` + `MAP_SHARED`)
  3. `verify-independent` — `ui-desktop --launch-installed counter --render-mode independent --verify-only`
  4. `verify-rq` — `ui-desktop --launch-installed counter --render-mode rq --verify-only`
  5. `bad-independent` — 1-byte tampered package rejected before spawn (`spawns=0`)
  6. `bad-rq` — 1-byte tampered package rejected before spawn (`spawns=0`)
  7. `independent` — 2 GUI rounds (`0 -> 1 -> 2 -> Reset -> Close -> Reopen`) with zero RQHost involvement
  8. `rq` — 2 GUI rounds with absent session RQHost auto-spawned (`<= 5000 ms` listen readiness) and `PR_SET_CHILD_SUBREAPER` (`adopt`) reaping both `ui-desktop` and the orphaned `auto-ui-tool rqhost`
  9. `explicit` — pre-started explicit `auto-ui-tool rqhost` killed via QMP `f8` -> `SIGTERM`, proving `[autodesk-client] exit=HostLost` and blanked framebuffer

## Commands

All builds are explicit and outside runners/checkers/controls/tests. Private artifacts live under `/home/zpm/autostack/plan-artifacts/plan-160/auto-os` (`0700`).

```bash
# 1. Explicit payload & clean-replay kernel preparation
python3 experiments/zcore/arm64/rq/prepare.py payload --out <P160>/payload --jobs 6
python3 experiments/zcore/arm64/rq/prepare.py kernel  --payload <P160>/payload/manifest.json --out <P160>/formal01-kernel

# 2. Formal acceptance suite (Aunix KVM + TCG rq/explicit + 2x9 zCore KVM cold boots)
python3 experiments/zcore/arm64/rq/run.py --mode formal \
  --manifest <P160>/formal01-kernel/manifest.json --out <P160>/formal01/suite

# 3. Build-free offline verification, 16 isolated negative controls, and offline unit tests (each <= 10.000 s)
python3 experiments/zcore/arm64/rq/check.py --manifest <P160>/formal01-kernel/manifest.json --suite <P160>/formal01/suite
python3 experiments/zcore/arm64/rq/controls.py --manifest <P160>/formal01-kernel/manifest.json --suite <P160>/formal01/suite
python3 -m unittest tests/test_zcore_arm64_rq.py -v
```
