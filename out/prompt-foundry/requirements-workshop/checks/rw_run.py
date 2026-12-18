#!/usr/bin/env python3
"""Requirements Workshop runner.

Commands:
  precheck  inspect a request and decide whether RW is required
  init      create an RW run (and skip full audit when precheck passes)
  status    show run state
  gate      validate the current stage and advance
  render    re-render audit outputs
  verify    re-validate a finished run
  selftest  run deterministic positive and negative checks

The workshop is intentionally boring: semantic work is done by the agent in
structured JSON; this controller enforces coverage, closure and rendering.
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

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from rw_core import (  # noqa: E402
    SCHEMA_VERSION,
    baseline_review,
    coverage_review,
    coverage_summary,
    decisions_review,
    flat_dims,
    load_domains,
    precheck_markdown,
    precheck_text,
    render_full,
    render_skip,
    requirements_review,
    verify_audit_artifacts,
)

SLUG_RE = re.compile(r"^[A-Za-z0-9\u4e00-\u9fff][A-Za-z0-9\u4e00-\u9fff._-]{0,63}$")
STAGES = ("baseline", "audit", "closure", "done")
BEGIN_PF_MARKER = "<!-- RW-PF-HOOK:BEGIN -->"


def read_json(path: Path):
    with Path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_json(path: Path, data) -> None:
    write_text(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def default_runs_root() -> Path:
    return ROOT / "output"


def run_dir_for(runs_root: Path, slug: str) -> Path:
    if not isinstance(slug, str) or not SLUG_RE.fullmatch(slug) or slug in {".", ".."}:
        raise ValueError("RW slug 只能包含字母、数字、中文、点、下划线和连字符（1-64 字符，不能含路径）")
    return Path(runs_root) / slug


def state_markdown(state: dict) -> str:
    lines = [
        f"# RW STATE · {state.get('slug')}",
        "",
        "## 目标",
        "对一条项目需求做 C 完整性审计并补全需求；或在覆盖充分时记录跳过。",
        "",
        "## 当前阶段",
        f"{state.get('stage')}（状态：{state.get('status')}；领域：{state.get('domain')}）",
        "",
        "## 下一步",
    ]
    stage = state.get("stage")
    if state.get("status") == "done":
        lines.append("读取 RW_REPORT.md 与 requirements-pack.json；确认所有阶段确认有效后，生成最终确认稿并取得用户对全部关键点的明确确认，再交给 PF。")
    elif stage == "baseline":
        lines.append("写 C_BASELINE.json（完整产物 C），完成 baseline 阶段全部关键点确认，然后运行 gate。")
    elif stage == "audit":
        lines.append("写 COVERAGE.json（逐维度覆盖审计），完成 audit 阶段全部关键点确认，然后运行 gate。")
    elif stage == "closure":
        lines.append("写 REQUIREMENTS.json 与 DECISIONS.json，闭合全部缺口，完成 closure 阶段全部关键点确认，然后运行 gate。")
    else:
        lines.append("检查状态文件。")
    lines.extend(["", "## 运行参数", ""])
    lines.append(f"- 预检决策：{state.get('precheck_decision')}；强制审计：{state.get('forced')}")
    lines.append(f"- 请求文件：{state.get('request_file_original', '')}")
    lines.append("")
    return "\n".join(lines)


def load_state(runs_root: Path, slug: str):
    run_dir = run_dir_for(runs_root, slug)
    path = run_dir / "STATE.json"
    if not path.is_file():
        raise RuntimeError(f"未找到 RW 状态：{path}；请先运行 init")
    state = read_json(path)
    if not isinstance(state, dict):
        raise RuntimeError("STATE.json 必须是 JSON 对象")
    return run_dir, state


def save_state(run_dir: Path, state: dict) -> None:
    from datetime import datetime, timezone

    state["updated_at"] = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    write_json(run_dir / "STATE.json", state)
    write_text(run_dir / "STATE.md", state_markdown(state))


def emit(args, text: str, payload=None) -> None:
    if getattr(args, "json", False):
        print(json.dumps(payload if payload is not None else {"ok": True, "message": text}, ensure_ascii=False, indent=2))
    else:
        print(text)


def load_run_json(run_dir: Path, name: str):
    path = run_dir / name
    if not path.is_file():
        return None, f"缺少 {name}"
    try:
        return read_json(path), None
    except (OSError, json.JSONDecodeError) as exc:
        return None, f"{name} 无法读取：{exc}"


def cmd_precheck(args) -> int:
    text = Path(args.request_file).read_text(encoding="utf-8")
    if not text.strip():
        print("请求文件为空", file=sys.stderr)
        return 1
    domains = load_domains(ROOT / "baselines")
    domain = None if args.domain in (None, "", "auto") else args.domain
    result = precheck_text(text, domains, domain)
    if args.out:
        write_json(Path(args.out), result)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"domain={result['domain']} decision={result['decision']} coverage={result['covered_count']}/{result['total']}")
        for reason in result["reasons"]:
            print(f"- {reason}")
    return 0


def cmd_init(args) -> int:
    if not SLUG_RE.match(args.slug):
        print("slug 只能使用字母、数字、点、下划线和连字符，长度 1–64", file=sys.stderr)
        return 1
    request_path = Path(args.request_file)
    if not request_path.is_file():
        print(f"请求文件不存在：{request_path}", file=sys.stderr)
        return 1
    text = request_path.read_text(encoding="utf-8")
    if not text.strip():
        print("请求文件为空", file=sys.stderr)
        return 1
    runs_root = Path(args.runs_root) if args.runs_root else default_runs_root()
    run_dir = run_dir_for(runs_root, args.slug)
    if run_dir.exists():
        print(f"运行目录已存在，拒绝覆盖：{run_dir}", file=sys.stderr)
        return 1
    domains = load_domains(ROOT / "baselines")
    domain = None if args.domain in (None, "", "auto") else args.domain
    precheck = precheck_text(text, domains, domain)
    run_dir.mkdir(parents=True, exist_ok=False)
    write_text(run_dir / "REQUEST.md", text if text.endswith("\n") else text + "\n")
    write_json(run_dir / "PRECHECK.json", precheck)
    write_text(run_dir / "PRECHECK.md", precheck_markdown(precheck))
    from datetime import datetime, timezone

    timestamp = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    skip = (not precheck["rw_required"]) and (not args.force)
    state = {
        "schema_version": SCHEMA_VERSION,
        "tool": "requirements-workshop",
        "slug": args.slug,
        "stage": "done" if skip else "baseline",
        "status": "done" if skip else "active",
        "domain": precheck["domain"],
        "domain_source": precheck["domain_source"],
        "request_file_original": str(request_path),
        "precheck_decision": precheck["decision"],
        "forced": bool(args.force),
        "created_at": timestamp,
        "updated_at": timestamp,
        "gate_history": [],
    }
    save_state(run_dir, state)
    if skip:
        render_skip(run_dir, state, precheck)
        message = (
            f"RW 已跳过完整审计：{run_dir}\n"
            f"决策：{precheck['decision']}；覆盖 {precheck['covered_count']}/{precheck['total']}\n"
            f"下一步：读取 {run_dir / 'RW_REPORT.md'} 与 requirements-pack.json；"
            "随后运行 checks/rw_confirm.py summary，并向用户确认是否接受跳过。"
        )
    else:
        message = (
            f"RW 运行已创建：{run_dir}\n"
            f"决策：{precheck['decision']}；覆盖 {precheck['covered_count']}/{precheck['total']}\n"
            f"下一步：加载 modules/10-baseline.md，写 C_BASELINE.json，完成 baseline 阶段全部关键点确认，然后运行 gate --slug {args.slug}。"
        )
    emit(args, message, {"ok": True, "run_dir": str(run_dir), "state": state})
    return 0


def _gate_fail(args, run_dir: Path, state: dict, stage: str, errors: list[str]) -> int:
    state.setdefault("gate_history", []).append(
        {"at": state.get("updated_at"), "stage": stage, "ok": False, "errors": errors}
    )
    state["last_gate"] = {"stage": stage, "ok": False, "errors": errors}
    save_state(run_dir, state)
    message = f"gate {stage} FAIL：\n" + "\n".join(f"- {item}" for item in errors)
    if getattr(args, "json", False):
        print(json.dumps({"ok": False, "errors": errors, "stage": stage}, ensure_ascii=False, indent=2))
    else:
        print(message)
    return 1


def cmd_gate(args) -> int:
    runs_root = Path(args.runs_root) if args.runs_root else default_runs_root()
    try:
        run_dir, state = load_state(runs_root, args.slug)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    domains = load_domains(ROOT / "baselines")
    stage = state.get("stage")
    if state.get("status") == "done":
        errors = verify_audit_artifacts(run_dir, state, domains)
        if errors:
            return _gate_fail(args, run_dir, state, stage, errors)
        emit(args, f"gate {stage} PASS（运行已完成）", {"ok": True, "stage": stage, "already_done": True})
        return 0
    if state.get("domain") not in domains:
        return _gate_fail(args, run_dir, state, stage or "unknown", [f"未知领域：{state.get('domain')!r}"])
    # Stage advance requires the user's confirmation of every key point for
    # this stage and all previous stages; the check is bound to content hashes.
    try:
        from rw_confirm import previous_stage_errors, stage_record_errors

        confirmation_errors = stage_record_errors(run_dir, stage) + previous_stage_errors(run_dir, stage)
    except Exception as exc:  # noqa: BLE001
        confirmation_errors = [f"无法校验阶段确认：{exc}"]
    if confirmation_errors:
        return _gate_fail(
            args,
            run_dir,
            state,
            stage,
            ["阶段关键点确认未完成或已失效：" + "；".join(confirmation_errors)],
        )
    precheck = read_json(run_dir / "PRECHECK.json")
    baseline_path = run_dir / "C_BASELINE.json"
    if stage == "baseline":
        baseline, err = load_run_json(run_dir, "C_BASELINE.json")
        if err:
            return _gate_fail(args, run_dir, state, stage, [err])
        _dims, errors = baseline_review(baseline, domains[state["domain"]], state.get("domain"))
        if errors:
            return _gate_fail(args, run_dir, state, stage, errors)
        state["stage"] = "audit"
        state["status"] = "active"
    elif stage == "audit":
        baseline, err = load_run_json(run_dir, "C_BASELINE.json")
        if err:
            return _gate_fail(args, run_dir, state, stage, [err])
        dims, errors = baseline_review(baseline, domains[state["domain"]], state.get("domain"))
        coverage, err = load_run_json(run_dir, "COVERAGE.json")
        if err:
            return _gate_fail(args, run_dir, state, stage, [err])
        _rows, cov_errors = coverage_review(coverage, dims, baseline)
        errors += cov_errors
        if errors:
            return _gate_fail(args, run_dir, state, stage, errors)
        state["stage"] = "closure"
        state["status"] = "active"
    elif stage == "closure":
        baseline, err = load_run_json(run_dir, "C_BASELINE.json")
        if err:
            return _gate_fail(args, run_dir, state, stage, [err])
        dims, errors = baseline_review(baseline, domains[state["domain"]], state.get("domain"))
        coverage, err = load_run_json(run_dir, "COVERAGE.json")
        if err:
            return _gate_fail(args, run_dir, state, stage, [err])
        rows, cov_errors = coverage_review(coverage, dims, baseline)
        errors += cov_errors
        requirements, err = load_run_json(run_dir, "REQUIREMENTS.json")
        if err:
            return _gate_fail(args, run_dir, state, stage, [err])
        items, req_errors, unresolved = requirements_review(requirements, dims, rows)
        errors += req_errors
        decisions, err = load_run_json(run_dir, "DECISIONS.json")
        if err:
            return _gate_fail(args, run_dir, state, stage, [err])
        errors += decisions_review(decisions, dims)
        if errors:
            return _gate_fail(args, run_dir, state, stage, errors)
        render_errors, unresolved_after = render_full(
            run_dir, state, precheck, baseline, dims, rows, items, decisions
        )
        errors += render_errors
        if unresolved_after and "未闭合" not in " ".join(errors):
            errors.append("存在未闭合缺口：" + "、".join(unresolved_after))
        if errors:
            return _gate_fail(args, run_dir, state, stage, errors)
        state["stage"] = "done"
        state["status"] = "done"
    else:
        return _gate_fail(args, run_dir, state, stage or "unknown", [f"未知阶段：{stage!r}"])
    state.setdefault("gate_history", []).append(
        {"at": state.get("updated_at"), "stage": stage, "ok": True, "errors": []}
    )
    state["last_gate"] = {"stage": stage, "ok": True, "errors": []}
    save_state(run_dir, state)
    message = f"gate {stage} PASS -> {state['stage']}"
    if state["stage"] == "audit":
        message += f"\n下一步：加载 modules/20-audit.md，写 COVERAGE.json，完成 audit 阶段全部关键点确认，然后运行 gate --slug {args.slug}。"
    elif state["stage"] == "closure":
        message += f"\n下一步：加载 modules/30-closure.md，写 REQUIREMENTS.json 与 DECISIONS.json，完成 closure 阶段全部关键点确认，然后运行 gate --slug {args.slug}。"
    elif state["stage"] == "done":
        message += f"\n读取 {run_dir / 'RW_REPORT.md'} 与 requirements-pack.json；"
        message += "确认 baseline/audit/closure 三个阶段确认均有效后，运行 checks/rw_confirm.py summary，取得用户对最终全部关键点的明确确认，才能交接。"
    emit(args, message, {"ok": True, "stage": stage, "next_stage": state["stage"], "errors": []})
    return 0


def cmd_status(args) -> int:
    runs_root = Path(args.runs_root) if args.runs_root else default_runs_root()
    try:
        run_dir, state = load_state(runs_root, args.slug)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    payload = {"run_dir": str(run_dir), "state": state}
    emit(
        args,
        f"{args.slug}: stage={state.get('stage')} status={state.get('status')} "
        f"domain={state.get('domain')} precheck={state.get('precheck_decision')}\n"
        f"run_dir={run_dir}",
        payload,
    )
    return 0


def cmd_render(args) -> int:
    runs_root = Path(args.runs_root) if args.runs_root else default_runs_root()
    try:
        run_dir, state = load_state(runs_root, args.slug)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    domains = load_domains(ROOT / "baselines")
    precheck = read_json(run_dir / "PRECHECK.json")
    if state.get("status") == "done" and state.get("precheck_decision") in ("PASS", "PASS_WITH_NOTES") and state.get("stage") == "done":
        pack_path = run_dir / "requirements-pack.json"
        if pack_path.is_file():
            try:
                pack = read_json(pack_path)
            except (OSError, json.JSONDecodeError):
                pack = {}
            if pack.get("status") == "skipped":
                render_skip(run_dir, state, precheck)
                emit(args, f"已重渲染跳过型报告：{run_dir}", {"ok": True, "run_dir": str(run_dir), "kind": "skipped"})
                return 0
    if state.get("stage") not in ("closure", "done"):
        print("只能在 closure 或 done 阶段渲染；先完成 baseline 与 audit gate", file=sys.stderr)
        return 1
    baseline, err = load_run_json(run_dir, "C_BASELINE.json")
    if err:
        print(err, file=sys.stderr)
        return 1
    dims, errors = baseline_review(baseline, domains[state["domain"]], state.get("domain"))
    coverage, err = load_run_json(run_dir, "COVERAGE.json")
    if err:
        print(err, file=sys.stderr)
        return 1
    rows, cov_errors = coverage_review(coverage, dims, baseline)
    errors += cov_errors
    requirements, err = load_run_json(run_dir, "REQUIREMENTS.json")
    if err:
        print(err, file=sys.stderr)
        return 1
    items, req_errors, _unresolved = requirements_review(requirements, dims, rows)
    errors += req_errors
    decisions, err = load_run_json(run_dir, "DECISIONS.json")
    if err:
        print(err, file=sys.stderr)
        return 1
    errors += decisions_review(decisions, dims)
    if errors:
        print("无法渲染：\n" + "\n".join(f"- {item}" for item in errors), file=sys.stderr)
        return 1
    render_errors, unresolved = render_full(run_dir, state, precheck, baseline, dims, rows, items, decisions)
    if render_errors or unresolved:
        print("渲染时校验失败：\n" + "\n".join(f"- {item}" for item in render_errors + unresolved), file=sys.stderr)
        return 1
    emit(args, f"已渲染：{run_dir}", {"ok": True, "run_dir": str(run_dir)})
    return 0


def cmd_verify(args) -> int:
    runs_root = Path(args.runs_root) if args.runs_root else default_runs_root()
    try:
        run_dir, state = load_state(runs_root, args.slug)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    domains = load_domains(ROOT / "baselines")
    errors = verify_audit_artifacts(run_dir, state, domains)
    if not errors:
        try:
            pack = read_json(run_dir / "requirements-pack.json")
            from rw_confirm import final_confirmation_errors

            errors.extend(final_confirmation_errors(run_dir, state, pack))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"无法校验用户确认：{exc}")
    if errors:
        message = "verify FAIL：\n" + "\n".join(f"- {item}" for item in errors)
        if getattr(args, "json", False):
            print(json.dumps({"ok": False, "errors": errors}, ensure_ascii=False, indent=2))
        else:
            print(message)
        return 1
    emit(args, f"verify PASS：{run_dir}", {"ok": True, "run_dir": str(run_dir)})
    return 0


# ---------------------------------------------------------------------------
# selftest


def _fixture_baseline(domain_data: dict) -> dict:
    layers = []
    for layer in domain_data["layers"]:
        layers.append(
            {
                "id": layer["id"],
                "name": layer["name"],
                "dimensions": [
                    {
                        "id": dim["id"],
                        "name": dim["name"],
                        "critical": dim["critical"],
                        "origin": "domain_skeleton",
                        "need": dim["need"],
                    }
                    for dim in layer["dimensions"]
                ],
            }
        )
    return {
        "schema_version": SCHEMA_VERSION,
        "domain": domain_data["domain"],
        "product": "自测产品",
        "core_value": "验证需求系统的结构与门禁",
        "layers": layers,
        "exclusions": [],
        "calibration": [
            {
                "decision": "keep",
                "target": "全部骨架维度",
                "source": "domain_skeleton",
                "reason": "自测夹具保留完整骨架",
            }
        ],
    }


def run_selftest() -> tuple[bool, list[str]]:
    checks: list[str] = []
    failures: list[str] = []

    def check(name: str, condition: bool, detail: str = "") -> None:
        if condition:
            checks.append(name)
        else:
            failures.append(name + (f": {detail}" if detail else ""))

    domains = load_domains(ROOT / "baselines")
    check("three domains load", set(domains) >= {"game", "software", "general"}, ", ".join(sorted(domains)))
    for name, data in domains.items():
        dims = flat_dims(data)
        ids = [d["id"] for d in dims]
        check(f"{name} has unique dims", len(ids) == len(set(ids)))
        check(f"{name} has critical dims", any(d["critical"] for d in dims))

    vague = "我想做一个游戏，好玩就行。"
    pre_vague = precheck_text(vague, domains)
    check("vague game request requires RW", pre_vague["decision"] == "RW_REQUIRED", pre_vague["decision"])
    check("vague game request has critical gaps", bool(pre_vague["critical_missing"]))
    detailed = "；".join(signal for dim in flat_dims(domains["game"]) for signal in dim["signals"])
    pre_detailed = precheck_text(detailed, domains)
    check("detailed game request is not forced", pre_detailed["decision"] != "RW_REQUIRED", pre_detailed["decision"])
    check("steam card game detects game", precheck_text("Steam 卡牌游戏", domains)["domain"] == "game")
    check("backend app detects software", precheck_text("做一个后台管理系统 app", domains)["domain"] == "software")

    data = domains["game"]
    baseline = _fixture_baseline(data)
    dims, b_errors = baseline_review(baseline, data, "game")
    check("fixture baseline passes", not b_errors, "; ".join(b_errors[:3]))
    rows = [
        {
            "dimension_id": dim["id"],
            "status": "covered",
            "severity": "none",
            "evidence": "自测夹具显示覆盖",
            "gap": "",
        }
        for dim in dims
    ]
    coverage = {"domain": "game", "rows": rows}
    normalized, c_errors = coverage_review(coverage, dims, baseline)
    check("complete coverage passes", not c_errors, "; ".join(c_errors[:3]))
    check("coverage summary counts", coverage_summary(normalized)["covered"] == len(dims))

    # Negative: silently drop a skeleton dimension.
    dropped = json.loads(json.dumps(baseline))
    dropped["layers"][0]["dimensions"] = dropped["layers"][0]["dimensions"][1:]
    _d, drop_errors = baseline_review(dropped, data, "game")
    check("baseline rejects silent missing dim", any("静默漏掉" in item for item in drop_errors), "; ".join(drop_errors[:2]))

    # Negative: open a gap without a requirement, then close it.
    gap_dim = dims[0]["id"]
    gap_rows = [dict(row) for row in rows]
    gap_rows[0].update(
        {"status": "missing", "severity": "high", "evidence": "原请求未提及", "gap": "缺少该维度的明确决定"}
    )
    gap_coverage = {"domain": "game", "rows": gap_rows}
    gap_normalized, _c = coverage_review(gap_coverage, dims, baseline)
    _items, _r, unresolved = requirements_review({"requirements": []}, dims, gap_normalized)
    check("open gap is rejected", gap_dim in unresolved, "缺口未被识别")
    req = {
        "requirements": [
            {
                "id": "REQ-TEST-1",
                "dimension_id": gap_dim,
                "title": "补齐缺口",
                "requirement": "为该维度写明可执行的需求与默认假设。",
                "acceptance": "需求、验收标准与假设均可检查。",
                "priority": "must",
                "resolution": "supplemented",
            }
        ]
    }
    _items2, req_errors, unresolved2 = requirements_review(req, dims, gap_normalized)
    check("closed gap passes", not req_errors and not unresolved2, "; ".join(req_errors[:3]))
    decisions = {
        "assumptions": [
            {
                "id": "A-TEST-1",
                "text": "默认按单平台 MVP 规划",
                "basis": "请求未指定平台范围",
                "impact": "影响排期与兼容性测试范围",
                "dimension_ids": [gap_dim],
            }
        ],
        "questions": [
            {
                "id": "Q-TEST-1",
                "text": "是否首发多平台？",
                "default": "先单平台，再扩展",
                "needs_confirmation": True,
                "dimension_ids": [gap_dim],
            }
        ],
    }
    check("fixture decisions pass", not decisions_review(decisions, dims))

    with tempfile.TemporaryDirectory(prefix="rw-selftest-") as tmp:
        tmp_path = Path(tmp)
        write_text(tmp_path / "PRECHECK.md", precheck_markdown(pre_detailed))
        write_json(tmp_path / "PRECHECK.json", pre_detailed)
        fixture_state = {
            "slug": "selftest",
            "stage": "done",
            "status": "done",
        }
        render_skip(tmp_path, fixture_state, pre_detailed)
        check("skip render writes report", (tmp_path / "RW_REPORT.md").is_file())
        check("skip render writes pack", (tmp_path / "requirements-pack.json").is_file())
        # Full rendering with one closed gap.
        full_dir = tmp_path / "full"
        full_dir.mkdir()
        errors, unresolved_full = render_full(
            full_dir,
            {"slug": "selftest-full", "precheck_decision": "RW_REQUIRED"},
            pre_vague,
            baseline,
            dims,
            gap_normalized,
            req["requirements"],
            decisions,
        )
        check("full render passes", not errors and not unresolved_full, "; ".join(errors[:3]))
        for name in (
            "C_BASELINE.md",
            "COVERAGE_MATRIX.md",
            "GAPS.md",
            "COMPLETED_REQUIREMENTS.md",
            "DECISIONS_AND_ASSUMPTIONS.md",
            "RW_REPORT.md",
            "requirements-pack.json",
        ):
            check(f"full render writes {name}", (full_dir / name).is_file())
        pack = read_json(full_dir / "requirements-pack.json")
        check("full pack gate passes", pack.get("gate", {}).get("decision") == "PASS", str(pack.get("gate")))

        # Integration installer: refuse an unknown 05 module, otherwise install
        # cleanly and remain idempotent on repeated apply.
        pf = tmp_path / "pf"
        (pf / "modules").mkdir(parents=True)
        (pf / "checks").mkdir()
        (pf / "AGENTS.md").write_text("# PF\n", encoding="utf-8")
        (pf / "INDEX.md").write_text("# INDEX\n", encoding="utf-8")
        (pf / "modules" / "00-intent.md").write_text("# 00\n", encoding="utf-8")
        (pf / "checks" / "foundry_run.py").write_text("print('pf')\n", encoding="utf-8")
        module_path = pf / "modules" / "05-requirements-workshop.md"
        module_path.write_text("# foreign module\n", encoding="utf-8")
        installer = ROOT / "integration" / "install_pf_hook.py"
        proc = subprocess.run(
            [sys.executable, str(installer), "--pf", str(pf), "--apply"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=120,
        )
        check("installer refuses foreign 05 module", proc.returncode != 0, (proc.stdout + proc.stderr)[-300:])
        module_path.unlink()
        proc1 = subprocess.run(
            [sys.executable, str(installer), "--pf", str(pf), "--apply"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=120,
        )
        proc2 = subprocess.run(
            [sys.executable, str(installer), "--pf", str(pf), "--apply"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=120,
        )
        check("installer applies twice", proc1.returncode == 0 and proc2.returncode == 0, (proc2.stdout + proc2.stderr)[-300:])
        check(
            "installer markers are idempotent",
            all(
                (pf / rel).read_text(encoding="utf-8").count(BEGIN_PF_MARKER) == 1
                for rel in ("AGENTS.md", "INDEX.md", "modules/00-intent.md")
            ),
        )
        check(
            "installed 05 module has installer marker",
            module_path.is_file() and "RW-PF-MODULE:05" in module_path.read_text(encoding="utf-8"),
        )
    return not failures, checks + [f"FAILED: {item}" for item in failures]


def cmd_selftest(args) -> int:
    ok, lines = run_selftest()
    if getattr(args, "json", False):
        print(json.dumps({"ok": ok, "checks": lines}, ensure_ascii=False, indent=2))
    else:
        for line in lines:
            print(("PASS " if not line.startswith("FAILED:") else "") + line)
        print("selftest " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Requirements Workshop runner (RW)")
    parser.add_argument("--version", action="version", version="Requirements Workshop 1.0")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("precheck", help="在请求上运行自动预检（不创建运行）")
    p.add_argument("--request-file", required=True)
    p.add_argument("--domain", default="auto", help="auto|game|software|general")
    p.add_argument("--out", help="把预检 JSON 写到指定路径")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_precheck)

    p = sub.add_parser("init", help="创建 RW 运行；覆盖充分时记录并跳过完整审计")
    p.add_argument("--slug", required=True)
    p.add_argument("--request-file", required=True)
    p.add_argument("--domain", default="auto")
    p.add_argument("--runs-root", help="运行根目录（默认 ./output）")
    p.add_argument("--force", action="store_true", help="即使预检通过也执行完整审计")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("status", help="查看 RW 运行状态")
    p.add_argument("--slug", required=True)
    p.add_argument("--runs-root")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("gate", help="校验当前阶段并在通过后推进")
    p.add_argument("--slug", required=True)
    p.add_argument("--runs-root")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_gate)

    p = sub.add_parser("render", help="重新渲染已闭合的审计结果")
    p.add_argument("--slug", required=True)
    p.add_argument("--runs-root")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_render)

    p = sub.add_parser("verify", help="只读复验一个已完成的 RW 运行")
    p.add_argument("--slug", required=True)
    p.add_argument("--runs-root")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("selftest", help="运行正反例自测")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_selftest)
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (ValueError, RuntimeError, OSError) as exc:
        print(f"RW 错误：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
