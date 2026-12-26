#!/usr/bin/env python3
"""Build and verify deterministic ACS release capability catalog snapshots.

Implements AutoOS PLAN-114 (ACS-16A):
- Collects frozen provider declarations, manifest/pin identities, and same-version
  acceptance evidence.
- Emits a privacy-filtered public snapshot (`acs.catalog.public/1`) and an
  internal provenance manifest (`acs.catalog.internal/1`).
- Provides data-driven consumer projections for Website (PLAN-1465),
  Settings/Desktop (PLAN-115), and ACS Studio (PLAN-001).
"""

from __future__ import annotations

import argparse
import copy
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from typing import Any

INPUT_SCHEMA = "acs.release-input/1"
PUBLIC_SCHEMA = "acs.catalog.public/1"
INTERNAL_SCHEMA = "acs.catalog.internal/1"

VALID_DATA_CLASSES = ("release", "fixture")
FORBIDDEN_DATA_CLASSES = ("planning", "prototype", "draft", "sample_only")

VALID_DELIVERY_MODELS = (
    "platform_delegated",
    "builtin",
    "optional_install",
    "on_demand_service",
)

VALID_ACCESS_MODES = (
    "service",
    "static_link",
    "dynamic_link",
    "ape",
    "ui_brick",
)

VALID_INTERFACE_TIERS = ("general", "preview", "host_only")

VALID_SUPPORT_STATUSES = (
    "supported",
    "pending_verification",
    "unsupported",
    "preview",
    "host_only",
)

VALID_EVIDENCE_VERDICTS = ("pass", "fail", "pending")

PRIVATE_KEY_NAMES = frozenset({
    "token",
    "secret",
    "credential",
    "credentials",
    "cred",
    "password",
    "passwd",
    "api_key",
    "auth_header",
    "host_path",
    "local_path",
    "machine_id",
    "user_data",
    "user_email",
    "email",
    "internal_notes",
    "pid",
    "socket_path",
    "build_machine",
    "developer_path",
    "private_key",
})

FORBIDDEN_DECLARATION_KEYS = frozenset({
    "status",
    "support_status",
    "supported",
    "force_supported",
    "support_override",
})

PUBLIC_RECORD_ALLOWLIST = frozenset({
    "version",
    "target_os",
    "target_arch",
    "host",
    "capability_key",
    "operation",
    "contract_version",
    "provider",
    "access_mode",
    "delivery_model",
    "interface_tier",
    "support_status",
    "unsupported_reason",
    "display_name",
    "summary",
    "legacy_names",
    "category",
    "entry",
    "optional_package",
    "limitations",
    "examples",
    "params_ref",
    "events_ref",
    "studio_search_terms",
    "artifact_ref",
    "evidence_digest",
})

PUBLIC_CAPABILITY_ALLOWLIST = frozenset({
    "capability_key",
    "display_name",
    "summary",
    "category",
    "legacy_names",
    "delivery_model",
    "provider",
    "app_id",
    "studio_search_terms",
    "use_cases",
})

# Match an absolute path at a token boundary, including Unicode punctuation.
# Embedded slashes in contracts, relative refs and https:// URLs are not roots.
PRIVATE_PATH_PATTERNS = (
    re.compile(r"(?<![\w./-])/(?!/)\S"),
    re.compile(r"(?<![\w./:-])//[^/\s]+/"),
    re.compile(r"(?<![a-zA-Z0-9_])[A-Za-z]:[/\\]"),
    re.compile(r"file://", re.IGNORECASE),
    re.compile(r"\\\\[^\\\s]+\\"),
)


IDENTITY_FIELDS = (
    "version",
    "target_os",
    "target_arch",
    "host",
    "capability_key",
    "operation",
    "contract_version",
    "provider",
    "access_mode",
)


class CatalogValidationError(ValueError):
    """Raised when release catalog input or public snapshot fails validation."""


def require(cond: bool, msg: str) -> None:
    if not cond:
        raise CatalogValidationError(msg)


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    obj: dict[str, Any] = {}
    for k, v in pairs:
        if k in obj:
            raise CatalogValidationError(f"duplicate JSON key: {k!r}")
        obj[k] = v
    return obj


def load_json_strict(path: Path) -> Any:
    require(path.is_file() and not path.is_symlink(), f"missing or linked JSON file: {path}")
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CatalogValidationError(f"non-UTF-8 JSON file {path}: {exc}") from exc
    try:
        return json.loads(text, object_pairs_hook=_reject_duplicate_keys)
    except json.JSONDecodeError as exc:
        raise CatalogValidationError(f"invalid JSON in {path}: {exc}") from exc


def canonical_bytes(obj: Any) -> bytes:
    return (json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _validate_relative_ref(ref: str, context: str) -> None:
    require(isinstance(ref, str) and bool(ref.strip()) and ref == ref.strip(), f"{context}: ref must be non-empty string")
    require(not ref.startswith("/"), f"{context}: absolute path forbidden in public ref: {ref!r}")
    require(not re.match(r"^[A-Za-z]:[/\\]", ref), f"{context}: drive path forbidden in public ref: {ref!r}")
    require(not re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", ref), f"{context}: URI forbidden in public ref")
    require(bool(Path(ref).parts) and ".." not in Path(ref).parts, f"{context}: parent traversal forbidden in public ref: {ref!r}")
    require("\\" not in ref, f"{context}: backslash forbidden in public ref: {ref!r}")


def _scan_no_private_data(obj: Any, path: str = "$") -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            key_lower = str(k).lower()
            if key_lower in PRIVATE_KEY_NAMES:
                raise CatalogValidationError(f"private field forbidden in public catalog at {path}.{k}")
            _scan_no_private_data(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            _scan_no_private_data(item, f"{path}[{idx}]")
    elif isinstance(obj, str):
        for pat in PRIVATE_PATH_PATTERNS:
            if pat.search(obj):
                raise CatalogValidationError(
                    f"private or machine-local path forbidden in public catalog at {path}: {obj!r}"
                )


def _validate_bilingual(obj: Any, context: str) -> dict[str, str]:
    require(isinstance(obj, dict), f"{context}: expected bilingual object {{en, zh}}")
    require(set(obj.keys()) == {"en", "zh"}, f"{context}: bilingual object must have exact keys en, zh")
    require(
        isinstance(obj["en"], str) and bool(obj["en"].strip()),
        f"{context}.en: must be non-empty string",
    )
    require(
        isinstance(obj["zh"], str) and bool(obj["zh"].strip()),
        f"{context}.zh: must be non-empty string",
    )
    return {"en": obj["en"], "zh": obj["zh"]}


def _record_identity(rec: dict[str, Any]) -> tuple[str, ...]:
    return tuple(rec[f] for f in IDENTITY_FIELDS)


def _normalize_str_list(items: Any, context: str) -> list[str]:
    require(isinstance(items, list), f"{context}: expected list of strings")
    out: list[str] = []
    for i, item in enumerate(items):
        require(isinstance(item, str) and bool(item.strip()), f"{context}[{i}]: must be non-empty string")
        out.append(item)
    return sorted(set(out))


def _normalize_examples(items: Any, context: str) -> list[dict[str, Any]]:
    require(isinstance(items, list), f"{context}: expected list of examples")
    normalized: list[dict[str, Any]] = []
    seen = set()
    for i, ex in enumerate(items):
        require(isinstance(ex, dict), f"{context}[{i}]: expected object")
        _scan_no_private_data(ex, f"{context}[{i}]")
        allowed = {"id", "title", "ref", "contract_version", "verified"}
        extra = set(ex.keys()) - allowed
        require(not extra, f"{context}[{i}]: disallowed example fields: {sorted(extra)}")
        require(isinstance(ex.get("id"), str) and ex["id"], f"{context}[{i}].id required")
        title = _validate_bilingual(ex.get("title"), f"{context}[{i}].title")
        ref = ex.get("ref")
        _validate_relative_ref(ref, f"{context}[{i}].ref")
        cv = ex.get("contract_version")
        require(isinstance(cv, str) and bool(cv), f"{context}[{i}].contract_version required")
        verified = ex.get("verified", False)
        require(isinstance(verified, bool), f"{context}[{i}].verified must be bool")
        key = (ex["id"], ref)
        require(key not in seen, f"{context}[{i}]: duplicate example {key}")
        seen.add(key)
        normalized.append({
            "contract_version": cv,
            "id": ex["id"],
            "ref": ref,
            "title": title,
            "verified": verified,
        })
    normalized.sort(key=lambda e: (e["id"], e["ref"]))
    return normalized


def _normalize_entry(entry: Any, manifest_apps: set[str] | None, context: str) -> dict[str, Any]:
    require(isinstance(entry, dict), f"{context}: entry must be an object")
    _scan_no_private_data(entry, context)
    allowed = {"app_id", "launch_target", "studio_route", "install_artifact_ref"}
    extra = set(entry.keys()) - allowed
    require(not extra, f"{context}: disallowed entry fields: {sorted(extra)}")
    app_id = entry.get("app_id")
    if app_id is not None:
        require(isinstance(app_id, str) and bool(app_id), f"{context}.app_id must be string or null")
        require(
            manifest_apps is None or app_id in manifest_apps,
            f"{context}: orphan entry references unregistered app_id {app_id!r}",
        )
    launch_target = entry.get("launch_target")
    if launch_target is not None:
        require(isinstance(launch_target, str) and bool(launch_target), f"{context}.launch_target invalid")
    studio_route = entry.get("studio_route")
    require(isinstance(studio_route, str) and bool(studio_route), f"{context}.studio_route required")
    install_artifact_ref = entry.get("install_artifact_ref")
    if install_artifact_ref is not None:
        _validate_relative_ref(install_artifact_ref, f"{context}.install_artifact_ref")
    return {
        "app_id": app_id,
        "install_artifact_ref": install_artifact_ref,
        "launch_target": launch_target,
        "studio_route": studio_route,
    }


def _normalize_optional_package(pkg: Any, context: str) -> dict[str, Any] | None:
    if pkg is None:
        return None
    require(isinstance(pkg, dict), f"{context}: optional_package must be object or null")
    _scan_no_private_data(pkg, context)
    allowed = {"name", "version", "artifact_ref", "sha256", "available"}
    extra = set(pkg.keys()) - allowed
    require(not extra, f"{context}: disallowed optional_package fields: {sorted(extra)}")
    require(isinstance(pkg.get("name"), str) and pkg["name"], f"{context}.name required")
    require(isinstance(pkg.get("version"), str) and pkg["version"], f"{context}.version required")
    available = pkg.get("available")
    require(isinstance(available, bool), f"{context}.available must be bool")
    artifact_ref = pkg.get("artifact_ref")
    digest = pkg.get("sha256")
    if available:
        _validate_relative_ref(artifact_ref, f"{context}.artifact_ref")
        require(
            isinstance(digest, str) and bool(re.fullmatch(r"[0-9a-f]{64}", digest)),
            f"{context}.sha256 must be 64-char lowercase hex when available=true",
        )
    else:
        if artifact_ref is not None:
            _validate_relative_ref(artifact_ref, f"{context}.artifact_ref")
        if digest is not None:
            require(
                isinstance(digest, str) and bool(re.fullmatch(r"[0-9a-f]{64}", digest)),
                f"{context}.sha256 invalid hex digest",
            )
    return {
        "artifact_ref": artifact_ref,
        "available": available,
        "name": pkg["name"],
        "sha256": digest,
        "version": pkg["version"],
    }


def build_catalog(
    raw_input: dict[str, Any],
    *,
    allow_fixture: bool = False,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Validate release input and build (public_catalog, internal_manifest)."""
    require(isinstance(raw_input, dict), "release input must be a JSON object")
    require(raw_input.get("schema") == INPUT_SCHEMA, f"expected schema {INPUT_SCHEMA!r}")

    data_class = raw_input.get("data_class")
    require(
        data_class not in FORBIDDEN_DATA_CLASSES,
        f"forbidden data_class {data_class!r}: planning/prototype data cannot enter catalog builds",
    )
    require(
        data_class in VALID_DATA_CLASSES,
        f"invalid data_class {data_class!r}; expected one of {VALID_DATA_CLASSES}",
    )
    if data_class == "fixture":
        require(
            allow_fixture,
            "fixture data_class rejected for official catalog build (pass --allow-fixture for tests)",
        )

    release = raw_input.get("release")
    require(isinstance(release, dict), "release section required")
    version = release.get("version")
    require(isinstance(version, str) and bool(version.strip()), "release.version required")
    targets = release.get("targets")
    require(isinstance(targets, list) and len(targets) > 0, "release.targets must be non-empty list")

    valid_targets: set[tuple[str, str, str]] = set()
    normalized_targets: list[dict[str, str]] = []
    for idx, t in enumerate(targets):
        require(isinstance(t, dict), f"release.targets[{idx}] must be object")
        tos = t.get("target_os")
        tarch = t.get("target_arch")
        host = t.get("host")
        require(isinstance(tos, str) and bool(tos), f"release.targets[{idx}].target_os required")
        require(isinstance(tarch, str) and bool(tarch), f"release.targets[{idx}].target_arch required")
        require(isinstance(host, str) and bool(host), f"release.targets[{idx}].host required")
        key = (tos, tarch, host)
        require(key not in valid_targets, f"duplicate release target: {key}")
        valid_targets.add(key)
        normalized_targets.append({"host": host, "target_arch": tarch, "target_os": tos})
    normalized_targets.sort(key=lambda x: (x["target_os"], x["target_arch"], x["host"]))

    manifest_apps_raw = raw_input.get("manifest_apps")
    require(isinstance(manifest_apps_raw, list), "manifest_apps list required")
    manifest_apps: set[str] = set()
    manifest_ids = set()
    for idx, app in enumerate(manifest_apps_raw):
        require(isinstance(app, dict), f"manifest_apps[{idx}] must be object")
        app_id = app.get("id")
        status = app.get("status", "active")
        require(isinstance(app_id, str) and bool(app_id), f"manifest_apps[{idx}].id required")
        require(app_id not in manifest_ids, f"duplicate manifest app id: {app_id!r}")
        manifest_ids.add(app_id)
        if status == "active":
            manifest_apps.add(app_id)

    providers_raw = raw_input.get("providers")
    require(isinstance(providers_raw, list) and len(providers_raw) > 0, "providers list required")
    providers_by_id: dict[str, dict[str, Any]] = {}
    for idx, prov in enumerate(providers_raw):
        require(isinstance(prov, dict), f"providers[{idx}] must be object")
        pid = prov.get("id")
        require(isinstance(pid, str) and bool(pid), f"providers[{idx}].id required")
        require(pid not in providers_by_id, f"duplicate provider id: {pid!r}")
        app_id = prov.get("app_id")
        if app_id is not None:
            require(
                isinstance(app_id, str) and app_id in manifest_apps,
                f"orphan provider {pid!r} references unregistered app_id {app_id!r}",
            )
        providers_by_id[pid] = prov

    capabilities_raw = raw_input.get("capabilities")
    require(isinstance(capabilities_raw, list) and len(capabilities_raw) > 0, "capabilities list required")
    capabilities_by_key: dict[str, dict[str, Any]] = {}
    public_capabilities: list[dict[str, Any]] = []
    for idx, cap in enumerate(capabilities_raw):
        require(isinstance(cap, dict), f"capabilities[{idx}] must be object")
        _scan_no_private_data(cap, f"capabilities[{idx}]")
        ckey = cap.get("capability_key")
        require(isinstance(ckey, str) and bool(ckey), f"capabilities[{idx}].capability_key required")
        require(ckey not in capabilities_by_key, f"duplicate capability_key: {ckey!r}")
        prov_id = cap.get("provider")
        require(isinstance(prov_id, str) and prov_id in providers_by_id, f"orphan capability {ckey!r}: unknown provider {prov_id!r}")
        dm = cap.get("delivery_model")
        require(dm in VALID_DELIVERY_MODELS, f"capabilities[{idx}].delivery_model invalid: {dm!r}")
        app_id = cap.get("app_id")
        if app_id is not None:
            require(
                isinstance(app_id, str) and app_id in manifest_apps,
                f"orphan capability {ckey!r}: unregistered app_id {app_id!r}",
            )
        disp = _validate_bilingual(cap.get("display_name"), f"capabilities[{idx}].display_name")
        summ = _validate_bilingual(cap.get("summary"), f"capabilities[{idx}].summary")
        cat = cap.get("category")
        require(isinstance(cat, str) and bool(cat), f"capabilities[{idx}].category required")
        legacy = _normalize_str_list(cap.get("legacy_names", []), f"capabilities[{idx}].legacy_names")
        terms = _normalize_str_list(
            cap.get("studio_search_terms", []), f"capabilities[{idx}].studio_search_terms"
        )
        use_cases_raw = cap.get("use_cases", [])
        require(isinstance(use_cases_raw, list), f"capabilities[{idx}].use_cases must be list")
        use_cases = [
            _validate_bilingual(uc, f"capabilities[{idx}].use_cases[{j}]")
            for j, uc in enumerate(use_cases_raw)
        ]
        use_cases.sort(key=lambda u: (u["en"], u["zh"]))
        pub_cap = {
            "app_id": app_id,
            "capability_key": ckey,
            "category": cat,
            "delivery_model": dm,
            "display_name": disp,
            "legacy_names": legacy,
            "provider": prov_id,
            "studio_search_terms": terms,
            "summary": summ,
            "use_cases": use_cases,
        }
        require(set(pub_cap.keys()) <= PUBLIC_CAPABILITY_ALLOWLIST, "capability allowlist mismatch")
        capabilities_by_key[ckey] = pub_cap
        public_capabilities.append(pub_cap)
    public_capabilities.sort(key=lambda c: c["capability_key"])

    # Index acceptance evidence by exact 9-tuple identity; reject cross-version or duplicate evidence.
    evidence_raw = raw_input.get("acceptance_evidence", [])
    require(isinstance(evidence_raw, list), "acceptance_evidence must be a list")
    evidence_by_id: dict[tuple[str, ...], dict[str, Any]] = {}
    internal_evidence_rows: list[dict[str, Any]] = []
    for idx, ev in enumerate(evidence_raw):
        require(isinstance(ev, dict), f"acceptance_evidence[{idx}] must be object")
        ev_version = ev.get("version")
        require(isinstance(ev_version, str) and bool(ev_version), f"acceptance_evidence[{idx}].version required")
        require(
            ev_version == version,
            f"cross-version evidence rejected at acceptance_evidence[{idx}]: "
            f"evidence version {ev_version!r} != release version {version!r}",
        )
        verdict = ev.get("verdict")
        require(
            verdict in VALID_EVIDENCE_VERDICTS,
            f"acceptance_evidence[{idx}].verdict invalid: {verdict!r}",
        )
        for f in IDENTITY_FIELDS:
            require(isinstance(ev.get(f), str) and bool(ev[f]), f"acceptance_evidence[{idx}].{f} required")
        ident = _record_identity(ev)
        require(
            ident not in evidence_by_id,
            f"duplicate acceptance_evidence for identity {ident}",
        )
        ev_digest = ev.get("evidence_digest")
        require(
            isinstance(ev_digest, str) and bool(re.fullmatch(r"[0-9a-f]{64}", ev_digest)),
            f"acceptance_evidence[{idx}].evidence_digest must be 64-char lowercase hex",
        )
        evidence_by_id[ident] = ev
        internal_evidence_rows.append({
            "evidence_digest": ev_digest,
            "identity": dict(zip(IDENTITY_FIELDS, ident)),
            "source_commit": ev.get("source_commit"),
            "source_report": ev.get("source_report"),
            "verdict": verdict,
        })
    internal_evidence_rows.sort(key=lambda r: tuple(r["identity"][f] for f in IDENTITY_FIELDS))

    # Process provider declarations into public records.
    declarations_raw = raw_input.get("declarations")
    require(isinstance(declarations_raw, list) and len(declarations_raw) > 0, "declarations list required")

    seen_identities: set[tuple[str, ...]] = set()
    public_records: list[dict[str, Any]] = []
    internal_record_sources: list[dict[str, Any]] = []

    for idx, decl in enumerate(declarations_raw):
        ctx = f"declarations[{idx}]"
        require(isinstance(decl, dict), f"{ctx} must be an object")

        forged = sorted(set(decl.keys()) & FORBIDDEN_DECLARATION_KEYS)
        require(
            not forged,
            f"{ctx}: forged support marker forbidden in declaration input: {forged}",
        )

        # Reject private data in declaration fields destined for public output.
        decl_public_view = {k: v for k, v in decl.items() if k != "internal_source"}
        _scan_no_private_data(decl_public_view, ctx)

        decl_ver = decl.get("version", version)
        require(
            decl_ver == version,
            f"{ctx}: declaration version {decl_ver!r} != release version {version!r}",
        )
        tos = decl.get("target_os")
        tarch = decl.get("target_arch")
        host = decl.get("host")
        require(
            all(isinstance(part, str) for part in (tos, tarch, host)) and (tos, tarch, host) in valid_targets,
            f"{ctx}: undeclared release target {(tos, tarch, host)}",
        )

        ckey = decl.get("capability_key")
        require(isinstance(ckey, str) and ckey in capabilities_by_key, f"{ctx}: orphan declaration for unknown capability_key {ckey!r}")
        cap_meta = capabilities_by_key[ckey]

        operation = decl.get("operation")
        require(isinstance(operation, str) and bool(operation), f"{ctx}.operation required")
        contract_version = decl.get("contract_version")
        require(isinstance(contract_version, str) and bool(contract_version), f"{ctx}.contract_version required")
        provider = decl.get("provider")
        require(isinstance(provider, str) and provider in providers_by_id, f"{ctx}: orphan declaration for unknown provider {provider!r}")
        access_mode = decl.get("access_mode")
        require(access_mode in VALID_ACCESS_MODES, f"{ctx}.access_mode invalid: {access_mode!r}")

        delivery_model = decl.get("delivery_model", cap_meta["delivery_model"])
        require(delivery_model in VALID_DELIVERY_MODELS, f"{ctx}.delivery_model invalid: {delivery_model!r}")

        interface_tier = decl.get("interface_tier", "general")
        require(interface_tier in VALID_INTERFACE_TIERS, f"{ctx}.interface_tier invalid: {interface_tier!r}")

        ident = (
            version,
            tos,
            tarch,
            host,
            ckey,
            operation,
            contract_version,
            provider,
            access_mode,
        )
        require(ident not in seen_identities, f"duplicate record identity key: {ident}")
        seen_identities.add(ident)

        availability_declared = decl.get("availability_declared", "provided")
        require(
            availability_declared in ("provided", "not_provided"),
            f"{ctx}.availability_declared invalid: {availability_declared!r}",
        )
        unsupported_reason = decl.get("unsupported_reason")

        ev = evidence_by_id.get(ident)
        evidence_digest: str | None = None

        if availability_declared == "not_provided":
            require(
                isinstance(unsupported_reason, str) and bool(unsupported_reason.strip()),
                f"{ctx}: not_provided declaration must specify non-empty unsupported_reason",
            )
            support_status = "unsupported"
        elif ev is not None:
            if ev["verdict"] == "pass":
                evidence_digest = ev["evidence_digest"]
                if interface_tier == "preview":
                    support_status = "preview"
                elif interface_tier == "host_only":
                    support_status = "host_only"
                else:
                    support_status = "supported"
                unsupported_reason = None
            elif ev["verdict"] == "fail":
                evidence_digest = ev["evidence_digest"]
                support_status = "unsupported"
                unsupported_reason = ev.get("reason") or unsupported_reason or "acceptance check failed"
            else:
                evidence_digest = None
                support_status = "pending_verification"
                unsupported_reason = None
        else:
            # Missing acceptance evidence -> pending_verification (待核), never supported.
            support_status = "pending_verification"
            unsupported_reason = None

        require(support_status in VALID_SUPPORT_STATUSES, f"internal invalid status: {support_status}")

        disp = (
            _validate_bilingual(decl["display_name"], f"{ctx}.display_name")
            if "display_name" in decl
            else copy.deepcopy(cap_meta["display_name"])
        )
        summ = (
            _validate_bilingual(decl["summary"], f"{ctx}.summary")
            if "summary" in decl
            else copy.deepcopy(cap_meta["summary"])
        )
        legacy = _normalize_str_list(
            list(cap_meta["legacy_names"]) + _normalize_str_list(decl.get("legacy_names", []), f"{ctx}.legacy_names"),
            f"{ctx}.legacy_names",
        )
        search_terms = _normalize_str_list(
            list(cap_meta["studio_search_terms"]) + _normalize_str_list(decl.get("studio_search_terms", []), f"{ctx}.studio_search_terms"),
            f"{ctx}.studio_search_terms",
        )
        limitations = _normalize_str_list(decl.get("limitations", []), f"{ctx}.limitations")
        examples = _normalize_examples(decl.get("examples", []), f"{ctx}.examples")
        entry = _normalize_entry(decl.get("entry"), manifest_apps, f"{ctx}.entry")
        optional_package = _normalize_optional_package(
            decl.get("optional_package"), f"{ctx}.optional_package"
        )

        params_ref = decl.get("params_ref")
        _validate_relative_ref(params_ref, f"{ctx}.params_ref")
        events_ref = decl.get("events_ref")
        _validate_relative_ref(events_ref, f"{ctx}.events_ref")
        artifact_ref = decl.get("artifact_ref")
        if artifact_ref is not None:
            _validate_relative_ref(artifact_ref, f"{ctx}.artifact_ref")

        category = decl.get("category", cap_meta["category"])
        require(isinstance(category, str) and bool(category.strip()), f"{ctx}.category required")
        if support_status == "unsupported":
            require(isinstance(unsupported_reason, str) and bool(unsupported_reason.strip()),
                    f"{ctx}: unsupported_reason must be non-empty text")
        pub_rec = {
            "access_mode": access_mode,
            "artifact_ref": artifact_ref,
            "capability_key": ckey,
            "category": category,
            "contract_version": contract_version,
            "delivery_model": delivery_model,
            "display_name": disp,
            "entry": entry,
            "events_ref": events_ref,
            "evidence_digest": evidence_digest,
            "examples": examples,
            "host": host,
            "interface_tier": interface_tier,
            "legacy_names": legacy,
            "limitations": limitations,
            "operation": operation,
            "optional_package": optional_package,
            "params_ref": params_ref,
            "provider": provider,
            "studio_search_terms": search_terms,
            "summary": summ,
            "support_status": support_status,
            "target_arch": tarch,
            "target_os": tos,
            "unsupported_reason": unsupported_reason,
            "version": version,
        }
        require(set(pub_rec.keys()) == PUBLIC_RECORD_ALLOWLIST, f"public allowlist mismatch on {ctx}")
        _scan_no_private_data(pub_rec, f"public_record[{idx}]")
        public_records.append(pub_rec)

        prov_info = providers_by_id[provider]
        internal_record_sources.append({
            "evidence_digest": evidence_digest,
            "identity": dict(zip(IDENTITY_FIELDS, ident)),
            "internal_source": decl.get("internal_source"),
            "provider_commit": prov_info.get("commit"),
            "provider_repo": prov_info.get("repo"),
            "support_status": support_status,
        })

    # Reject orphan acceptance evidence that does not correspond to any declaration.
    orphan_evidence = sorted(set(evidence_by_id.keys()) - seen_identities)
    if orphan_evidence:
        raise CatalogValidationError(
            f"orphan acceptance_evidence without matching declaration: {orphan_evidence[0]}"
        )

    _check_coverage(public_capabilities, public_records, set(providers_by_id))
    public_records.sort(key=_record_identity)
    internal_record_sources.sort(key=lambda r: tuple(r["identity"][f] for f in IDENTITY_FIELDS))

    public_body = {
        "capabilities": public_capabilities,
        "data_class": data_class,
        "records": public_records,
        "release": {
            "targets": normalized_targets,
            "version": version,
        },
        "schema": PUBLIC_SCHEMA,
    }
    content_sha256 = sha256_bytes(canonical_bytes(public_body))
    public_catalog = {
        **public_body,
        "integrity": {
            "algorithm": "sha256",
            "content_sha256": content_sha256,
        },
    }

    public_file_sha256 = sha256_bytes(canonical_bytes(public_catalog))
    internal_manifest = {
        "data_class": data_class,
        "evidence": internal_evidence_rows,
        "manifest_apps": sorted(manifest_apps),
        "providers": [
            {
                "app_id": providers_by_id[pid].get("app_id"),
                "commit": providers_by_id[pid].get("commit"),
                "id": pid,
                "repo": providers_by_id[pid].get("repo"),
            }
            for pid in sorted(providers_by_id.keys())
        ],
        "public_catalog_content_sha256": content_sha256,
        "public_catalog_file_sha256": public_file_sha256,
        "record_sources": internal_record_sources,
        "release": {
            "source_pins_sha256": release.get("source_pins_sha256"),
            "targets": normalized_targets,
            "version": version,
        },
        "schema": INTERNAL_SCHEMA,
    }
    return public_catalog, internal_manifest


def _check_coverage(capabilities, records, providers=None):
    missing = {c["capability_key"] for c in capabilities} - {r["capability_key"] for r in records}
    require(not missing, f"capabilities without declarations: {sorted(missing)}")
    if providers is not None:
        missing = providers - {r["provider"] for r in records}
        require(not missing, f"providers without declarations: {sorted(missing)}")


def _check_labels(item, context):
    for name in ("category", "capability_key", "provider"):
        require(isinstance(item[name], str) and item[name].strip(), f"{context}.{name} required")
    require(item["delivery_model"] in VALID_DELIVERY_MODELS, f"{context}.delivery_model invalid")
    for name in ("display_name", "summary"):
        _validate_bilingual(item[name], f"{context}.{name}")
    for name in ("legacy_names", "studio_search_terms"):
        _normalize_str_list(item[name], f"{context}.{name}")


def _check_record(rec, ctx):
    for name in IDENTITY_FIELDS:
        require(isinstance(rec[name], str) and rec[name].strip(), f"{ctx}.{name} required")
    _check_labels(rec, ctx)
    require(rec["access_mode"] in VALID_ACCESS_MODES, f"{ctx}.access_mode invalid")
    _normalize_str_list(rec["limitations"], f"{ctx}.limitations")
    for field in ("params_ref", "events_ref", "artifact_ref"):
        if field != "artifact_ref" or rec[field] is not None:
            _validate_relative_ref(rec[field], f"{ctx}.{field}")
    require(_normalize_entry(rec["entry"], None, f"{ctx}.entry") == rec["entry"],
            f"{ctx}.entry incomplete")
    require(_normalize_optional_package(rec["optional_package"], f"{ctx}.optional_package")
            == rec["optional_package"], f"{ctx}.optional_package incomplete")
    require(_normalize_examples(rec["examples"], f"{ctx}.examples") == rec["examples"],
            f"{ctx}.examples incomplete or unsorted")

    tier, status = rec["interface_tier"], rec["support_status"]
    digest, reason = rec["evidence_digest"], rec["unsupported_reason"]
    require(tier in VALID_INTERFACE_TIERS, f"{ctx}.interface_tier invalid")
    require(status in VALID_SUPPORT_STATUSES, f"{ctx}.support_status invalid")
    if digest is not None:
        require(isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest),
                f"{ctx}.evidence_digest invalid")
    if status == "unsupported":
        require(isinstance(reason, str) and reason.strip(), f"{ctx}.unsupported_reason required")
    else:
        require(reason is None, f"{ctx}: unexpected unsupported_reason")
        if status == "pending_verification":
            require(digest is None, f"{ctx}: pending record cannot claim evidence")
        else:
            require(status == ("supported" if tier == "general" else tier),
                    f"{ctx}: support_status conflicts with interface_tier")
            require(digest is not None, f"{ctx}: missing evidence_digest")


def verify_public_catalog(
    doc: dict[str, Any],
    *,
    expected_version: str | None = None,
    expected_file_sha256: str | None = None,
    raw_bytes: bytes | None = None,
) -> dict[str, Any]:
    """Verify public catalog schema, privacy boundary, uniqueness, and integrity."""
    require(isinstance(doc, dict), "public catalog must be a JSON object")
    require(doc.get("schema") == PUBLIC_SCHEMA, f"unsupported public catalog schema: {doc.get('schema')!r}")
    _scan_no_private_data(doc, "public_catalog")

    if expected_file_sha256 is not None:
        payload = raw_bytes if raw_bytes is not None else canonical_bytes(doc)
        actual_file = sha256_bytes(payload)
        require(
            actual_file == expected_file_sha256,
            f"public catalog file sha256 mismatch: expected {expected_file_sha256}, got {actual_file}",
        )

    integrity = doc.get("integrity")
    require(isinstance(integrity, dict), "public catalog missing integrity object")
    require(integrity.get("algorithm") == "sha256", "integrity.algorithm must be sha256")
    recorded = integrity.get("content_sha256")
    require(
        isinstance(recorded, str) and bool(re.fullmatch(r"[0-9a-f]{64}", recorded)),
        "integrity.content_sha256 invalid",
    )
    body = {k: v for k, v in doc.items() if k != "integrity"}
    recomputed = sha256_bytes(canonical_bytes(body))
    require(
        recomputed == recorded,
        f"public catalog content_sha256 mismatch: recorded {recorded}, recomputed {recomputed}",
    )

    require(set(doc) == {"schema", "integrity", "data_class", "release", "capabilities", "records"},
            "public catalog fields violate allowlist")
    require(set(integrity) == {"algorithm", "content_sha256"}, "unexpected integrity fields")
    require(doc["data_class"] in VALID_DATA_CLASSES, "invalid public data_class")
    release = doc["release"]
    require(isinstance(release, dict) and set(release) == {"version", "targets"}, "invalid release")
    targets = release["targets"]
    require(isinstance(targets, list) and targets, "missing release targets")
    target_keys = set()
    for target in targets:
        fields = ("target_os", "target_arch", "host")
        require(isinstance(target, dict) and set(target) == set(fields)
                and all(isinstance(v, str) and v.strip() for v in target.values()), "invalid target")
        key = tuple(target[f] for f in fields)
        require(key not in target_keys, f"duplicate target {key}")
        target_keys.add(key)
    caps = doc["capabilities"]
    require(isinstance(caps, list) and caps, "missing capabilities")
    keys = set()
    for i, cap in enumerate(caps):
        ctx = f"capabilities[{i}]"
        require(isinstance(cap, dict) and set(cap) == PUBLIC_CAPABILITY_ALLOWLIST,
                f"{ctx} fields violate allowlist")
        _check_labels(cap, ctx)
        require(cap["capability_key"] not in keys, f"{ctx}: duplicate capability")
        keys.add(cap["capability_key"])
        app = cap["app_id"]
        require(app is None or (isinstance(app, str) and app.strip()), f"{ctx}.app_id invalid")
        require(isinstance(cap["use_cases"], list), f"{ctx}.use_cases invalid")
        for uc in cap["use_cases"]:
            _validate_bilingual(uc, f"{ctx}.use_cases")
    version = release["version"]
    require(isinstance(version, str) and bool(version.strip()), "public catalog missing release.version")
    if expected_version is not None:
        require(
            version == expected_version,
            f"public catalog version mismatch: expected {expected_version!r}, got {version!r}",
        )

    seen: set[tuple[str, ...]] = set()
    records = doc.get("records")
    require(isinstance(records, list), "public catalog records must be a list")
    for idx, rec in enumerate(records):
        require(isinstance(rec, dict), f"records[{idx}] must be object")
        require(set(rec.keys()) == PUBLIC_RECORD_ALLOWLIST, f"records[{idx}] fields violate allowlist")
        require(rec["version"] == version, f"records[{idx}].version != release.version")
        _check_record(rec, f"records[{idx}]")
        require(rec["capability_key"] in keys, f"records[{idx}]: unknown capability")
        require((rec["target_os"], rec["target_arch"], rec["host"]) in target_keys,
                f"records[{idx}]: undeclared target")
        ident = _record_identity(rec)
        require(ident not in seen, f"duplicate record identity in public catalog: {ident}")
        seen.add(ident)
    _check_coverage(caps, records)
    return doc


def load_and_verify_public_catalog(
    path: Path,
    *,
    expected_version: str | None = None,
    expected_file_sha256: str | None = None,
) -> dict[str, Any]:
    require(path.is_file() and not path.is_symlink(), f"missing or linked catalog: {path}")
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CatalogValidationError(f"non-UTF-8 public catalog {path}: {exc}") from exc
    try:
        doc = json.loads(text, object_pairs_hook=_reject_duplicate_keys)
    except json.JSONDecodeError as exc:
        raise CatalogValidationError(f"invalid JSON in public catalog {path}: {exc}") from exc
    return verify_public_catalog(
        doc,
        expected_version=expected_version,
        expected_file_sha256=expected_file_sha256,
        raw_bytes=raw,
    )


def _stage(path: Path, data: bytes, cleanup: ExitStack) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.",
                                     suffix=".tmp", delete=False) as out:
        staged = Path(out.name)
        cleanup.callback(staged.unlink, missing_ok=True)
        out.write(data)
        out.flush()
        os.fsync(out.fileno())
    return staged


def _publish(input_path: Path, outputs: list[tuple[Path, bytes]]) -> None:
    """Single writer. Publish public JSON last; restore companions if a rename fails."""
    paths = {input_path.resolve()}
    for path, _ in outputs:
        require(not path.is_symlink() and (not path.exists() or path.is_file()),
                f"output must be a regular file: {path}")
        resolved = path.resolve()
        require(resolved not in paths, f"input and output paths must be distinct: {path}")
        require(not any(resolved in other.parents or other in resolved.parents for other in paths),
                f"one output cannot be a parent directory of another file: {path}")
        paths.add(resolved)
    with ExitStack() as cleanup:
        staged = [(path, _stage(path, data, cleanup)) for path, data in outputs]
        backups = {path: _stage(path, path.read_bytes(), cleanup) if path.exists() else None
                   for path, _ in staged[:-1]}
        replaced = []
        try:
            for path, new_file in staged:
                os.replace(new_file, path)
                replaced.append(path)
        except OSError:
            for path in reversed(replaced):
                if backups[path] is None:
                    path.unlink(missing_ok=True)
                else:
                    os.replace(backups[path], path)
            raise


def build_catalog_files(
    input_path: Path,
    public_out: Path,
    internal_out: Path | None = None,
    *,
    sha256_out: Path | None = None,
    allow_fixture: bool = False,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build catalog from input_path and atomically write outputs only after full validation."""
    raw = load_json_strict(input_path)
    pub, internal = build_catalog(raw, allow_fixture=allow_fixture)
    pub_bytes = canonical_bytes(pub)
    verify_public_catalog(
        pub,
        expected_version=pub["release"]["version"],
        expected_file_sha256=internal["public_catalog_file_sha256"],
        raw_bytes=pub_bytes,
    )
    outputs = []
    if internal_out is not None:
        outputs.append((internal_out, canonical_bytes(internal)))
    if sha256_out is not None:
        line = f"{internal['public_catalog_file_sha256']}  {public_out.name}\n"
        outputs.append((sha256_out, line.encode("utf-8")))
    outputs.append((public_out, pub_bytes))
    _publish(input_path, outputs)
    return pub, internal


# --- Data-driven consumer projections (no hardcoded capability lists) ---


def project_for_website(public_catalog: dict[str, Any]) -> dict[str, Any]:
    """Project verified public catalog for bilingual website (PLAN-1465)."""
    verify_public_catalog(public_catalog)
    version = public_catalog["release"]["version"]
    caps_by_key = {c["capability_key"]: c for c in public_catalog["capabilities"]}

    items: list[dict[str, Any]] = []
    for ckey in sorted(caps_by_key.keys()):
        cap = caps_by_key[ckey]
        recs = [r for r in public_catalog["records"] if r["capability_key"] == ckey]
        matrix: list[dict[str, Any]] = []
        all_limitations: set[str] = set()
        install_eligible = False
        for r in recs:
            all_limitations.update(r["limitations"])
            pkg = r["optional_package"]
            if pkg is not None and pkg.get("available") and pkg.get("artifact_ref"):
                install_eligible = True
            matrix.append({
                "access_mode": r["access_mode"],
                "contract_version": r["contract_version"],
                "delivery_model": r["delivery_model"],
                "host": r["host"],
                "interface_tier": r["interface_tier"],
                "limitations": list(r["limitations"]),
                "operation": r["operation"],
                "provider": r["provider"],
                "support_status": r["support_status"],
                "target_arch": r["target_arch"],
                "target_os": r["target_os"],
                "unsupported_reason": r["unsupported_reason"],
            })
        items.append({
            "anchor": f"cap-{ckey}",
            "app_id": cap["app_id"],
            "capability_key": ckey,
            "category": cap["category"],
            "delivery_model": cap["delivery_model"],
            "display_name": cap["display_name"],
            "install_button_allowed": install_eligible,
            "legacy_names": list(cap["legacy_names"]),
            "limitations": sorted(all_limitations),
            "matrix": matrix,
            "provider": cap["provider"],
            "studio_search_terms": list(cap["studio_search_terms"]),
            "summary": cap["summary"],
            "use_cases": list(cap["use_cases"]),
        })

    return {
        "content_sha256": public_catalog["integrity"]["content_sha256"],
        "data_class": public_catalog["data_class"],
        "items": items,
        "targets": list(public_catalog["release"]["targets"]),
        "version": version,
    }


def project_for_settings(
    public_catalog: dict[str, Any],
    *,
    target_os: str,
    target_arch: str,
    host: str,
) -> dict[str, Any]:
    """Project verified public catalog for local Settings / Desktop discovery (PLAN-115)."""
    verify_public_catalog(public_catalog)
    version = public_catalog["release"]["version"]
    caps_by_key = {c["capability_key"]: c for c in public_catalog["capabilities"]}

    entries: list[dict[str, Any]] = []
    for ckey in sorted(caps_by_key.keys()):
        cap = caps_by_key[ckey]
        matching = [
            r
            for r in public_catalog["records"]
            if r["capability_key"] == ckey
            and r["target_os"] == target_os
            and r["target_arch"] == target_arch
            and r["host"] == host
        ]
        statuses = sorted({r["support_status"] for r in matching})
        limitations = sorted({lim for r in matching for lim in r["limitations"]})
        reasons = sorted({r["unsupported_reason"] for r in matching if r["unsupported_reason"]})
        if "supported" in statuses:
            platform_support = "supported"
        elif "host_only" in statuses:
            platform_support = "host_only"
        elif "preview" in statuses:
            platform_support = "preview"
        elif "pending_verification" in statuses:
            platform_support = "pending_verification"
        elif "unsupported" in statuses or not matching:
            platform_support = "unsupported"
        else:
            platform_support = statuses[0]

        entries.append({
            "app_id": cap["app_id"],
            "capability_key": ckey,
            "category": cap["category"],
            "delivery_model": cap["delivery_model"],
            "display_name": cap["display_name"],
            "legacy_names": list(cap["legacy_names"]),
            "limitations": limitations,
            "operations": [
                {
                    "access_mode": r["access_mode"],
                    "contract_version": r["contract_version"],
                    "operation": r["operation"],
                    "provider": r["provider"],
                    "delivery_model": r["delivery_model"],
                    "interface_tier": r["interface_tier"],
                    "limitations": list(r["limitations"]),
                    "support_status": r["support_status"],
                    "unsupported_reason": r["unsupported_reason"],
                }
                for r in matching
            ],
            "platform_support": platform_support,
            "provider": cap["provider"],
            "studio_route": matching[0]["entry"]["studio_route"] if matching else f"capability/{ckey}",
            "unsupported_reasons": reasons,
        })

    return {
        "content_sha256": public_catalog["integrity"]["content_sha256"],
        "data_class": public_catalog["data_class"],
        "entries": entries,
        "target": {"host": host, "target_arch": target_arch, "target_os": target_os},
        "version": version,
    }


def project_for_studio(public_catalog: dict[str, Any]) -> dict[str, Any]:
    """Project verified public catalog for ACS Studio offline gallery (PLAN-001)."""
    verify_public_catalog(public_catalog)
    version = public_catalog["release"]["version"]
    caps_by_key = {c["capability_key"]: c for c in public_catalog["capabilities"]}

    gallery: list[dict[str, Any]] = []
    for ckey in sorted(caps_by_key.keys()):
        cap = caps_by_key[ckey]
        recs = [r for r in public_catalog["records"] if r["capability_key"] == ckey]
        search_tokens: set[str] = {
            ckey,
            cap["category"],
            cap["provider"],
            cap["display_name"]["en"],
            cap["display_name"]["zh"],
            *cap["legacy_names"],
            *cap["studio_search_terms"],
        }
        if cap["app_id"]:
            search_tokens.add(cap["app_id"])
        for r in recs:
            search_tokens.add(r["operation"])
            search_tokens.add(r["provider"])
            search_tokens.add(r["contract_version"])
            search_tokens.update(r["legacy_names"])
            search_tokens.update(r["studio_search_terms"])
            if r["optional_package"] is not None:
                search_tokens.add(r["optional_package"]["name"])

        gallery.append({
            "access_modes": sorted({r["access_mode"] for r in recs}),
            "app_id": cap["app_id"],
            "capability_key": ckey,
            "category": cap["category"],
            "delivery_model": cap["delivery_model"],
            "display_name": cap["display_name"],
            "legacy_names": list(cap["legacy_names"]),
            "limitations": sorted({lim for r in recs for lim in r["limitations"]}),
            "provider": cap["provider"],
            "records": [
                {
                    "access_mode": r["access_mode"],
                    "contract_version": r["contract_version"],
                    "provider": r["provider"],
                    "delivery_model": r["delivery_model"],
                    "entry": r["entry"],
                    "events_ref": r["events_ref"],
                    "examples": r["examples"],
                    "host": r["host"],
                    "interface_tier": r["interface_tier"],
                    "limitations": r["limitations"],
                    "operation": r["operation"],
                    "optional_package": r["optional_package"],
                    "params_ref": r["params_ref"],
                    "support_status": r["support_status"],
                    "target_arch": r["target_arch"],
                    "target_os": r["target_os"],
                    "unsupported_reason": r["unsupported_reason"],
                }
                for r in recs
            ],
            "search_tokens": sorted(search_tokens),
            "summary": cap["summary"],
        })

    return {
        "content_sha256": public_catalog["integrity"]["content_sha256"],
        "data_class": public_catalog["data_class"],
        "gallery": gallery,
        "targets": list(public_catalog["release"]["targets"]),
        "version": version,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build or verify ACS release catalog snapshots.")
    parser.add_argument("--input", type=Path, help="Release input JSON path")
    parser.add_argument("--public-out", type=Path, help="Public catalog output path")
    parser.add_argument("--internal-out", type=Path, help="Internal evidence manifest output path")
    parser.add_argument("--sha256-out", type=Path, help="Optional file to write public catalog SHA-256")
    parser.add_argument("--allow-fixture", action="store_true", help="Allow data_class=fixture inputs")
    parser.add_argument("--verify-public", type=Path, help="Verify an existing public catalog JSON")
    parser.add_argument("--expected-version", help="Expected release version when verifying")
    parser.add_argument("--expected-sha256", help="Expected file SHA-256 when verifying")
    parser.add_argument(
        "--project",
        choices=("website", "settings", "studio"),
        help="Emit consumer projection JSON to stdout from --verify-public",
    )
    parser.add_argument("--target-os", default="linux")
    parser.add_argument("--target-arch", default="arm64")
    parser.add_argument("--host", default="ace-desktop")
    args = parser.parse_args(argv)

    try:
        if args.verify_public:
            pub = load_and_verify_public_catalog(
                args.verify_public,
                expected_version=args.expected_version,
                expected_file_sha256=args.expected_sha256,
            )
            if args.project == "website":
                sys.stdout.buffer.write(canonical_bytes(project_for_website(pub)))
            elif args.project == "settings":
                sys.stdout.buffer.write(
                    canonical_bytes(
                        project_for_settings(
                            pub,
                            target_os=args.target_os,
                            target_arch=args.target_arch,
                            host=args.host,
                        )
                    )
                )
            elif args.project == "studio":
                sys.stdout.buffer.write(canonical_bytes(project_for_studio(pub)))
            else:
                print(
                    f"OK version={pub['release']['version']} "
                    f"capabilities={len(pub['capabilities'])} "
                    f"records={len(pub['records'])} "
                    f"content_sha256={pub['integrity']['content_sha256']}"
                )
            return 0

        if not args.input or not args.public_out:
            parser.error("either --verify-public or both --input and --public-out are required")

        pub, internal = build_catalog_files(
            args.input,
            args.public_out,
            args.internal_out,
            allow_fixture=args.allow_fixture,
            sha256_out=args.sha256_out,
        )
        print(
            f"BUILT version={pub['release']['version']} "
            f"capabilities={len(pub['capabilities'])} "
            f"records={len(pub['records'])} "
            f"file_sha256={internal['public_catalog_file_sha256']}"
        )
        return 0
    except (CatalogValidationError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
