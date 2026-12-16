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
    "templates/B_FOUNDRY_RUN.py",
    "templates/B_ORCHESTRATE.py",
    "templates/B_ORCH_PLAN.json.template",
    "templates/B_SESSION.md.template",
    "templates/B_SESSION_RESULT.json.template",
    "templates/B_RUN_CHECKS.py",
]
REQUIRED_CHECKS = ["checks/papers.json", "checks/verify_b.py", "checks/verify_a.py"]
PLACEHOLDER_RE = re.compile(
    r"(?m)^\s*(?:[-*+]\s+|\d+\.\s+)?(?:TODO|TBD|FIXME|XXX|待补充)\s*$"
)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def regex_hit(text: str, pattern: str) -> bool:
    return re.search(pattern, text, flags=re.IGNORECASE | re.MULTILINE) is not None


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
            json.dumps({"route": "LITE", "files": ["BRIEF.md", "EVAL.md", "report.md"]}, ensure_ascii=False, indent=2),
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

        no_route = base / "no_route"
        shutil.copytree(valid, no_route)
        data = json.loads((no_route / "manifest.json").read_text(encoding="utf-8"))
        data.pop("route", None)
        (no_route / "manifest.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        nr = subprocess.run([python, str(script), str(no_route)], cwd=str(ROOT), capture_output=True, text=True, timeout=20)
        if nr.returncode == 0:
            return False, "fixture without manifest.route unexpectedly passed"
        if "route" not in (nr.stdout or nr.stderr):
            return False, "no-route failure did not identify manifest.route"

        meta = base / "meta_valid"
        meta.mkdir()
        (meta / "BRIEF.md").write_text(
            "# BRIEF\n\n## 验收测试\n- T1: mechanism_check.py runs and exits 0\n",
            encoding="utf-8",
        )
        (meta / "EVAL.md").write_text(
            "# EVAL\n\n## 验收结果\n- T1: 通过；python mechanism_check.py 退出码 0\n",
            encoding="utf-8",
        )
        (meta / "STATE.md").write_text(
            "# STATE\n\n- 目标：验证 META 交付的运行机制\n- 当前阶段：交付\n- 下一步：运行检查\n",
            encoding="utf-8",
        )
        (meta / "mechanism_check.py").write_text(
            "#!/usr/bin/env python3\nprint('mechanism ok')\n", encoding="utf-8"
        )
        manifest = {
            "route": "META",
            "files": ["BRIEF.md", "EVAL.md", "STATE.md", "mechanism_check.py"],
            "task_checks": [
                {
                    "name": "runnable mechanism",
                    "command": "python mechanism_check.py",
                    "script": "mechanism_check.py",
                    "evidence": "python mechanism_check.py",
                }
            ],
        }
        (meta / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        mv = subprocess.run([python, str(script), str(meta)], cwd=str(ROOT), capture_output=True, text=True, timeout=20)
        if mv.returncode != 0:
            return False, f"META fixture with STATE.md and runnable script failed: {(mv.stdout or mv.stderr)[:400]}"

        build_no_state = base / "build_no_state"
        shutil.copytree(meta, build_no_state)
        (build_no_state / "STATE.md").unlink()
        data = json.loads((build_no_state / "manifest.json").read_text(encoding="utf-8"))
        data["route"] = "BUILD"
        data["files"] = [f for f in data["files"] if f != "STATE.md"]
        (build_no_state / "manifest.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        ns = subprocess.run([python, str(script), str(build_no_state)], cwd=str(ROOT), capture_output=True, text=True, timeout=20)
        if ns.returncode == 0:
            return False, "BUILD fixture without STATE.md unexpectedly passed"
        if "STATE.md" not in (ns.stdout or ns.stderr):
            return False, "BUILD no-STATE failure did not identify STATE.md"

        no_script = base / "meta_no_script"
        shutil.copytree(meta, no_script)
        data = json.loads((no_script / "manifest.json").read_text(encoding="utf-8"))
        data["task_checks"][0].pop("script", None)
        (no_script / "manifest.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        nscr = subprocess.run([python, str(script), str(no_script)], cwd=str(ROOT), capture_output=True, text=True, timeout=20)
        if nscr.returncode == 0:
            return False, "META fixture without a runnable script unexpectedly passed"
        if "script" not in (nscr.stdout or nscr.stderr):
            return False, "META no-script failure did not identify the missing script"

        doc_script = base / "meta_doc_script"
        shutil.copytree(meta, doc_script)
        (doc_script / "README.md").write_text("# README\n\nDocumentation only.\n", encoding="utf-8")
        data = json.loads((doc_script / "manifest.json").read_text(encoding="utf-8"))
        data["task_checks"][0]["script"] = "README.md"
        data["files"].append("README.md")
        (doc_script / "manifest.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        dsr = subprocess.run([python, str(script), str(doc_script)], cwd=str(ROOT), capture_output=True, text=True, timeout=20)
        if dsr.returncode == 0:
            return False, "META fixture with a Markdown file as its runnable script unexpectedly passed"
        if "script" not in (dsr.stdout or dsr.stderr):
            return False, "META doc-script failure did not identify the non-runnable script"

        return True, "help/valid/invalid/route/STATE/META runtime fixtures passed"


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
        if "templates" in p.parts or "foundry-run" in p.parts:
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

    template_runtime = ROOT / "templates/B_FOUNDRY_RUN.py"
    if template_runtime.is_file():
        try:
            rh = subprocess.run(
                [sys.executable, str(template_runtime), "--help"],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                timeout=20,
            )
            rs = subprocess.run(
                [sys.executable, str(template_runtime), "selftest"],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                timeout=120,
            )
            add(
                "A17",
                "模板运行控制器 --help/selftest",
                rh.returncode == 0 and rs.returncode == 0,
                f"--help exit {rh.returncode}; selftest exit {rs.returncode}",
            )
        except Exception as exc:  # noqa: BLE001
            add("A17", "模板运行控制器 --help/selftest", False, str(exc))
    else:
        add("A17", "模板运行控制器 --help/selftest", False, "templates/B_FOUNDRY_RUN.py missing")

    template_orchestrator = ROOT / "templates/B_ORCHESTRATE.py"
    if template_orchestrator.is_file():
        try:
            oh = subprocess.run(
                [sys.executable, str(template_orchestrator), "--help"],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                timeout=20,
            )
            os_ = subprocess.run(
                [sys.executable, str(template_orchestrator), "selftest"],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                timeout=120,
            )
            add(
                "A19",
                "模板编排控制器 --help/selftest",
                oh.returncode == 0 and os_.returncode == 0,
                f"--help exit {oh.returncode}; selftest exit {os_.returncode}",
            )
        except Exception as exc:  # noqa: BLE001
            add("A19", "模板编排控制器 --help/selftest", False, str(exc))
    else:
        add("A19", "模板编排控制器 --help/selftest", False, "templates/B_ORCHESTRATE.py missing")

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

    behavior_sources = [
        ROOT / "AGENTS.md",
        ROOT / "ROUTER.md",
        ROOT / "modules/00-builder-contract.md",
        ROOT / "modules/10-build-b.md",
        ROOT / "seed/01-b-contract.md",
        ROOT / "seed/02-architecture.md",
        ROOT / "templates/B_AGENTS.md.template",
    ]
    behavior_pool = "\n\n".join(read_text(p) for p in behavior_sources if p.is_file())
    ok_behavior = bool(
        regex_hit(behavior_pool, r"运行协议|运行机制")
        and regex_hit(
            behavior_pool,
            r"(?:禁止|不得|不要)[^\n]{0,40}(?:仿制|复制|照搬|仿照)|文档组织参考|排版模板",
        )
    )
    add(
        "A15",
        "A 声明运行机制并非文档模板",
        ok_behavior,
        "runtime protocol and anti-mimicry rule present" if ok_behavior else "runtime protocol or anti-mimicry rule missing",
    )
    template_entry = ROOT / "templates/B_AGENTS.md.template"
    template_text = read_text(template_entry) if template_entry.is_file() else ""
    ok_template = bool(
        regex_hit(template_text, r"运行协议|运行机制")
        and regex_hit(template_text, r"STATE\.md")
        and regex_hit(template_text, r"(?:不要|禁止|不得)[^\n]{0,40}(?:仿制|复制|照搬|仿照)")
    )
    add(
        "A16",
        "模板入口声明运行协议、状态与反仿写",
        ok_template,
        "template entry carries the runtime rule" if ok_template else "template entry missing runtime rule",
    )
    ok_controller = bool(
        regex_hit(behavior_pool, r"checks/foundry_run\.py")
        and regex_hit(behavior_pool, r"init|candidate")
        and regex_hit(behavior_pool, r"gate")
        and regex_hit(behavior_pool, r"verify")
    )
    add(
        "A18",
        "A 合同要求可执行运行控制器",
        ok_controller,
        "foundry_run controller contract present" if ok_controller else "controller contract missing",
    )
    ok_orch_contract = bool(
        regex_hit(behavior_pool, r"15-orchestrate\.md")
        and regex_hit(behavior_pool, r"orchestrate\.py")
        and regex_hit(behavior_pool, r"\bORCH\b")
    )
    add(
        "A20",
        "A 合同要求 ORCH 外部编排",
        ok_orch_contract,
        "ORCH contract present" if ok_orch_contract else "ORCH contract missing",
    )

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
