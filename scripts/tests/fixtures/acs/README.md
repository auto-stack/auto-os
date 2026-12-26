# ACS Release Catalog Fixtures (PLAN-114 / ACS-16A)

These fixtures are synthetic, test-only release inputs (`data_class: "fixture"`) grounded in the
identities from `apps.manifest`, `apps.pins.json`, and `docs/design/11-autoos-capability-system.md`.

- `v0.5.0/release-input.json` and `v0.6.0-rc1/release-input.json`: two distinct release versions
  covering two platforms (`linux/arm64` on `ace-desktop` and `windows/amd64` on `ace-desktop`, plus
  `linux/amd64` on `aunix-desktop` in `v0.6.0-rc1`).
- `expected/v0.5.0.expected.json` and `expected/v0.6.0-rc1.expected.json`: independent expected
  tables verifying every record identity, support status, delivery model, legacy alias, and
  consumer projection boundary.
- `snapshots/`: digest-verified distributable sample snapshots generated from the fixture inputs by
  `scripts/build_acs_catalog.py --allow-fixture` for downstream consumer handoff (PLAN-115,
  PLAN-1465, PLAN-001).

Official release builds reject `data_class: "fixture"` unless `--allow-fixture` is explicitly passed.
Planning and prototype inputs are always rejected.
