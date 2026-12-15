#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Deterministic checks for a Prompt Foundry run/package directory.

Usage:
    python checks/run_checks.py --help
    python checks/run_checks.py <run_dir>

Checks (stdlib only):
  * BRIEF.md, EVAL.md, manifest.json exist;
  * manifest files exist relative to <run_dir>;
  * every T-id in BRIEF.md appears in EVAL.md;
  * no obvious standalone placeholder lines (TODO/TBD/FIXME/XXX/待补充);
  * at least one listed deliverable file is non-empty.

Exit code 0 = all checks passed; 1 = one or more findings; 2 = usage error.
This checker validates structure/provenance, not the semantic quality of the work.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

PLACEHOLDER_RE = re.compile(
    r"(?m)^\s*(?:[-*+]\s+|\d+\.\s+)?(?:TODO|TBD|FIXME|XXX|待补充)\s*$"
)
TID_RE = re.compile(r"\bT\d+\b")
SKIP_DIRS = {".git", "__pycache__", ".venv", "node_modules"}
META_FILES = {"BRIEF.md", "EVAL.md", "manifest.json"}


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def collect_placeholders(root: Path) -> list[str]:
    hits: list[str] = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        if p.suffix.lower() not in {".md", ".txt", ".json", ".py", ".yml", ".yaml"}:
            continue
        try:
            text = read_text(p)
        except OSError:
            continue
        for m in PLACEHOLDER_RE.finditer(text):
            line = text.count("\n", 0, m.start()) + 1
            hits.append(f"{p.relative_to(root)}:{line}")
    return hits


def load_manifest_files(root: Path, manifest: dict) -> tuple[list[Path], list[str]]:
    """Return resolved manifest entries and structural errors."""
    errors: list[str] = []
    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        return [], ["manifest.json must contain a non-empty 'files' array"]
    resolved: list[Path] = []
    for item in files:
        if isinstance(item, str):
            rel = item
        elif isinstance(item, dict) and isinstance(item.get("path"), str):
            rel = item["path"]
        else:
            errors.append(f"manifest files[] entry must be a path string or {{'path': ...}}: {item!r}")
            continue
        if not rel.strip():
            errors.append("manifest contains an empty file path")
            continue
        path = (root / rel).resolve()
        try:
            path.relative_to(root.resolve())
        except ValueError:
            errors.append(f"manifest path escapes run_dir: {rel}")
            continue
        if not path.exists():
            errors.append(f"manifest entry does not exist: {rel}")
        else:
            resolved.append(path)
    return resolved, errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Deterministic checks for a Prompt Foundry delivery directory."
    )
    parser.add_argument(
        "run_dir",
        nargs="?",
        default=".",
        help="delivery/run directory to check (default: current directory)",
    )
    args = parser.parse_args(argv)
    root = Path(args.run_dir).resolve()
    errors: list[str] = []
    stats: dict = {}

    if not root.is_dir():
        errors.append(f"run_dir is not a directory: {root}")
        print(json.dumps({"ok": False, "run_dir": str(root), "errors": errors, "stats": stats}, ensure_ascii=False, indent=2))
        return 1

    # Required meta files.
    for name in ("BRIEF.md", "EVAL.md", "manifest.json"):
        if not (root / name).is_file():
            errors.append(f"missing required file: {name}")

    manifest: dict = {}
    manifest_path = root / "manifest.json"
    if manifest_path.is_file():
        try:
            manifest = json.loads(read_text(manifest_path))
        except json.JSONDecodeError as exc:
            errors.append(f"manifest.json is not valid JSON: {exc}")
            manifest = {}
        if not isinstance(manifest, dict):
            errors.append("manifest.json must contain a JSON object")
            manifest = {}

    listed, manifest_errors = load_manifest_files(root, manifest)
    errors.extend(manifest_errors)
    stats["listed_files"] = len(listed)
    stats["non_meta_listed_files"] = sum(1 for p in listed if p.name not in META_FILES)

    # T-id coverage between BRIEF and EVAL.
    brief = root / "BRIEF.md"
    ev = root / "EVAL.md"
    tids: set[str] = set()
    if brief.is_file():
        tids = set(TID_RE.findall(read_text(brief)))
        if not tids:
            errors.append("BRIEF.md contains no T-id (expected at least T1)")
    else:
        errors.append("cannot read acceptance T-ids: BRIEF.md is missing")
    if ev.is_file() and tids:
        ev_text = read_text(ev)
        missing = sorted(t for t in tids if t not in ev_text)
        if missing:
            errors.append(f"EVAL.md does not mention acceptance ids: {', '.join(missing)}")
    elif not ev.is_file():
        errors.append("cannot verify T-id results: EVAL.md is missing")

    # Placeholders.
    hits = collect_placeholders(root)
    if hits:
        errors.append("standalone placeholder lines found: " + ", ".join(hits[:20]))

    # At least one non-meta, non-empty listed deliverable.
    non_meta_nonempty = 0
    for p in listed:
        if p.name in META_FILES or not p.is_file():
            continue
        try:
            if p.stat().st_size > 0:
                non_meta_nonempty += 1
        except OSError:
            pass
    if non_meta_nonempty == 0:
        errors.append("manifest lists no non-empty deliverable file besides the meta files")
    stats["nonempty_listed_deliverables"] = non_meta_nonempty

    result = {
        "ok": not errors,
        "run_dir": str(root),
        "errors": errors,
        "stats": stats,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
