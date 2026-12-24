#!/usr/bin/env python3
"""End-to-end documentation regeneration, docs.json wiring, parity verification, truth guards, and leak scanning."""

from __future__ import annotations

import argparse
import json
import os
import re
import runpy
import subprocess
import tempfile
from pathlib import Path
from typing import Any


def _run(cmd: list[str], *, cwd: Path, env: dict[str, str] | None = None) -> str:
    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)
    proc = subprocess.run(cmd, cwd=str(cwd), env=merged_env, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(
            f"Command failed ({proc.returncode}): {' '.join(cmd)}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
    return proc.stdout


# Public-surface truth and naming guards aligned with fwdi.site and cloud CI contracts.
# Note: sensitive customer/account/internal digests are enforced via fwdi-python's hashed scanner.
_FORBIDDEN_PUBLIC_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "AF-01 OpenShell GA claim",
        re.compile(r"dedicated\s+openshell\s+ga|openshell\s+default\s+ga|openshell\s+is\s+the\s+default", re.IGNORECASE),
    ),
    ("Withdrawn node SKU c4-highmem-64", re.compile(r"\bc4-highmem-64\b", re.IGNORECASE)),
    ("Retired public brand term", re.compile(r"\b(?:Forlex\s+Grid|Forlex\s+Labs|Axiom\s+Cloud)\b", re.IGNORECASE)),
    ("Internal platform/billing codename", re.compile(r"\b(?:Oikos|Lago|NOBYPASSRLS)\b")),
)


def _scan_docs_for_leaks(docs_root: Path, scanner_script: Path) -> list[str]:
    scanner = runpy.run_path(str(scanner_script))
    scan_text = scanner["scan_text"]
    violations: list[str] = []
    for path in sorted(docs_root.rglob("*")):
        if not path.is_file():
            continue
        if ".git" in path.parts or "node_modules" in path.parts:
            continue
        if path.suffix.lower() not in {".mdx", ".md", ".json", ".yml", ".yaml", ".py"}:
            continue
        rel = path.relative_to(docs_root).as_posix()
        text = path.read_text(encoding="utf-8", errors="ignore")
        violations.extend(scan_text(rel, text, is_python=path.suffix == ".py"))
        if path.suffix.lower() in {".mdx", ".md"} and rel != "README.md":
            for label, pattern in _FORBIDDEN_PUBLIC_PATTERNS:
                if pattern.search(text):
                    violations.append(f"{rel}: failed public-surface guard ({label})")
            if "docs.fwdi.ai" in text:
                violations.append(f"{rel}: stale docs.fwdi.ai URL found (use canonical https://fwdi.ai/docs)")
    return violations


# Permanent 308 redirects preserving SEO authority for all 29 legacy `fwdi.ai/docs/*` URLs
# plus backwards-compatible redirects for the initial v1 Mintlify `/guides/pillars/*` paths.
LEGACY_FWDI_SITE_REDIRECTS: list[dict[str, str]] = [
    {"source": "/get-started", "destination": "/guides/quickstart"},
    {"source": "/concepts", "destination": "/guides/quickstart"},
    {"source": "/forward-cli", "destination": "/cli/overview"},
    {"source": "/typescript-sdk", "destination": "/sdk/typescript/overview"},
    {"source": "/rust-sdk-and-cli", "destination": "/sdk/rust/overview"},
    {"source": "/service-accounts", "destination": "/guides/authentication"},
    {"source": "/errors", "destination": "/guides/errors-and-retries"},
    {"source": "/kubernetes-operator", "destination": "/guides/kubernetes-operator"},
    {"source": "/connect", "destination": "/guides/coding-agents"},
    {"source": "/agentic-os", "destination": "/guides/agent-factory/overview"},
    {"source": "/governance", "destination": "/guides/agent-factory/governance"},
    {"source": "/projects", "destination": "/guides/agent-factory/reimaginer"},
    {"source": "/openai-compatibility", "destination": "/guides/inference/overview"},
    {"source": "/models", "destination": "/guides/inference/overview"},
    {"source": "/smart-router", "destination": "/guides/inference/run-modes-and-routing"},
    {"source": "/run-modes", "destination": "/guides/inference/run-modes-and-routing"},
    {"source": "/detection", "destination": "/guides/inference/detection"},
    {"source": "/training", "destination": "/guides/model-factory/overview"},
    {"source": "/training-rl", "destination": "/guides/model-factory/rl-and-rollouts"},
    {"source": "/agent-rl", "destination": "/guides/model-factory/rl-and-rollouts"},
    {"source": "/rl-rollouts", "destination": "/guides/model-factory/rl-and-rollouts"},
    {"source": "/environments-and-verifiers", "destination": "/guides/model-factory/verifiers-and-evals"},
    {"source": "/evaluation", "destination": "/guides/model-factory/verifiers-and-evals"},
    {"source": "/sandboxes", "destination": "/guides/model-factory/sandboxes-and-traces"},
    {"source": "/traces", "destination": "/guides/model-factory/sandboxes-and-traces"},
    {"source": "/elastic-yield", "destination": "/guides/compute/on-demand-and-elastic-yield"},
    {"source": "/billing", "destination": "/guides/billing-and-procurement"},
    {"source": "/purchasing", "destination": "/guides/billing-and-procurement"},
    {"source": "/evidence-and-procurement", "destination": "/guides/billing-and-procurement"},
    {"source": "/guides/pillars/agents", "destination": "/guides/agent-factory/overview"},
    {"source": "/guides/pillars/model-factory", "destination": "/guides/model-factory/overview"},
    {"source": "/guides/pillars/inference", "destination": "/guides/inference/overview"},
    {"source": "/guides/pillars/compute", "destination": "/guides/compute/dedicated-clusters"},
]


def _build_docs_json(docs_root: Path) -> dict[str, Any]:
    cli_nav = json.loads((docs_root / "cli" / "_nav.json").read_text(encoding="utf-8"))
    py_sdk_nav = json.loads((docs_root / "sdk" / "python" / "_nav.json").read_text(encoding="utf-8"))

    return {
        "$schema": "https://mintlify.com/docs.json",
        "theme": "mint",
        "name": "Forward Intelligence Docs",
        "description": "Adapt models. Put agents to work. Developer documentation for Agent Factory, Model Factory, Inference, and Compute.",
        "seo": {
            "indexing": "navigable",
            "metatags": {
                "canonical": "https://fwdi.ai/docs",
                "og:site_name": "Forward Intelligence Docs",
            },
        },
        "redirects": LEGACY_FWDI_SITE_REDIRECTS,
        "colors": {
            "primary": "#0C6DFF",
            "light": "#2A7EFF",
            "dark": "#1862DC",
        },
        "favicon": "/favicon.svg",
        "logo": {
            "light": "/logo/light.svg",
            "dark": "/logo/dark.svg",
            "href": "https://fwdi.ai",
        },
        "navbar": {
            "links": [
                {"label": "Console", "href": "https://console.fwdi.ai"},
                {"label": "Status", "href": "https://fwdi.ai/status"},
                {"label": "GitHub", "href": "https://github.com/fwdi-ai"},
            ],
            "primary": {
                "type": "button",
                "label": "Open Console",
                "href": "https://console.fwdi.ai",
            },
        },
        "contextual": {
            "options": [
                "copy",
                "view",
                "chatgpt",
                "claude",
                "mcp",
                "download-spec",
            ]
        },
        "navigation": {
            "tabs": [
                {
                    "tab": "Guides",
                    "groups": [
                        {
                            "group": "Get Started",
                            "pages": [
                                "index",
                                "guides/quickstart",
                                "guides/authentication",
                                "guides/local-emulator",
                                "guides/coding-agents",
                            ],
                        },
                        {
                            "group": "Agent Factory",
                            "pages": [
                                "guides/agent-factory/overview",
                                "guides/agent-factory/architect-and-studio",
                                "guides/agent-factory/managed-agents-and-packs",
                                "guides/agent-factory/reimaginer",
                                "guides/agent-factory/governance",
                            ],
                        },
                        {
                            "group": "Model Factory",
                            "pages": [
                                "guides/model-factory/overview",
                                "guides/model-factory/verifiers-and-evals",
                                "guides/model-factory/rl-and-rollouts",
                                "guides/model-factory/sandboxes-and-traces",
                            ],
                        },
                        {
                            "group": "Inference",
                            "pages": [
                                "guides/inference/overview",
                                "guides/inference/run-modes-and-routing",
                                "guides/inference/detection",
                            ],
                        },
                        {
                            "group": "Compute",
                            "pages": [
                                "guides/compute/dedicated-clusters",
                                "guides/compute/on-demand-and-elastic-yield",
                            ],
                        },
                        {
                            "group": "Contracts, Security & Operations",
                            "pages": [
                                "guides/audit-logs",
                                "guides/errors-and-retries",
                                "guides/kubernetes-operator",
                                "guides/billing-and-procurement",
                            ],
                        },
                    ],
                },
                {
                    "tab": "CLI Reference",
                    "groups": cli_nav,
                },
                {
                    "tab": "SDK Reference",
                    "groups": [
                        {
                            "group": "Overview",
                            "pages": ["sdk/overview"],
                        },
                        {
                            "group": "Python SDK (fwdi)",
                            "pages": py_sdk_nav,
                        },
                        {
                            "group": "TypeScript SDK (@fwdi/sdk)",
                            "pages": [
                                "sdk/typescript/overview",
                                "sdk/typescript/client",
                                "sdk/typescript/auth-and-errors",
                                "sdk/typescript/types",
                            ],
                        },
                        {
                            "group": "Rust SDK (fwdi / fwdi-client)",
                            "pages": [
                                "sdk/rust/overview",
                                "sdk/rust/client",
                                "sdk/rust/auth-and-errors",
                            ],
                        },
                    ],
                },
                {
                    "tab": "API Reference",
                    "groups": [
                        {
                            "group": "Overview",
                            "pages": ["api-reference/overview"],
                        },
                        {
                            "group": "Inference API (api.fwdi.ai)",
                            "openapi": "openapi/inference.openapi.json",
                        },
                        {
                            "group": "Agent Factory API (api.fwdi.ai)",
                            "openapi": "openapi/agent.openapi.json",
                        },
                        {
                            "group": "Control Plane API (bff.fwdi.ai)",
                            "openapi": "openapi/grid.openapi.json",
                        },
                    ],
                },
            ]
        },
        "footer": {
            "socials": {
                "github": "https://github.com/fwdi-ai",
                "x": "https://x.com/forlexai",
                "linkedin": "https://www.linkedin.com/company/forlex-ai",
            }
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Regenerate CLI, SDK, and OpenAPI docs into fwdi-docs.")
    parser.add_argument("--fwdi-python", type=Path, required=True, help="Path to fwdi-python checkout.")
    parser.add_argument("--fwdi-rs", type=Path, required=True, help="Path to fwdi-rs checkout.")
    parser.add_argument("--fwdi-typescript", type=Path, required=True, help="Path to fwdi-typescript checkout.")
    parser.add_argument("--fwdi-openapi", type=Path, required=True, help="Path to fwdi-openapi checkout.")
    args = parser.parse_args()

    docs_root = Path(__file__).resolve().parents[1]
    cargo_env = {"PATH": f"{Path.home() / '.cargo' / 'bin'}:{os.environ.get('PATH', '')}"}

    with tempfile.TemporaryDirectory() as tmp:
        rust_schema_path = Path(tmp) / "cli-schema.rust.json"
        print("1. Exporting Rust clap CLI schema...")
        rust_schema_json = _run(
            ["cargo", "run", "--quiet", "-p", "fwdi-cli", "--", "_cli-schema"],
            cwd=args.fwdi_rs,
            env=cargo_env,
        )
        rust_schema_path.write_text(rust_schema_json, encoding="utf-8")

        print("2. Generating per-group CLI reference MDX (Python + Rust matrix)...")
        _run(
            [
                "uv",
                "run",
                "python",
                "scripts/generate_cli_docs.py",
                "--out",
                str(docs_root / "cli"),
                "--rust-schema",
                str(rust_schema_path),
            ],
            cwd=args.fwdi_python,
        )

        print("3. Generating Python SDK reference MDX...")
        _run(
            [
                "uv",
                "run",
                "python",
                "scripts/generate_sdk_docs.py",
                "--out",
                str(docs_root / "sdk" / "python"),
            ],
            cwd=args.fwdi_python,
        )

        print("4. Generating TypeScript SDK reference MDX...")
        _run(
            [
                "node",
                "scripts/generate-sdk-docs.mjs",
                "--out",
                str(docs_root / "sdk" / "typescript"),
            ],
            cwd=args.fwdi_typescript,
        )

        print("5. Generating Rust SDK reference MDX...")
        _run(
            [
                "python3",
                "scripts/generate_rust_sdk_docs.py",
                "--out",
                str(docs_root / "sdk" / "rust"),
            ],
            cwd=args.fwdi_rs,
        )

        print("6. Filtering & syncing OpenAPI 3.1 specs...")
        _run(
            [
                "python3",
                str(docs_root / "scripts" / "sync_openapi.py"),
                "--source",
                str(args.fwdi_openapi / "public" / "v1"),
                "--out",
                str(docs_root / "openapi"),
            ],
            cwd=docs_root,
        )

        print("7. Writing docs.json...")
        docs_json = _build_docs_json(docs_root)
        (docs_root / "docs.json").write_text(json.dumps(docs_json, indent=2) + "\n", encoding="utf-8")

        # Remove internal _nav.json helper files so Mintlify does not serve them as public JSON artifacts.
        for helper in (docs_root / "cli" / "_nav.json", docs_root / "sdk" / "python" / "_nav.json"):
            if helper.is_file():
                helper.unlink()

        print("8. Running public OSS leak & truth guards across fwdi-docs...")
        leaks = _scan_docs_for_leaks(docs_root, args.fwdi_python / "scripts" / "scan_dist_artifacts.py")
        if leaks:
            raise RuntimeError("Leakage or truth-guard violation detected in fwdi-docs:\n" + "\n".join(leaks))

        print("9. Running executable CLI docs-parity gate across fwdi-docs...")
        parity_out = _run(
            [
                "uv",
                "run",
                "python",
                "scripts/check_docs_parity.py",
                "--docs-dir",
                str(docs_root),
            ],
            cwd=args.fwdi_python,
        )
        parity_data = json.loads(parity_out)
        print(
            f"   docs-parity OK: {parity_data['commandsChecked']} commands checked, "
            f"{parity_data['failedCount']} failures, aliases={parity_data['aliasesObserved']}"
        )

    print("All docs synced and verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
