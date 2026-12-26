# Delivery Report: PLAN-115 (ACS-16B · 本机可用性、设置与启动定位)

- **Plan**: [PLAN-115 (archived)](../plans/archive/115-acs-local-discovery.md)
- **Spec**: [docs/specs/shell/acs-discovery.md](../specs/shell/acs-discovery.md)
- **Review**: [docs/reviews/plan-115.md](../reviews/plan-115.md) (`pass`, landed `179a7bb` / `4fc1864`)

## Delivered Artifacts Across Repositories
- **AutoOS (`main`)**:
  - `host/desktop/src/acs.rs`: SHA-256 verified `acs.catalog.public/1` loader, pure read-only `evaluate_local_capabilities` (5 strictly separated status axes + principal/version isolation + zero side effects), `AcsRouter` (`acs-route/1` protocol negotiation, validation, `req_seq` dedup, single-window focus, unknown-key catalog fallback, missing-receiver Settings fallback, legacy `launch/1` coexistence without shell interpolation), early CLI entrypoints (`--acs-eval-status`, `--acs-route-replay`).
  - `host/desktop/src/main.rs`, `host/desktop/src/ace_host.rs`: host CLI dispatch & `apply_acs_route` env delivery helper.
  - `scripts/tests/acs_route_receiver.py`, `scripts/tests/fixtures/acs/navigation-samples.json`, `scripts/tests/verify_acs_discovery.py` (V-01..V-03: 5/5 PASS in `8.82s`, 0 overruns).
- **auto-os-config (`main` @ `b319f16`)**:
  - `auto/src/front/{acs_capabilities,app,sidebar,modules_store}.at`: read-only "System Capabilities" panel next to "System Overview" with All/Available/Needs Attention filters, search, limitations, approved logs, and `acs-route/1` jump to ACS Studio (with missing-receiver fallback).
- **auto-launcher (`main` @ `0d445a2`)**:
  - `src/front/app.at`: read-only capability alias/action search (EN & ZH) emitting `acs.route/1` intents while preserving legacy `launch\t<id>` app launch unchanged.

## Downstream Handoff
- Ready for `auto-os/PLAN-116` (`ACS-RC` · 系统预装与 v0.6 联合验收) to close the loop with installed `acs-studio`.
