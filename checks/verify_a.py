#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Validate the Prompt Foundry Bootstrapper (A) workspace itself.

Usage:
    python checks/verify_a.py [--json] [--help]

This checks A's own progressive-disclosure structure, required assets, entry
budgets, module headers, seed index, paper count, and that the template checker
works on valid/invalid fixtures. It does not and cannot prove that A's generated
B is good; run checks/verify_b.py after executing A.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MONOLITH_NAMES = {"PROMPT.md", "SYSTEM.md", "MASTER_PROMPT.md", "BUILDER_PROMPT.md", "PROMPT_FULL.md"}
REQUIRED_ROOT = ["AGENTS.md", "ROUTER.md", "README.md", "DESIGN.md", "manifest.json"]
REQUIRED_MODULES = [
    "modules/00-builder-contract.md",
    "modules/10-build-b.md",
    "modules/20-verify-repair.md",
    "modules/30-handoff.md",
    "modules/40-recovery.md",
]
REQUIRED_SEEDS = [
    "seed/INDEX.md",
    "seed/00-nested-goal.md",
    "seed/01-b-contract.md",
    "seed/02-architecture.md",
    "seed/03-paper-synthesis.md",
    "seed/04-b-acceptance.md",
    "seed/05-test-cases.md",
    "seed/06-external-patterns.md",
    "seed/sources/A-programming-gradient.md",
    "seed/sources/B-evolution-meta.md",
    "seed/sources/C-composition-memory.md",
    "seed/sources/D-latent-geometry.md",
]
REQUIRED_TEMPLATES = [
    "templates/B_MODULE_HEADER.md",
    "templates/B_AGENTS.md.template",
    "templates/B_INDEX.md.template",
    "templates/B_BRIEF.md.template",
    "templates/B_EVAL.md.template",
    "templates/B_MANIFEST.json.template",
    "templates/B_RUN_CHECKS.py",
]
REQUIRED_CHECKS = ["checks/papers.json", "checks/verify_b.py", "checks/verify_a.py"]
PLACEHOLDER_RE = re.compile(
    r"(?m)^\s*(?:[-*+]\s+|\d+\.\s+)?(?:TODO|TBD|FIXME|XXX|待补充)\s*$"
)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def check_template_checker(script: Path) -> tuple[bool, str]:
    """Run B_RUN_CHECKS.py template against valid/invalid fixtures."""
    python = sys.executable
    with tempfile.TemporaryDirectory(prefix="pf_verify_a_") as tmp:
        base = Path(tmp)
        valid = base / "valid"
        valid.mkdir()
        (valid / "BRIEF.md").write_text("# BRIEF\n\n- T1: report exists\n", encoding="utf-8")
        (valid / "EVAL.md").write_text("# EVAL\n\n- T1: 通过\n", encoding="utf-8")
        (valid / "report.md").write_text("# Report\n\nok\n", encoding="utf-8")
        (valid / "manifest.json").write_text(
            json.dumps({"files": ["BRIEF.md", "EVAL.md", "report.md"]}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        try:
            h = subprocess.run([python, str(script), "--help"], cwd=str(ROOT), capture_output=True, text=True, timeout=20)
        except Exception as exc:  # noqa: BLE001
            return False, f"--help error: {exc}"
        if h.returncode != 0:
            return False, f"--help exited {h.returncode}"
        v = subprocess.run([python, str(script), str(valid)], cwd=str(ROOT), capture_output=True, text=True, timeout=20)
        if v.returncode != 0:
            return False, f"valid fixture failed: {(v.stdout or v.stderr)[:400]}"
        invalid = base / "invalid"
        shutil.copytree(valid, invalid)
        (invalid / "report.md").unlink()
        i = subprocess.run([python, str(script), str(invalid)], cwd=str(ROOT), capture_output=True, text=True, timeout=20)
        if i.returncode == 0:
            return False, "invalid fixture unexpectedly passed"
        if not (i.stdout or i.stderr):
            return False, "invalid fixture failed without explanation"
        return True, "help/valid/invalid fixture checks passed"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate the Prompt Foundry Bootstrapper (A) workspace.")
    parser.add_argument("--json", action="store_true", help="emit JSON instead of a human report")
    args = parser.parse_args(argv)
    errors: list[str] = []
    rows: list[dict] = []

    def add(cid: str, name: str, ok: bool, detail: str) -> None:
        rows.append({"id": cid, "name": name, "ok": bool(ok), "detail": detail})
        if not ok:
            errors.append(f"{cid}: {detail}")

    required = REQUIRED_ROOT + REQUIRED_MODULES + REQUIRED_SEEDS + REQUIRED_TEMPLATES + REQUIRED_CHECKS
    missing = [rel for rel in required if not (ROOT / rel).is_file()]
    add("A01", "必需文件齐全", not missing, "all present" if not missing else "missing: " + ", ".join(missing))

    monoliths = sorted(
        str(p.relative_to(ROOT)) for p in ROOT.rglob("*") if p.is_file() and p.name in MONOLITH_NAMES
    )
    add("A02", "没有单一完整提示词文件", not monoliths, "none" if not monoliths else "found: " + ", ".join(monoliths))

    agents = ROOT / "AGENTS.md"
    router = ROOT / "ROUTER.md"
    if agents.is_file() and router.is_file():
        alen = len(read_text(agents))
        rlen = len(read_text(router))
        add("A03", "入口/路由预算", alen <= 2500 and rlen <= 3500 and alen + rlen <= 5000,
            f"AGENTS={alen}/2500, ROUTER={rlen}/3500, combined={alen + rlen}/5000")
    else:
        add("A03", "入口/路由预算", False, "AGENTS.md or ROUTER.md missing")

    header_errors: list[str] = []
    for rel in [m for m in REQUIRED_MODULES]:
        p = ROOT / rel
        if not p.is_file():
            continue
        head = "\n".join(read_text(p).splitlines()[:20])
        miss = [lbl for lbl in ("Load when", "Reads", "Produces") if not re.search(rf"{lbl}\s*[:：]", head, re.IGNORECASE)]
        if miss:
            header_errors.append(f"{rel} missing {','.join(miss)}")
    add("A04", "模块加载头", not header_errors, "all present" if not header_errors else "; ".join(header_errors))

    router_text = read_text(router) if router.is_file() else ""
    missing_modules = [rel for rel in REQUIRED_MODULES if Path(rel).name not in router_text]
    add("A05", "ROUTER 覆盖全部模块", not missing_modules,
        "all listed" if not missing_modules else "not listed: " + ", ".join(missing_modules))
    add("A06", "ROUTER 含 seed/06", "seed/06-external-patterns.md" in router_text, "present" if "seed/06-external-patterns.md" in router_text else "missing")

    seed_index = read_text(ROOT / "seed/INDEX.md") if (ROOT / "seed/INDEX.md").is_file() else ""
    seed_names = [Path(p).name for p in REQUIRED_SEEDS if Path(p).name != "INDEX.md"]
    missing_seed_refs = [n for n in seed_names if n not in seed_index]
    add("A07", "seed/INDEX 覆盖种子", not missing_seed_refs,
        "all listed" if not missing_seed_refs else "not listed: " + ", ".join(missing_seed_refs))

    try:
        papers = json.loads(read_text(ROOT / "checks/papers.json"))
        add("A08", "论文清单 22 篇", len(papers) == 22, f"{len(papers)} entries")
    except Exception as exc:  # noqa: BLE001
        add("A08", "论文清单 22 篇", False, str(exc))

    # Placeholder lines in docs and seeds (templates are intentionally blank).
    placeholders: list[str] = []
    for p in ROOT.rglob("*.md"):
        if "templates" in p.parts:
            continue
        try:
            text = read_text(p)
        except OSError:
            continue
        for m in PLACEHOLDER_RE.finditer(text):
            placeholders.append(str(p.relative_to(ROOT)))
            break
    add("A09", "文档无残留占位", not placeholders, "none" if not placeholders else "found in: " + ", ".join(placeholders[:10]))

    # The template checker and the B verifier should at least compile and expose --help.
    for rel, cid in (("templates/B_RUN_CHECKS.py", "A10"), ("checks/verify_b.py", "A11")):
        p = ROOT / rel
        if not p.is_file():
            add(cid, f"{rel} 可运行", False, "missing")
            continue
        try:
            h = subprocess.run([sys.executable, str(p), "--help"], cwd=str(ROOT), capture_output=True, text=True, timeout=20)
            add(cid, f"{rel} 可运行", h.returncode == 0, f"--help exit {h.returncode}")
        except Exception as exc:  # noqa: BLE001
            add(cid, f"{rel} 可运行", False, str(exc))

    template_checker = ROOT / "templates/B_RUN_CHECKS.py"
    if template_checker.is_file():
        ok, detail = check_template_checker(template_checker)
        add("A12", "模板检查器通过有效/无效 fixture", ok, detail)

    # External pattern seed should point at sources, not silently become paper evidence.
    ext = ROOT / "seed/06-external-patterns.md"
    if ext.is_file():
        t = read_text(ext)
        ok = ("https://" in t) and ("Agent Skills" in t) and ("Cognition" in t)
        add("A13", "外部模式有来源", ok, "links present" if ok else "sources missing")
    else:
        add("A13", "外部模式有来源", False, "seed/06-external-patterns.md missing")

    # Companion manifest for harness adapters and deterministic tooling.
    manifest_path = ROOT / "manifest.json"
    if manifest_path.is_file():
        try:
            manifest = json.loads(read_text(manifest_path))
            manifest_errors: list[str] = []
            if not isinstance(manifest, dict):
                manifest_errors.append("root is not an object")
                manifest = {}
            for field in ("name", "version", "entry", "router", "target_default", "modules", "seeds", "templates", "checks", "inherits"):
                if field not in manifest:
                    manifest_errors.append(f"missing field {field}")
            if not isinstance(manifest.get("modules"), list) or not manifest.get("modules"):
                manifest_errors.append("modules must be a non-empty list")
            if not isinstance(manifest.get("seeds"), list) or not manifest.get("seeds"):
                manifest_errors.append("seeds must be a non-empty list")
            if not isinstance(manifest.get("checks"), list) or not manifest.get("checks"):
                manifest_errors.append("checks must be a non-empty list")
            for key in ("entry", "router", "readme", "design"):
                val = manifest.get(key)
                if not isinstance(val, str) or not (ROOT / val).is_file():
                    manifest_errors.append(f"{key} path missing: {val}")
            if manifest.get("target_default") != "out/prompt-foundry/":
                manifest_errors.append("target_default must be out/prompt-foundry/")
            for key in ("modules", "seeds", "templates", "checks", "data"):
                values = manifest.get(key, [])
                if not isinstance(values, list):
                    manifest_errors.append(f"{key} must be a list")
                    continue
                for rel in values:
                    if not isinstance(rel, str) or not (ROOT / rel).is_file():
                        manifest_errors.append(f"{key} entry missing: {rel}")
            inherits = manifest.get("inherits")
            if not isinstance(inherits, list) or not ({"progressive-disclosure", "deterministic-scripts"} <= set(inherits)):
                manifest_errors.append("inherits must include progressive-disclosure and deterministic-scripts")
            add("A14", "A manifest 完整", not manifest_errors, "valid" if not manifest_errors else "; ".join(manifest_errors))
        except Exception as exc:  # noqa: BLE001
            add("A14", "A manifest 完整", False, str(exc))
    else:
        add("A14", "A manifest 完整", False, "manifest.json missing")

    ok = not errors
    if args.json:
        print(json.dumps({"ok": ok, "root": str(ROOT), "errors": errors, "rows": rows}, ensure_ascii=False, indent=2))
    else:
        print(f"{'PASS' if ok else 'FAIL'} {ROOT}")
        for row in rows:
            print(f"  {'ok  ' if row['ok'] else 'FAIL'} {row['id']:>4} {row['name']}: {row['detail']}")
        if errors:
            print(f"\n{len(errors)} finding(s).")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
