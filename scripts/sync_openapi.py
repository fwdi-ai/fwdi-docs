#!/usr/bin/env python3
"""Filter and sync sanitized OpenAPI 3.1 specifications from `fwdi-ai/fwdi-openapi` into Mintlify."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

# Seven Dedicated Cluster Day-2 routes that currently return HTTP 501 in production (TEST-gated).
UNPROVISIONED_501_ROUTES: frozenset[tuple[str, str]] = frozenset(
    {
        ("post", "/v1/clusters/{cluster_id}/lustre/resize"),
        ("post", "/v1/clusters/{cluster_id}/swap-generation"),
        ("post", "/v1/clusters/{cluster_id}/self-heal"),
        ("post", "/v1/clusters/{cluster_id}/storage/s3-mounts"),
        ("post", "/v1/clusters/{cluster_id}/storage/s3-mounts/{mount_id}/verify"),
        ("post", "/v1/clusters/{cluster_id}/private-links"),
        ("post", "/v1/clusters/{cluster_id}/private-links/{link_id}/verify"),
    }
)

_HTTP_METHODS: frozenset[str] = frozenset(
    {"get", "post", "put", "patch", "delete", "head", "options", "trace"}
)


_INTERNAL_SCHEMA_PROPERTY_PREFIXES: tuple[str, ...] = ("plane2b_",)


def _strip_internal_schema_properties(node: Any) -> int:
    """Recursively strip internal orchestration properties (e.g. `plane2b_*`) from OpenAPI schemas."""
    removed = 0
    if isinstance(node, dict):
        props = node.get("properties")
        if isinstance(props, dict):
            for key in list(props.keys()):
                if key.startswith(_INTERNAL_SCHEMA_PROPERTY_PREFIXES):
                    del props[key]
                    removed += 1
            req = node.get("required")
            if isinstance(req, list):
                node["required"] = [
                    r for r in req if not (isinstance(r, str) and r.startswith(_INTERNAL_SCHEMA_PROPERTY_PREFIXES))
                ]
        for value in node.values():
            removed += _strip_internal_schema_properties(value)
    elif isinstance(node, list):
        for item in node:
            removed += _strip_internal_schema_properties(item)
    return removed


def _filter_spec(
    raw: dict[str, Any],
    *,
    exclude_paths: set[str] | None = None,
    strip_unprovisioned: bool = True,
) -> tuple[dict[str, Any], dict[str, int]]:
    doc = json.loads(json.dumps(raw))
    paths_out: dict[str, Any] = {}
    stats = {
        "kept": 0,
        "dropped_internal": 0,
        "dropped_501": 0,
        "dropped_duplicate": 0,
        "stripped_internal_props": 0,
    }

    for path, methods in doc.get("paths", {}).items():
        if not isinstance(methods, dict):
            continue
        if exclude_paths and path in exclude_paths:
            stats["dropped_duplicate"] += sum(1 for k in methods if k.lower() in _HTTP_METHODS)
            continue
        if "/_internal" in path:
            stats["dropped_internal"] += sum(1 for k in methods if k.lower() in _HTTP_METHODS)
            continue

        kept_methods: dict[str, Any] = {}
        for key, value in methods.items():
            method_lower = key.lower()
            if method_lower not in _HTTP_METHODS:
                kept_methods[key] = value
                continue
            if not isinstance(value, dict):
                continue
            if value.get("x-fwdi-stability") == "internal":
                stats["dropped_internal"] += 1
                continue
            if strip_unprovisioned and (method_lower, path) in UNPROVISIONED_501_ROUTES:
                stats["dropped_501"] += 1
                continue
            # Ensure every operation has a clean summary for Mintlify sidebar rendering.
            if not value.get("summary"):
                op_id = str(value.get("operationId") or f"{method_lower} {path}")
                value["summary"] = op_id.replace("_", " ").strip()
            kept_methods[key] = value
            stats["kept"] += 1

        if any(k.lower() in _HTTP_METHODS for k in kept_methods):
            paths_out[path] = kept_methods

    doc["paths"] = paths_out
    # Remove orphan tags with no remaining operations.
    used_tags: set[str] = set()
    for methods in paths_out.values():
        for key, op in methods.items():
            if key.lower() in _HTTP_METHODS and isinstance(op, dict):
                used_tags.update(str(t) for t in op.get("tags", []))
    if isinstance(doc.get("tags"), list):
        doc["tags"] = [t for t in doc["tags"] if isinstance(t, dict) and t.get("name") in used_tags]
    stats["stripped_internal_props"] = _strip_internal_schema_properties(doc)
    return doc, stats


def sync_openapi_specs(source_dir: Path, out_dir: Path, *, partner_dir: Path | None = None) -> dict[str, Any]:
    """Filter inference, grid, identity, and partner OpenAPI 3.1 specs into `out_dir`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    inference_raw = json.loads((source_dir / "inference.openapi.json").read_text(encoding="utf-8"))
    grid_raw = json.loads((source_dir / "grid.openapi.json").read_text(encoding="utf-8"))

    inference_doc, inference_stats = _filter_spec(inference_raw)
    grid_doc, grid_stats = _filter_spec(grid_raw, strip_unprovisioned=True)

    outputs: dict[str, tuple[dict[str, Any], dict[str, int]]] = {
        "inference.openapi.json": (inference_doc, inference_stats),
        "grid.openapi.json": (grid_doc, grid_stats),
    }

    identity_path = source_dir / "identity.openapi.json"
    if identity_path.is_file():
        identity_raw = json.loads(identity_path.read_text(encoding="utf-8"))
        outputs["identity.openapi.json"] = _filter_spec(identity_raw, strip_unprovisioned=False)

    resolved_partner = partner_dir or (source_dir.parent.parent / "partner" / "v1")
    partner_path = resolved_partner / "partner.openapi.json"
    if partner_path.is_file():
        partner_raw = json.loads(partner_path.read_text(encoding="utf-8"))
        outputs["partner.openapi.json"] = _filter_spec(partner_raw, strip_unprovisioned=False)

    # Remove retired empty agent.openapi.json if still present.
    retired_agent = out_dir / "agent.openapi.json"
    if retired_agent.exists():
        retired_agent.unlink()

    summary: dict[str, Any] = {}
    for filename, (doc, stats) in outputs.items():
        target = out_dir / filename
        target.write_text(json.dumps(doc, indent=2, sort_keys=False) + "\n", encoding="utf-8")
        summary[filename] = stats
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync and filter public OpenAPI 3.1 specs for Mintlify.")
    parser.add_argument(
        "--source",
        type=Path,
        required=True,
        help="Path to fwdi-openapi/public/v1 directory.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "openapi",
        help="Output directory inside fwdi-docs (default: ./openapi).",
    )
    args = parser.parse_args()
    summary = sync_openapi_specs(args.source, args.out)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
