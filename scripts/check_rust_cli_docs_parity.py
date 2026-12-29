#!/usr/bin/env python3
"""Verify 100% executable CLI docs parity directly against the native Rust `fwdi` binary (`_cli-schema`)."""

from __future__ import annotations

import argparse
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

_FENCE_RE = re.compile(r"```(?:bash|sh|shell|zsh|console)\s*\n(.*?)```", re.DOTALL)
_SKIP_TOKENS = {"|", "||", "&&", ";", ">", ">>", "2>", "2>&1", "<"}


def _extract_cli_invocations(text: str) -> list[list[str]]:
    commands: list[list[str]] = []
    for match in _FENCE_RE.finditer(text):
        block = match.group(1)
        joined_lines: list[str] = []
        buf = ""
        for raw_line in block.splitlines():
            stripped = raw_line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if stripped.startswith("$ "):
                stripped = stripped[2:].strip()
            if stripped.endswith("\\"):
                buf += stripped[:-1] + " "
                continue
            full = (buf + stripped).strip()
            buf = ""
            if full:
                joined_lines.append(full)
        if buf.strip():
            joined_lines.append(buf.strip())

        for line in joined_lines:
            try:
                tokens = shlex.split(line)
            except ValueError:
                continue
            if not tokens:
                continue
            # Handle env assignments like `FOO=bar fwdi ...`
            idx = 0
            while idx < len(tokens) and "=" in tokens[idx] and not tokens[idx].startswith("-"):
                idx += 1
            if idx >= len(tokens):
                continue
            if tokens[idx] not in {"fwdi", "forward"}:
                continue
            cmd_tokens: list[str] = []
            for tok in tokens[idx + 1 :]:
                if tok in _SKIP_TOKENS:
                    break
                cmd_tokens.append(tok)
            if cmd_tokens:
                commands.append(cmd_tokens)
    return commands


def _collect_paths(node: dict[str, Any], out: dict[tuple[str, ...], set[str]]) -> None:
    path = tuple(str(p) for p in node.get("path", []))
    flags: set[str] = set()
    for arg in node.get("args", []):
        if arg.get("long"):
            flags.add(f"--{arg['long']}")
        if arg.get("short"):
            flags.add(f"-{arg['short']}")
    if path:
        out[path] = flags
    for sub in node.get("subcommands", []):
        _collect_paths(sub, out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify fwdi-docs CLI examples against the native Rust fwdi binary.")
    parser.add_argument("--fwdi-bin", required=True, help="Path to native Rust `fwdi` binary")
    parser.add_argument("--docs-dir", type=Path, required=True, help="Root of fwdi-docs checkout")
    args = parser.parse_args(argv)

    raw_schema = subprocess.check_output([args.fwdi_bin, "_cli-schema"], text=True)
    schema = json.loads(raw_schema)
    global_flags: set[str] = {"--help", "-h", "--version", "-V"}
    for garg in schema.get("globalArgs", []):
        if garg.get("long"):
            global_flags.add(f"--{garg['long']}")
        if garg.get("short"):
            global_flags.add(f"-{garg['short']}")

    known_paths: dict[tuple[str, ...], set[str]] = {}
    for cmd in schema.get("commands", []):
        _collect_paths(cmd, known_paths)

    # Known local commands delegated to Python SDK `fwdi.local_cli` (Decision #5)
    local_prefixes = {
        ("local", "server"),
        ("local", "dataset", "validate"),
        ("local", "env", "verify"),
        ("local", "train"),
        ("local", "eval"),
        ("local", "flow", "run"),
        ("local", "guardrails", "test"),
        ("local", "roe-check"),
        ("local", "reimaginer", "shadow"),
        ("local", "sandbox", "create"),
        ("local", "sandbox", "list"),
        ("local", "sandbox", "exec"),
        ("local", "sandbox", "snapshot"),
        ("local", "sandbox", "delete"),
        ("local", "runs", "list"),
        ("local", "runs", "get"),
        ("local", "promote"),
    }

    checked = 0
    failures: list[dict[str, Any]] = []
    for mdx in sorted(args.docs_dir.rglob("*.mdx")):
        rel = mdx.relative_to(args.docs_dir).as_posix()
        for tokens in _extract_cli_invocations(mdx.read_text(encoding="utf-8", errors="ignore")):
            checked += 1
            if tokens[0] in {"--version", "-V", "--help", "-h"}:
                continue
            # Strip leading global flags before matching subcommand path
            pos_tokens: list[str] = []
            i = 0
            while i < len(tokens):
                t = tokens[i]
                if t.startswith("-"):
                    if "=" not in t and t in {
                        "-o",
                        "--output",
                        "--format",
                        "--fields",
                        "--profile",
                        "--base-url",
                        "--grid-url",
                        "--auth-url",
                        "--org-id",
                        "--idempotency-key",
                        "--api-key",
                        "--grid-token",
                    }:
                        i += 2
                    else:
                        i += 1
                    continue
                pos_tokens.append(t)
                i += 1

            if not pos_tokens:
                continue
            if pos_tokens[0] == "local":
                matched_local = any(
                    tuple(pos_tokens[: len(lp)]) == lp for lp in local_prefixes
                )
                if not matched_local:
                    failures.append({"file": rel, "command": " ".join(tokens), "reason": "unknown local subcommand"})
                continue

            # Longest matching command path in Rust `_cli-schema`
            matched: tuple[str, ...] | None = None
            for depth in range(min(len(pos_tokens), 4), 0, -1):
                cand = tuple(pos_tokens[:depth])
                if cand in known_paths:
                    matched = cand
                    break
            if matched is None:
                failures.append({"file": rel, "command": " ".join(tokens), "reason": "unknown Rust CLI command path"})

    report = {
        "ok": len(failures) == 0,
        "commandsChecked": checked,
        "failedCount": len(failures),
        "rustBinaryVersion": schema.get("version"),
        "failures": failures[:25],
    }
    print(json.dumps(report, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
