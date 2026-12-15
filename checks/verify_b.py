#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Validate the generated Prompt Foundry (B) workspace.

Usage:
    python checks/verify_b.py [path-to-B] [--help]

The checker is intentionally mechanical and uses only the standard library. It
verifies structure, progressive-disclosure constraints, required behaviors in
the instruction modules, paper coverage, self-containment, and that the
generated B's own deterministic check script works on valid and invalid
fixtures. Exit code 0 = all checks passed, 1 = findings.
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
PAPERS_FILE = Path(__file__).with_name("papers.json")
DEFAULT_B = ROOT / "out" / "prompt-foundry"
MONOLITH_NAMES = {"PROMPT.md", "SYSTEM.md", "MASTER_PROMPT.md", "BUILDER_PROMPT.md", "PROMPT_FULL.md"}
META_FILES = {"BRIEF.md", "EVAL.md", "manifest.json"}

REQUIRED_ROOT = ["AGENTS.md", "INDEX.md", "README.md", "CASES.md", "manifest.json"]
REQUIRED_MODULES = [
    "00-intent.md",
    "10-contract.md",
    "20-plan.md",
    "30-produce.md",
    "40-verify.md",
    "50-repair.md",
    "60-package.md",
    "70-memory.md",
]
REQUIRED_PLAYBOOKS = ["document.md", "code.md", "analysis.md", "prompt-system.md"]
REQUIRED_OTHER = [
    "references/paper-methods.md",
    "templates/BRIEF.md",
    "templates/EVAL.md",
    "checks/run_checks.py",
]

# Behavior/design phrases that must appear in the instruction set (entry, index,
# modules, playbooks). Details belong in modules, not only the entry; the
# combined pool is used so equivalent wording in a stage module still counts.
REQUIRED_BEHAVIORS = [
    ("一句话入口", r"一句话"),
    ("零提问默认", r"零提问|默认不提问|不先问|不阻塞|直接推断"),
    ("最多3个问题", r"(?:最多|至多|不超过)[^\n]{0,8}(?:3|三)[^\n]{0,6}(?:个)?问题"),
    ("LITE 路由", r"\bLITE\b"),
    ("BUILD 路由", r"\bBUILD\b"),
    ("FOUNDRY 路由", r"\bFOUNDRY\b"),
    ("META 路由", r"\bMETA\b"),
    ("BRIEF 契约", r"BRIEF\.md"),
    ("验收测试", r"验收测试|验收标准"),
    ("候选探索", r"候选"),
    ("Pareto/择优", r"Pareto|帕累托|择优"),
    ("独立验证", r"独立验证|验证器|独立审查"),
    ("局部修补", r"局部修补|局部改进|最小改动|只改"),
    ("不整篇重写", r"不整篇重写|禁止整篇重写|不要整篇重写"),
    ("停机条件", r"停机"),
    ("预算", r"预算"),
    ("人类确认/闸门", r"确认|闸门"),
    ("记忆", r"记忆"),
    ("元层改善", r"元层|元策略|自改进"),
    ("断点续跑", r"断点续跑|检查点|续跑|STATE\.md"),
    ("失败边界", r"失败"),
    ("上下文压缩", r"压缩|compaction"),
    ("复述/重读", r"重读|复述|recite"),
    ("单写者", r"单写者|单线程|主写|主线程"),
    ("子代理边界", r"子代理"),
    ("预检护栏", r"预检|护栏|guardrail"),
    ("错误压缩", r"错误[^\n]{0,16}(?:压缩|摘要|转成)|失败[^\n]{0,16}(?:压缩|摘要|转成)|短反馈"),
    ("有限重试", r"重试|retry"),
    ("最小轨迹", r"轨迹|trace|可观测|日志"),
    ("工具接口", r"--help|退出码"),
    ("控制流/路由", r"控制流|路由"),
]


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def regex_hit(text: str, pattern: str) -> bool:
    return re.search(pattern, text, flags=re.IGNORECASE | re.MULTILINE) is not None


def paper_hit(text: str, aliases: list[str]) -> bool:
    for alias in aliases:
        pat = r"(?<![A-Za-z0-9_])" + re.escape(alias) + r"(?![A-Za-z0-9_])"
        if re.search(pat, text):
            return True
    return False


class Report:
    def __init__(self) -> None:
        self.rows: list[dict] = []
        self.errors: list[str] = []

    def check(self, cid: str, name: str, ok: bool, detail: str) -> None:
        self.rows.append({"id": cid, "name": name, "ok": bool(ok), "detail": detail})
        if not ok:
            self.errors.append(f"{cid}: {detail}")

    def section(self, title: str) -> None:
        self.rows.append({"id": "—", "name": f"[{title}]", "ok": True, "detail": ""})


def run_fixture_check(b_root: Path, script: Path) -> tuple[bool, str]:
    """Run B's run_checks.py against a valid and an invalid fixture."""
    python = sys.executable
    with tempfile.TemporaryDirectory(prefix="pf_verify_b_") as tmp:
        base = Path(tmp)
        valid = base / "valid"
        valid.mkdir()
        (valid / "BRIEF.md").write_text(
            "# BRIEF\n\n## 验收测试\n- T1: report exists and is non-empty\n",
            encoding="utf-8",
        )
        (valid / "EVAL.md").write_text(
            "# EVAL\n\n## 验收结果\n- T1: 通过；report.md 存在\n",
            encoding="utf-8",
        )
        (valid / "report.md").write_text("# Report\n\nFixture content.\n", encoding="utf-8")
        (valid / "manifest.json").write_text(
            json.dumps({"files": ["BRIEF.md", "EVAL.md", "report.md"]}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        try:
            p_help = subprocess.run(
                [python, str(script), "--help"],
                cwd=str(b_root),
                capture_output=True,
                text=True,
                timeout=20,
            )
        except Exception as exc:  # noqa: BLE001
            return False, f"--help could not run: {exc}"
        if p_help.returncode != 0:
            return False, f"--help exited {p_help.returncode}: {(p_help.stderr or p_help.stdout)[:400]}"

        try:
            p_valid = subprocess.run(
                [python, str(script), str(valid)],
                cwd=str(b_root),
                capture_output=True,
                text=True,
                timeout=20,
            )
        except Exception as exc:  # noqa: BLE001
            return False, f"valid fixture could not run: {exc}"
        if p_valid.returncode != 0:
            return False, f"valid fixture failed (exit {p_valid.returncode}): {(p_valid.stdout or p_valid.stderr)[:500]}"

        invalid = base / "invalid"
        shutil.copytree(valid, invalid)
        (invalid / "report.md").unlink()
        try:
            p_invalid = subprocess.run(
                [python, str(script), str(invalid)],
                cwd=str(b_root),
                capture_output=True,
                text=True,
                timeout=20,
            )
        except Exception as exc:  # noqa: BLE001
            return False, f"invalid fixture could not run: {exc}"
        if p_invalid.returncode == 0:
            return False, "invalid fixture unexpectedly passed (missing report.md was not detected)"
        out = (p_invalid.stdout or p_invalid.stderr).strip()
        if not out:
            return False, "invalid fixture failed without an explanatory message"
        return True, "valid fixture passed; invalid fixture failed with an explanation"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate the generated Prompt Foundry (B) workspace."
    )
    parser.add_argument("b_path", nargs="?", default=str(DEFAULT_B), help="path to B (default: out/prompt-foundry)")
    parser.add_argument("--json", action="store_true", help="emit JSON instead of the human report")
    args = parser.parse_args(argv)
    b = Path(args.b_path).expanduser().resolve()
    rep = Report()

    if not b.is_dir():
        rep.check("B01", "B 目录存在", False, f"not a directory: {b}")
        payload = {"ok": False, "root": str(b), "errors": rep.errors, "rows": rep.rows}
        print(json.dumps(payload, ensure_ascii=False, indent=2) if args.json else f"FAIL {b}\n" + "\n".join(rep.errors))
        return 1

    rep.section("结构与必需文件")
    missing = []
    for rel in REQUIRED_ROOT + REQUIRED_OTHER:
        if not (b / rel).is_file():
            missing.append(rel)
    for rel in [f"modules/{n}" for n in REQUIRED_MODULES] + [f"playbooks/{n}" for n in REQUIRED_PLAYBOOKS]:
        if not (b / rel).is_file():
            missing.append(rel)
    rep.check("B01", "必需文件齐全", not missing, "all required files exist" if not missing else "missing: " + ", ".join(missing))

    # Non-empty key files.
    empties = []
    for rel in REQUIRED_ROOT + REQUIRED_OTHER:
        p = b / rel
        if p.is_file() and p.stat().st_size == 0:
            empties.append(rel)
    rep.check("B02", "必需文件非空", not empties, "all non-empty" if not empties else "empty: " + ", ".join(empties))

    monoliths = sorted(str(p.relative_to(b)) for p in b.rglob("*") if p.is_file() and p.name in MONOLITH_NAMES)
    rep.check("B03", "没有单一完整提示词文件", not monoliths, "none" if not monoliths else "found: " + ", ".join(monoliths))

    # Entry budgets.
    agents = b / "AGENTS.md"
    index = b / "INDEX.md"
    if agents.is_file() and index.is_file():
        a_len = len(read_text(agents))
        i_len = len(read_text(index))
        combined = a_len + i_len
        rep.check("B04", "入口/索引预算", a_len <= 2500 and i_len <= 3500 and combined <= 5000,
                  f"AGENTS={a_len}/2500, INDEX={i_len}/3500, combined={combined}/5000")
    else:
        rep.check("B04", "入口/索引预算", False, "AGENTS.md or INDEX.md missing")

    rep.section("渐进加载结构")
    mod_dir = b / "modules"
    play_dir = b / "playbooks"
    bad_headers = []
    too_long = []
    for p in sorted(list(mod_dir.glob("*.md")) + list(play_dir.glob("*.md"))):
        try:
            text = read_text(p)
        except OSError as exc:
            bad_headers.append(f"{p.relative_to(b)}: {exc}")
            continue
        head = "\n".join(text.splitlines()[:20])
        missing_labels = [lbl for lbl in ("Load when", "Reads", "Produces") if not re.search(rf"{lbl}\s*[:：]", head, re.IGNORECASE)]
        if missing_labels:
            bad_headers.append(f"{p.relative_to(b)} missing {','.join(missing_labels)}")
        if len(text) > 7000:
            too_long.append(f"{p.relative_to(b)}={len(text)}")
    rep.check("P01", "模块/playbook 加载头", not bad_headers, "all present" if not bad_headers else "; ".join(bad_headers))
    rep.check("P02", "模块/playbook 单文件长度", not too_long, "all <=7000" if not too_long else "; ".join(too_long))

    idx_text = read_text(index) if index.is_file() else ""
    missing_refs = []
    for name in REQUIRED_MODULES + REQUIRED_PLAYBOOKS:
        stem = name[:-3]
        if name not in idx_text and stem not in idx_text:
            missing_refs.append(name)
    rep.check("P03", "INDEX 覆盖模块与 playbook", not missing_refs, "all listed" if not missing_refs else "not listed: " + ", ".join(missing_refs))
    rep.check("P04", "INDEX 说明按需加载", regex_hit(idx_text, r"按需|只加载|Load when|触发"), "found" if regex_hit(idx_text, r"按需|只加载|Load when|触发") else "no loading rule found")

    # Instruction pool for behavior checks.
    instr_files = [b / "AGENTS.md", b / "INDEX.md"] + sorted(mod_dir.glob("*.md")) + sorted(play_dir.glob("*.md"))
    pool = "\n\n".join(read_text(p) for p in instr_files if p.is_file())
    for i, (name, pattern) in enumerate(REQUIRED_BEHAVIORS, start=1):
        rep.check(f"C{i:02d}", f"行为：{name}", regex_hit(pool, pattern), "present" if regex_hit(pool, pattern) else "missing")

    rep.section("论文与用例")
    ref = b / "references/paper-methods.md"
    if ref.is_file():
        ref_text = read_text(ref)
        papers = json.loads(read_text(PAPERS_FILE))
        missing_papers = [p["name"] for p in papers if not paper_hit(ref_text, p.get("aliases", [p["name"]]))]
        rep.check("R01", "覆盖 22 篇论文", not missing_papers, "all 22 found" if not missing_papers else "missing: " + "; ".join(missing_papers))
        rep.check("R02", "区分借用与边界", regex_hit(ref_text, r"不照搬|边界|局限|限制|不适用"), "boundary wording present")
        rep.check("R03", "论文库非空", len(ref_text) > 1000, f"{len(ref_text)} chars")
    else:
        rep.check("R01", "覆盖 22 篇论文", False, "references/paper-methods.md missing")
        rep.check("R02", "区分借用与边界", False, "references/paper-methods.md missing")
        rep.check("R03", "论文库非空", False, "references/paper-methods.md missing")

    cases = b / "CASES.md"
    if cases.is_file():
        ct = read_text(cases)
        for label in ("模糊", "清晰", "对抗"):
            rep.check(f"T_{label}", f"用例覆盖：{label}", label in ct, "present" if label in ct else "missing")
        rep.check("T04", "用例含路由", regex_hit(ct, r"LITE|BUILD|FOUNDRY|META"), "route label present")
    else:
        rep.check("T00", "用例文件", False, "CASES.md missing")

    readme = b / "README.md"
    if readme.is_file():
        rt = read_text(readme)
        rep.check("U01", "README 一句话入口", "一句话" in rt, "present" if "一句话" in rt else "missing")
        rep.check("U02", "README 指向 AGENTS", "AGENTS.md" in rt, "present" if "AGENTS.md" in rt else "missing")
        rep.check("U03", "README 说明验证", regex_hit(rt, r"run_checks|校验|验证"), "present")
    else:
        rep.check("U01", "README 一句话入口", False, "README.md missing")

    rep.section("自包含与清单")
    forbidden = [
        "seed/",
        "ROUTER.md",
        "modules/00-builder-contract.md",
        "Prompt Foundry Bootstrapper",
        "BUILDER_PROMPT",
        "out/prompt-foundry",
    ]
    leaks = []
    for p in b.rglob("*.md"):
        # foundry-run/ contains user deliverables produced by B; those may
        # legitimately reference their own seeds and inputs. Only B's kit must
        # stay independent of the builder A.
        if any(part in {"checks", "foundry-run"} for part in p.parts):
            continue
        try:
            t = read_text(p)
        except OSError:
            continue
        for token in forbidden:
            if token in t:
                leaks.append(f"{p.relative_to(b)} contains {token}")
    rep.check("S01", "B 不依赖 A", not leaks, "self-contained" if not leaks else "; ".join(leaks[:10]))

    # User-facing docs must not carry the builder's output path or build-time context.
    build_tokens = ["out/prompt-foundry", "构建方", "构建者", "造厂"]
    user_leaks = []
    for name in ("AGENTS.md", "INDEX.md", "README.md", "CASES.md"):
        p = b / name
        if not p.is_file():
            continue
        try:
            t = read_text(p)
        except OSError:
            continue
        for token in build_tokens:
            if token in t:
                user_leaks.append(f"{name} contains {token}")
    rep.check("S02", "B 用户文档无构建语境", not user_leaks, "clean" if not user_leaks else "; ".join(user_leaks))

    man = b / "manifest.json"
    if man.is_file():
        try:
            data = json.loads(read_text(man))
        except json.JSONDecodeError as exc:
            data = {}
            rep.check("M00", "manifest 可解析", False, str(exc))
        if isinstance(data, dict):
            req = ["name", "version", "entry", "index", "files", "checks"]
            missing_fields = [k for k in req if k not in data]
            rep.check("M01", "manifest 字段", not missing_fields, "all fields present" if not missing_fields else "missing: " + ", ".join(missing_fields))
            for key in ("entry", "index"):
                val = data.get(key)
                rep.check(f"M02_{key}", f"manifest.{key} 存在", isinstance(val, str) and (b / val).is_file(), str(val))
            files = data.get("files")
            files_ok = True
            if not isinstance(files, list) or not files:
                files_ok = False
                detail = "files must be a non-empty list"
            else:
                bad = []
                for item in files:
                    if isinstance(item, str):
                        rel = item
                    elif isinstance(item, dict) and isinstance(item.get("path"), str):
                        rel = item["path"]
                    else:
                        bad.append(repr(item))
                        continue
                    target = (b / rel).resolve()
                    try:
                        target.relative_to(b.resolve())
                    except ValueError:
                        bad.append(f"escapes B: {rel}")
                        continue
                    if not target.exists():
                        bad.append(f"missing: {rel}")
                files_ok = not bad
                detail = "all exist" if files_ok else "; ".join(bad[:10])
            rep.check("M03", "manifest.files 有效", files_ok, detail)
            checks = data.get("checks")
            rep.check("M04", "manifest.checks 非空", isinstance(checks, (list, dict, str)) and bool(checks), str(checks)[:200] if checks else "empty")
        else:
            rep.check("M01", "manifest 字段", False, "manifest is not an object")
    else:
        rep.check("M01", "manifest 字段", False, "manifest.json missing")

    rep.section("确定性检查脚本")
    script = b / "checks/run_checks.py"
    if script.is_file():
        ok, detail = run_fixture_check(b, script)
        rep.check("K01", "run_checks.py 可运行并通过有效/无效 fixture", ok, detail)
    else:
        rep.check("K01", "run_checks.py 可运行并通过有效/无效 fixture", False, "checks/run_checks.py missing")

    ok = not rep.errors
    if args.json:
        print(json.dumps({"ok": ok, "root": str(b), "errors": rep.errors, "rows": rep.rows}, ensure_ascii=False, indent=2))
    else:
        print(f"{'PASS' if ok else 'FAIL'} {b}")
        for row in rep.rows:
            if row["id"] == "—":
                print(f"\n{row['name']}")
            else:
                print(f"  {'ok  ' if row['ok'] else 'FAIL'} {row['id']:>5} {row['name']}: {row['detail']}")
        if rep.errors:
            print(f"\n{len(rep.errors)} finding(s).")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
