#!/usr/bin/env python3
"""Generate and record explicit user confirmation for an RW run.

The semantic audit is only a proposal until the user confirms every key
point.  During an audited run, the baseline, coverage audit, and closure
stages each have a checkpoint; the final confirmation additionally requires
all three stage checkpoints.  This helper writes the full key-point
documents and records, and a later edit to the relevant content invalidates
an old confirmation.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SUMMARY_NAME = "CONFIRMATION.md"
RECORD_NAME = "CONFIRMATION.json"
CONFIRMATION_SCOPE = "all_key_points"
COMMON_SOURCE_FILES = ("REQUEST.md", "PRECHECK.json", "requirements-pack.json")
AUDITED_SOURCE_FILES = ("C_BASELINE.json", "COVERAGE.json", "REQUIREMENTS.json", "DECISIONS.json")
STAGE_ORDER = ("baseline", "audit", "closure")
SLUG_RE = re.compile(r"^[A-Za-z0-9\u4e00-\u9fff][A-Za-z0-9\u4e00-\u9fff._-]{0,63}$")
STAGE_INFO = {
    "baseline": {
        "title": "C 基线与范围",
        "source_files": ("REQUEST.md", "PRECHECK.json", "C_BASELINE.json"),
        "summary_file": "CONFIRMATION-01-baseline.md",
        "record_file": "CONFIRMATION-01-baseline.json",
    },
    "audit": {
        "title": "覆盖审计",
        "source_files": ("C_BASELINE.json", "COVERAGE.json"),
        "summary_file": "CONFIRMATION-02-audit.md",
        "record_file": "CONFIRMATION-02-audit.json",
    },
    "closure": {
        "title": "补充需求与决策",
        "source_files": ("C_BASELINE.json", "COVERAGE.json", "REQUIREMENTS.json", "DECISIONS.json"),
        "summary_file": "CONFIRMATION-03-closure.md",
        "record_file": "CONFIRMATION-03-closure.json",
    },
}


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def read_json(path: Path):
    with Path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def default_runs_root() -> Path:
    return ROOT / "output"


def run_dir_for(runs_root: Path, slug: str) -> Path:
    if not isinstance(slug, str) or not SLUG_RE.fullmatch(slug) or slug in {".", ".."}:
        raise ValueError("RW slug 只能包含字母、数字、中文、点、下划线和连字符（1-64 字符，不能含路径）")
    return Path(runs_root) / slug


def load_run(runs_root: Path, slug: str) -> tuple[Path, dict, dict]:
    run_dir = run_dir_for(runs_root, slug)
    state_path = run_dir / "STATE.json"
    pack_path = run_dir / "requirements-pack.json"
    if not state_path.is_file():
        raise RuntimeError(f"未找到 RW 状态：{state_path}；请先运行 init")
    if not pack_path.is_file():
        raise RuntimeError(f"未找到需求包：{pack_path}")
    state = read_json(state_path)
    pack = read_json(pack_path)
    if not isinstance(state, dict) or not isinstance(pack, dict):
        raise RuntimeError("STATE.json 与 requirements-pack.json 必须是 JSON 对象")
    return run_dir, state, pack


def load_state_only(runs_root: Path, slug: str) -> tuple[Path, dict]:
    run_dir = run_dir_for(runs_root, slug)
    state_path = run_dir / "STATE.json"
    if not state_path.is_file():
        raise RuntimeError(f"未找到 RW 状态：{state_path}；请先运行 init")
    state = read_json(state_path)
    if not isinstance(state, dict):
        raise RuntimeError("STATE.json 必须是 JSON 对象")
    return run_dir, state


def validate_finished(state: dict, pack: dict) -> None:
    if state.get("status") != "done" or state.get("stage") != "done":
        raise RuntimeError("RW 运行尚未完成（stage/status 不是 done），不能生成或记录用户确认")
    pack_status = pack.get("status")
    decision = pack.get("gate", {}).get("decision")
    if pack_status == "audited":
        if decision != "PASS":
            raise RuntimeError(f"完整审计 pack 的 gate.decision 不是 PASS：{decision!r}")
    elif pack_status == "skipped":
        if decision != "SKIPPED":
            raise RuntimeError(f"跳过型 pack 的 gate.decision 不是 SKIPPED：{decision!r}")
    else:
        raise RuntimeError(f"未知的 pack.status：{pack_status!r}；不能确认")
    pack_slug = pack.get("run", {}).get("slug") if isinstance(pack.get("run"), dict) else None
    if isinstance(pack_slug, str) and pack_slug and state.get("slug") and pack_slug != state.get("slug"):
        raise RuntimeError(f"pack 与运行 slug 不一致：{pack_slug!r} != {state.get('slug')!r}")


def source_file_names(pack: dict) -> tuple[str, ...]:
    if pack.get("status") == "audited":
        return COMMON_SOURCE_FILES + AUDITED_SOURCE_FILES
    return COMMON_SOURCE_FILES


def snapshot_files(run_dir: Path, names: tuple[str, ...]) -> tuple[dict[str, str], str]:
    hashes: dict[str, str] = {}
    for name in names:
        path = run_dir / name
        if not path.is_file() or path.stat().st_size == 0:
            raise RuntimeError(f"确认所需的产物缺失或为空：{path.name}")
        if name == "requirements-pack.json":
            # generated_at is a render timestamp, not requirement content; a
            # re-render with identical content must not invalidate a confirmation.
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    data.pop("generated_at", None)
                    raw = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
                else:
                    raw = path.read_bytes()
            except (OSError, json.JSONDecodeError):
                raw = path.read_bytes()
            hashes[name] = hashlib.sha256(raw).hexdigest()
        else:
            hashes[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    payload = json.dumps(hashes, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashes, hashlib.sha256(payload).hexdigest()


def source_snapshot(run_dir: Path, pack: dict) -> tuple[dict[str, str], str]:
    return snapshot_files(run_dir, source_file_names(pack))


def stage_snapshot(run_dir: Path, stage: str) -> tuple[dict[str, str], str]:
    return snapshot_files(run_dir, STAGE_INFO[stage]["source_files"])


def one_line(value) -> str:
    return " ".join(str(value or "").split())


def key_point_counts(pack: dict) -> dict:
    if pack.get("status") == "audited":
        return {
            "requirements": len(pack.get("requirements", [])),
            "assumptions": len(pack.get("assumptions", [])),
            "questions": len(pack.get("questions", [])),
            "coverage_dimensions": len(pack.get("coverage", {}).get("rows", [])),
        }
    precheck = pack.get("precheck", {})
    return {
        "requirements": 0,
        "assumptions": len(pack.get("assumptions", [])),
        "questions": len(pack.get("questions", [])),
        "coverage_dimensions": precheck.get("total", 0),
    }


def confirmation_status_label(record: dict) -> str:
    status = record.get("status")
    if status == "confirmed":
        method = record.get("confirmation_method") or "未记录方式"
        return f"已确认全部关键点（{method}，{record.get('confirmed_at') or '未记录时间'}）"
    if status == "rejected":
        return "已驳回（需修改后重新确认）"
    return "待确认（请用户确认全部关键点或提出修改）"


def summary_markdown(run_dir: Path, state: dict, pack: dict, record: dict) -> str:
    slug = str(state.get("slug") or "")
    pf_slug = slug[3:] if slug.startswith("rw-") else slug
    pack_status = pack.get("status")
    precheck = pack.get("precheck", {}) if isinstance(pack.get("precheck"), dict) else {}
    covered = precheck.get("covered_count")
    total = precheck.get("total")
    decision = precheck.get("decision")

    lines: list[str] = [
        f"# 全部关键点确认稿 · {slug}",
        "",
        f"- 生成时间：{record.get('generated_at', '')}",
        f"- 当前确认状态：{confirmation_status_label(record)}",
        f"- 对应 PF run：`{pf_slug}`",
        f"- 产品：{pack.get('product', '')}",
        f"- 核心价值：{pack.get('core_value', '')}",
        f"- 领域：{pack.get('run', {}).get('domain', state.get('domain', ''))}",
        f"- 预检：{decision}；关键词覆盖 {covered}/{total}",
    ]
    if pack_status == "audited":
        gate = pack.get("gate", {})
        coverage = pack.get("coverage", {}).get("summary", {})
        lines.extend(
            [
                f"- 完整审计：gate.decision={gate.get('decision')}；closure_passed={gate.get('closure_passed')}",
                (
                    "- 完整产物 C："
                    f"{coverage.get('total', '')} 个维度；"
                    f"covered {coverage.get('covered', '')} / partial {coverage.get('partial', '')} / "
                    f"missing {coverage.get('missing', '')}；关键缺口 {coverage.get('critical_gaps', '')}"
                ),
                (
                    f"- 补充需求：{len(pack.get('requirements', []))} 条；"
                    f"假设：{len(pack.get('assumptions', []))} 条；"
                    f"待确认问题：{len(pack.get('questions', []))} 个"
                ),
            ]
        )
    elif pack_status == "skipped":
        gate = pack.get("gate", {})
        lines.extend(
            [
                f"- 完整审计：未执行；gate.decision={gate.get('decision')}",
                "- 跳过原因：预检覆盖充分且没有关键维度缺失，因此没有生成补充需求。",
            ]
        )

    stage_lines = stage_status_lines(run_dir, pack)
    if stage_lines:
        lines.extend(["", *stage_lines])
    lines.extend(
        [
            "",
            "## 需要确认的全部关键点",
            "",
            "> 本确认稿不是简要摘要；以下逐项列出本次 RW 的全部关键点，请完整检查。",
            "",
        ]
    )
    if pack_status == "audited":
        baseline = read_json(run_dir / "C_BASELINE.json")
        coverage_rows = pack.get("coverage", {}).get("rows", [])
        if not isinstance(coverage_rows, list):
            coverage_rows = []
        lines.extend(["### C 基线与覆盖缺口（全部维度）", ""])
        for row in coverage_rows:
            if not isinstance(row, dict):
                continue
            dimension_id = str(row.get("dimension_id", ""))
            critical = "关键" if row.get("critical") else "非关键"
            status = str(row.get("status", ""))
            severity = row.get("severity")
            suffix = f"（{severity}）" if severity and status != "covered" else ""
            lines.append(
                f"- `{dimension_id}` {row.get('name', '')}（{critical}）：**{status}**{suffix}"
            )
            evidence = one_line(row.get("evidence"))
            gap = one_line(row.get("gap"))
            if evidence:
                lines.append(f"  - 原请求证据：{evidence}")
            if gap:
                lines.append(f"  - 缺口：{gap}")
        if not coverage_rows:
            lines.append("- （无覆盖矩阵行）")
        lines.append("")
        exclusions = baseline.get("exclusions", [])
        if isinstance(exclusions, list) and exclusions:
            lines.extend(["#### 已排除的骨架维度", ""])
            for item in exclusions:
                if not isinstance(item, dict):
                    continue
                lines.append(
                    f"- `{item.get('dimension_id')}`：{one_line(item.get('reason'))}"
                    f"（依据：{item.get('basis', '')}）"
                )
            lines.append("")
        layers = baseline.get("layers", [])
        dim_to_layer: dict[str, str] = {}
        for layer in layers:
            for dim in layer.get("dimensions", []):
                dim_to_layer[dim.get("id", "")] = layer.get("id", "")
        dim_names = {
            str(row.get("dimension_id", "")): str(row.get("name", ""))
            for row in coverage_rows
            if isinstance(row, dict)
        }
        by_layer: dict[str, list[dict]] = {}
        for item in pack.get("requirements", []):
            layer_id = dim_to_layer.get(item.get("dimension_id", ""), "other")
            by_layer.setdefault(layer_id, []).append(item)
        requirement_count = len(pack.get("requirements", []))
        lines.extend([f"### 补充需求（全部 {requirement_count} 条）", ""])
        for layer in layers:
            items = by_layer.get(layer.get("id", ""), [])
            if not items:
                continue
            lines.append(f"#### {layer.get('name', layer.get('id', ''))}")
            lines.append("")
            for item in items:
                dimension_id = str(item.get("dimension_id", ""))
                dimension_name = dim_names.get(dimension_id, "")
                suffix = f"（{dimension_name}）" if dimension_name else ""
                lines.append(
                    f"##### `{item.get('id')}`（{item.get('priority')}）{item.get('title', '')}"
                )
                lines.append(f"- 维度：`{dimension_id}`{suffix}")
                lines.append(f"- 需求：{one_line(item.get('requirement'))}")
                lines.append(f"- 验收：{one_line(item.get('acceptance'))}")
                lines.append("")
        unknown = by_layer.get("other", [])
        if unknown:
            lines.append("#### 其他")
            lines.append("")
            for item in unknown:
                lines.append(
                    f"##### `{item.get('id')}`（{item.get('priority')}）{item.get('title', '')}"
                )
                lines.append(f"- 维度：`{item.get('dimension_id', '')}`")
                lines.append(f"- 需求：{one_line(item.get('requirement'))}")
                lines.append(f"- 验收：{one_line(item.get('acceptance'))}")
                lines.append("")
        if requirement_count == 0:
            lines.append("- （无补充需求）")
            lines.append("")
    else:
        precheck_full = read_json(run_dir / "PRECHECK.json")
        lines.extend(["### 跳过完整审计的依据（全部维度）", ""])
        lines.append(
            f"- 预检决策：{precheck_full.get('decision')}；覆盖 {precheck_full.get('covered_count')}/"
            f"{precheck_full.get('total')}；阈值 {precheck_full.get('threshold')}"
        )
        reasons = precheck_full.get("reasons") or []
        for reason in reasons:
            lines.append(f"- 预检理由：{one_line(reason)}")
        if not reasons:
            lines.append("- 预检理由：无")
        covered_items = [item for item in (precheck_full.get("covered") or []) if isinstance(item, dict)]
        missing_items = [item for item in (precheck_full.get("missing") or []) if isinstance(item, dict)]
        if covered_items or missing_items:
            lines.extend(["", "#### 预检覆盖的全部维度", ""])
            for item in covered_items:
                signals = "、".join(str(signal) for signal in item.get("matched_signals", []))
                lines.append(
                    f"- `{item.get('id', '')}` {item.get('name', '')}（"
                    f"{'关键' if item.get('critical') else '非关键'}）：**covered**；"
                    f"命中信号：{signals or '（未记录）'}"
                )
            for item in missing_items:
                lines.append(
                    f"- `{item.get('id', '')}` {item.get('name', '')}（"
                    f"{'关键' if item.get('critical') else '非关键'}）：**missing**"
                )
        lines.extend(["", "请确认是否接受“跳过完整审计”的结论；如不接受，要求重新完整审计。", ""])

    assumptions = pack.get("assumptions") or []
    if assumptions:
        lines.extend([f"## 已采用的假设（全部 {len(assumptions)} 条）", ""])
        for item in assumptions:
            lines.append(f"- `{item.get('id')}`：{one_line(item.get('text'))}")
            if item.get("basis"):
                lines.append(f"  - 依据：{one_line(item.get('basis'))}")
            if item.get("impact"):
                lines.append(f"  - 影响：{one_line(item.get('impact'))}")
            dimension_ids = item.get("dimension_ids")
            if isinstance(dimension_ids, list) and dimension_ids:
                lines.append("  - 关联维度：" + "、".join(str(dim) for dim in dimension_ids))
        lines.append("")
    questions = pack.get("questions") or []
    if questions:
        lines.extend([f"## 需要你确认的问题与默认路径（全部 {len(questions)} 个）", ""])
        for item in questions:
            flag = "（需确认）" if item.get("needs_confirmation") else ""
            lines.append(f"- `{item.get('id')}`{flag}：{one_line(item.get('text'))}")
            lines.append(f"  - 默认路径：{one_line(item.get('default'))}")
            dimension_ids = item.get("dimension_ids")
            if isinstance(dimension_ids, list) and dimension_ids:
                lines.append("  - 关联维度：" + "、".join(str(dim) for dim in dimension_ids))
        lines.append("")

    if record.get("status") == "confirmed":
        lines.extend(
            [
                "## 确认记录",
                "",
                f"- 确认时间：{record.get('confirmed_at', '')}",
                f"- 确认方式：{record.get('confirmation_method', '')}",
                f"- 用户依据：{record.get('evidence', '')}",
                "",
            ]
        )
    elif record.get("status") == "rejected" and record.get("rejection_note"):
        lines.extend(["## 当前处理", "", f"- 用户要求修改：{record.get('rejection_note')}", ""])

    lines.extend(
        [
            "## 完整内容与读取顺序",
            "",
            f"- 运行目录：`{run_dir}`",
            "- 机器可读需求包：`requirements-pack.json`",
            "- 人类可读报告：`RW_REPORT.md`",
        ]
    )
    if pack_status == "audited":
        lines.extend(
            [
                "- 完整需求明细：`REQUIREMENTS.json`",
                "- 假设与问题：`DECISIONS.json`",
            ]
        )
    else:
        lines.extend(
            [
                "- 跳过决定与覆盖证据：`PRECHECK.json`、`PRECHECK.md`",
            ]
        )
    lines.extend(
        [
            "- 确认记录：`CONFIRMATION.json`",
            "",
            "## 如何确认",
            "",
            "请逐项确认以上全部关键点：C 基线与覆盖缺口、全部补充需求及验收标准、全部假设、"
            "全部问题默认路径和门禁结论。如果全部同意，请明确回复“确认全部关键点”；"
            "如果需要调整，请指出需要修改的 REQ、ASM、Q 编号或维度。不得只确认简要摘要。",
            "",
            "在用户明确确认全部关键点之前，PF 不得进入生产。PF 记录用户确认时必须显式加 "
            "`--all-key-points`，并运行确认检查；只有 `CONFIRMATION.json` 的 "
            "`status=confirmed`、`confirmation_scope=all_key_points` 且检查退出 0，才可继续。"
            "最终确认前，`baseline`、`audit`、`closure` 三个执行阶段必须已分别由用户确认全部关键点。",
            "",
        ]
    )
    return "\n".join(lines)


def write_confirmation(run_dir: Path, state: dict, pack: dict, record: dict) -> None:
    write_json(run_dir / RECORD_NAME, record)
    write_text(run_dir / SUMMARY_NAME, summary_markdown(run_dir, state, pack, record))


def initial_record(state: dict, pack: dict, hashes: dict[str, str], digest: str) -> dict:
    return {
        "schema_version": "1.0",
        "tool": "requirements-workshop-confirmation",
        "slug": state.get("slug"),
        "status": "pending",
        "summary_file": SUMMARY_NAME,
        "confirmation_scope": CONFIRMATION_SCOPE,
        "confirmed_key_points": None,
        "key_points": key_point_counts(pack),
        "pack_status": pack.get("status"),
        "pack_gate": pack.get("gate", {}).get("decision"),
        "source_sha256": digest,
        "source_files": hashes,
        "generated_at": now_iso(),
        "confirmed_at": None,
        "confirmed_by": None,
        "confirmation_method": None,
        "evidence": None,
        "rejected_at": None,
        "rejection_note": None,
        "history": [
            {
                "at": now_iso(),
                "action": "pending",
                "note": "生成包含全部关键点的确认稿，等待用户确认。",
                "source_sha256": digest,
            }
        ],
    }


def load_existing_record(run_dir: Path) -> dict | None:
    path = run_dir / RECORD_NAME
    if not path.is_file():
        return None
    record = read_json(path)
    if not isinstance(record, dict):
        raise RuntimeError(f"{RECORD_NAME} 必须是 JSON 对象")
    return record


def refresh_record(run_dir: Path, state: dict, pack: dict, existing: dict | None) -> dict:
    hashes, digest = source_snapshot(run_dir, pack)
    if existing is None:
        return initial_record(state, pack, hashes, digest)
    record = dict(existing)
    history = record.get("history")
    history = list(history) if isinstance(history, list) else []
    scope_ok = (
        record.get("confirmation_scope") == CONFIRMATION_SCOPE
        and (record.get("status") != "confirmed" or record.get("confirmed_key_points") == "all")
    )
    if record.get("source_sha256") != digest or not scope_ok:
        if record.get("source_sha256") != digest:
            note = "需求内容已变化，旧确认失效，需要重新向用户确认全部关键点。"
        else:
            note = "确认范围已升级为全部关键点，旧确认失效，需要重新向用户确认全部关键点。"
        record.update(
            {
                "status": "pending",
                "source_sha256": digest,
                "source_files": hashes,
                "confirmation_scope": CONFIRMATION_SCOPE,
                "confirmed_key_points": None,
                "key_points": key_point_counts(pack),
                "generated_at": now_iso(),
                "confirmed_at": None,
                "confirmed_by": None,
                "confirmation_method": None,
                "evidence": None,
                "rejected_at": None,
                "rejection_note": None,
            }
        )
        history.append(
            {
                "at": now_iso(),
                "action": "pending",
                "note": note,
                "source_sha256": digest,
            }
        )
    else:
        record["source_files"] = hashes
        record["pack_status"] = pack.get("status")
        record["pack_gate"] = pack.get("gate", {}).get("decision")
        record["generated_at"] = now_iso()
        record["confirmation_scope"] = CONFIRMATION_SCOPE
        record["confirmed_key_points"] = "all" if record.get("status") == "confirmed" else None
        record["key_points"] = key_point_counts(pack)
    record["slug"] = state.get("slug")
    record["summary_file"] = SUMMARY_NAME
    record["history"] = history
    return record


def cmd_summary(args) -> int:
    if getattr(args, "stage", None):
        return cmd_stage_summary(args)
    runs_root = Path(args.runs_root) if args.runs_root else default_runs_root()
    run_dir, state, pack = load_run(runs_root, args.slug)
    validate_finished(state, pack)
    existing = load_existing_record(run_dir)
    record = refresh_record(run_dir, state, pack, existing)
    write_confirmation(run_dir, state, pack, record)
    print(f"确认稿已生成：{run_dir / SUMMARY_NAME}")
    print(f"确认记录：{run_dir / RECORD_NAME}")
    print(f"当前状态：{confirmation_status_label(record)}。")
    print("请向用户完整展示确认稿中的全部关键点并取得明确确认；不得只给简要摘要。")
    return 0


def cmd_confirm(args) -> int:
    if getattr(args, "stage", None):
        return cmd_stage_confirm(args)
    if not getattr(args, "all_key_points", False):
        raise RuntimeError(
            "记录确认必须显式加上 --all-key-points；确认范围是全部关键点，不得只确认简要内容"
        )
    runs_root = Path(args.runs_root) if args.runs_root else default_runs_root()
    run_dir, state, pack = load_run(runs_root, args.slug)
    validate_finished(state, pack)
    existing = load_existing_record(run_dir)
    if existing is None:
        raise RuntimeError("尚无确认稿；请先运行 summary 并向用户展示，不能直接记录确认")
    hashes, digest = source_snapshot(run_dir, pack)
    if existing.get("source_sha256") != digest:
        raise RuntimeError("需求内容已变化，旧确认稿已过期；请重新运行 summary 并向用户确认")
    if not (run_dir / SUMMARY_NAME).is_file() or (run_dir / SUMMARY_NAME).stat().st_size == 0:
        raise RuntimeError("确认稿 CONFIRMATION.md 缺失或为空；请先运行 summary")
    stage_errors = stage_confirmation_errors(run_dir, pack)
    if stage_errors:
        raise RuntimeError("必须先完成执行过程中的全部阶段确认：" + "；".join(stage_errors))
    if (
        existing.get("status") == "confirmed"
        and existing.get("confirmation_scope") == CONFIRMATION_SCOPE
        and existing.get("confirmed_key_points") == "all"
    ):
        print(f"当前需求内容已处于用户对全部关键点的确认状态：{run_dir / RECORD_NAME}")
        return 0
    record = dict(existing)
    history = record.get("history")
    history = list(history) if isinstance(history, list) else []
    at = now_iso()
    key_points = key_point_counts(pack)
    record.update(
        {
            "status": "confirmed",
            "source_sha256": digest,
            "source_files": hashes,
            "confirmation_scope": CONFIRMATION_SCOPE,
            "confirmed_key_points": "all",
            "key_points": key_points,
            "pack_status": pack.get("status"),
            "pack_gate": pack.get("gate", {}).get("decision"),
            "confirmed_at": at,
            "confirmed_by": "user",
            "confirmation_method": args.method,
            "evidence": args.evidence.strip(),
            "rejected_at": None,
            "rejection_note": None,
            "generated_at": at,
        }
    )
    history.append(
        {
            "at": at,
            "action": "confirmed",
            "method": args.method,
            "by": "user",
            "evidence": args.evidence.strip(),
            "scope": CONFIRMATION_SCOPE,
            "confirmed_key_points": "all",
            "key_points": key_points,
            "source_sha256": digest,
        }
    )
    record["history"] = history
    write_confirmation(run_dir, state, pack, record)
    print(f"已记录用户对全部关键点的确认：{run_dir / RECORD_NAME}")
    return 0


def cmd_reject(args) -> int:
    if getattr(args, "stage", None):
        return cmd_stage_reject(args)
    runs_root = Path(args.runs_root) if args.runs_root else default_runs_root()
    run_dir, state, pack = load_run(runs_root, args.slug)
    validate_finished(state, pack)
    existing = load_existing_record(run_dir)
    if existing is None:
        raise RuntimeError("尚无确认稿；请先运行 summary 并向用户展示，再记录修改意见")
    hashes, digest = source_snapshot(run_dir, pack)
    if existing.get("source_sha256") != digest:
        raise RuntimeError("需求内容已变化，旧确认稿已过期；请重新运行 summary")
    record = dict(existing)
    history = record.get("history")
    history = list(history) if isinstance(history, list) else []
    at = now_iso()
    record.update(
        {
            "status": "rejected",
            "source_sha256": digest,
            "source_files": hashes,
            "confirmation_scope": CONFIRMATION_SCOPE,
            "confirmed_key_points": None,
            "key_points": key_point_counts(pack),
            "pack_status": pack.get("status"),
            "pack_gate": pack.get("gate", {}).get("decision"),
            "confirmed_at": None,
            "confirmed_by": None,
            "confirmation_method": None,
            "evidence": None,
            "rejected_at": at,
            "rejection_note": args.note.strip(),
            "generated_at": at,
        }
    )
    history.append(
        {
            "at": at,
            "action": "rejected",
            "note": args.note.strip(),
            "source_sha256": digest,
        }
    )
    record["history"] = history
    write_confirmation(run_dir, state, pack, record)
    print(f"已记录用户驳回/修改意见：{run_dir / RECORD_NAME}")
    return 0


def cmd_check(args) -> int:
    if getattr(args, "stage", None):
        return cmd_stage_check(args)
    runs_root = Path(args.runs_root) if args.runs_root else default_runs_root()
    run_dir, state, pack = load_run(runs_root, args.slug)
    errors = final_confirmation_errors(run_dir, state, pack)
    if errors:
        print("确认检查 FAIL：" + "；".join(errors))
        return 1
    print(f"确认检查 PASS：{run_dir}（用户已确认全部关键点）")
    return 0


def stage_key_points(run_dir: Path, stage: str) -> dict:
    if stage == "baseline":
        baseline = read_json(run_dir / "C_BASELINE.json")
        layers = baseline.get("layers", [])
        return {
            "layers": len(layers),
            "dimensions": sum(len(layer.get("dimensions", [])) for layer in layers),
            "exclusions": len(baseline.get("exclusions", [])),
            "calibration": len(baseline.get("calibration", [])),
        }
    if stage == "audit":
        coverage = read_json(run_dir / "COVERAGE.json")
        rows = coverage.get("rows", [])
        return {
            "coverage_dimensions": len(rows),
            "covered": sum(1 for row in rows if row.get("status") == "covered"),
            "partial": sum(1 for row in rows if row.get("status") == "partial"),
            "missing": sum(1 for row in rows if row.get("status") == "missing"),
        }
    requirements = read_json(run_dir / "REQUIREMENTS.json")
    decisions = read_json(run_dir / "DECISIONS.json")
    return {
        "requirements": len(requirements.get("requirements", [])),
        "assumptions": len(decisions.get("assumptions", [])),
        "questions": len(decisions.get("questions", [])),
    }


def stage_markdown(run_dir: Path, state: dict, stage: str, record: dict) -> str:
    info = STAGE_INFO[stage]
    baseline = read_json(run_dir / "C_BASELINE.json")
    precheck_path = run_dir / "PRECHECK.json"
    precheck = read_json(precheck_path) if precheck_path.is_file() else {}
    slug = str(state.get("slug") or "")
    pf_slug = slug[3:] if slug.startswith("rw-") else slug
    lines: list[str] = [
        f"# 关键点确认 · {info['title']} · {slug}",
        "",
        f"- 生成时间：{record.get('generated_at', '')}",
        f"- 当前确认状态：{confirmation_status_label(record)}",
        f"- 对应 PF run：`{pf_slug}`",
        f"- 执行阶段：`{stage}`（{info['title']}）",
        f"- 产品：{baseline.get('product', '')}",
        f"- 核心价值：{baseline.get('core_value', '')}",
        f"- 领域：{state.get('domain', baseline.get('domain', ''))}",
    ]
    if precheck:
        lines.append(
            f"- 预检：{precheck.get('decision')}；关键词覆盖 "
            f"{precheck.get('covered_count')}/{precheck.get('total')}"
        )
    lines.extend(
        [
            "",
            "> 本确认稿列出本执行阶段的全部关键点，不是简要摘要。请完整检查后再确认。",
            "",
        ]
    )

    if stage == "baseline":
        lines.extend(["## C 基线（全部层与维度）", ""])
        layers = baseline.get("layers", [])
        for layer in layers:
            lines.append(f"### {layer.get('name', layer.get('id', ''))}")
            lines.append("")
            for dim in layer.get("dimensions", []):
                critical = "关键" if dim.get("critical") else "非关键"
                lines.append(
                    f"- **`{dim.get('id')}` {dim.get('name', '')}**（{critical}；"
                    f"origin={dim.get('origin', '')}）"
                )
                if dim.get("need"):
                    lines.append(f"  - 需要：{one_line(dim.get('need'))}")
                if dim.get("acceptance"):
                    lines.append(f"  - 验收：{one_line(dim.get('acceptance'))}")
                if dim.get("reason"):
                    lines.append(f"  - 新增原因：{one_line(dim.get('reason'))}")
            lines.append("")
        exclusions = baseline.get("exclusions") or []
        lines.extend([f"## 排除项（全部 {len(exclusions)} 条）", ""])
        if exclusions:
            for item in exclusions:
                confirmed = "；用户已确认" if item.get("confirmed_by_user") else ""
                lines.append(
                    f"- `{item.get('dimension_id')}`：{one_line(item.get('reason'))}"
                    f"（依据：{item.get('basis', '')}{confirmed}）"
                )
        else:
            lines.append("- 无")
        lines.append("")
        calibration = baseline.get("calibration") or []
        lines.extend([f"## 校准记录（全部 {len(calibration)} 条）", ""])
        if calibration:
            for item in calibration:
                lines.append(
                    f"- {item.get('decision')} `{item.get('target', '')}`"
                    f"（source={item.get('source', '')}）：{one_line(item.get('reason'))}"
                )
        else:
            lines.append("- 无")
        lines.append("")
    elif stage == "audit":
        coverage = read_json(run_dir / "COVERAGE.json")
        rows = coverage.get("rows", [])
        lines.extend(["## 覆盖审计（全部维度）", ""])
        for row in rows:
            critical = "关键" if row.get("critical") else "非关键"
            status = str(row.get("status", ""))
            severity = row.get("severity")
            suffix = f"（{severity}）" if severity and status != "covered" else ""
            lines.append(
                f"- `{row.get('dimension_id', '')}` {row.get('name', '')}（"
                f"{row.get('layer', '')}；{critical}）：**{status}**{suffix}"
            )
            if row.get("evidence"):
                lines.append(f"  - 原请求证据：{one_line(row.get('evidence'))}")
            if row.get("gap"):
                lines.append(f"  - 缺口：{one_line(row.get('gap'))}")
        lines.append("")
        lines.extend(["## 覆盖摘要", ""])
        lines.append(
            f"- 总维度：{len(rows)}；covered "
            f"{sum(1 for row in rows if row.get('status') == 'covered')} / partial "
            f"{sum(1 for row in rows if row.get('status') == 'partial')} / missing "
            f"{sum(1 for row in rows if row.get('status') == 'missing')}"
        )
        lines.append("")
    else:
        requirements_doc = read_json(run_dir / "REQUIREMENTS.json")
        decisions = read_json(run_dir / "DECISIONS.json")
        requirements = requirements_doc.get("requirements", [])
        baselines_layers = baseline.get("layers", [])
        dim_to_layer: dict[str, str] = {}
        dim_names: dict[str, str] = {}
        for layer in baselines_layers:
            for dim in layer.get("dimensions", []):
                dim_to_layer[dim.get("id", "")] = layer.get("id", "")
                dim_names[dim.get("id", "")] = dim.get("name", "")
        by_layer: dict[str, list[dict]] = {}
        for item in requirements:
            layer_id = dim_to_layer.get(item.get("dimension_id", ""), "other")
            by_layer.setdefault(layer_id, []).append(item)
        lines.extend([f"## 补充需求（全部 {len(requirements)} 条）", ""])
        for layer in baselines_layers:
            items = by_layer.get(layer.get("id", ""), [])
            if not items:
                continue
            lines.append(f"### {layer.get('name', layer.get('id', ''))}")
            lines.append("")
            for item in items:
                dimension_id = str(item.get("dimension_id", ""))
                dimension_name = dim_names.get(dimension_id, "")
                suffix = f"（{dimension_name}）" if dimension_name else ""
                lines.append(
                    f"#### `{item.get('id')}`（{item.get('priority')}）{item.get('title', '')}"
                )
                lines.append(f"- 维度：`{dimension_id}`{suffix}")
                lines.append(f"- 需求：{one_line(item.get('requirement'))}")
                lines.append(f"- 验收：{one_line(item.get('acceptance'))}")
                lines.append("")
        unknown = by_layer.get("other", [])
        if unknown:
            lines.extend(["### 其他", ""])
            for item in unknown:
                lines.append(
                    f"#### `{item.get('id')}`（{item.get('priority')}）{item.get('title', '')}"
                )
                lines.append(f"- 维度：`{item.get('dimension_id', '')}`")
                lines.append(f"- 需求：{one_line(item.get('requirement'))}")
                lines.append(f"- 验收：{one_line(item.get('acceptance'))}")
                lines.append("")
        if not requirements:
            lines.append("- 无")
            lines.append("")
        assumptions = decisions.get("assumptions") or []
        lines.extend([f"## 已采用的假设（全部 {len(assumptions)} 条）", ""])
        if assumptions:
            for item in assumptions:
                lines.append(f"- `{item.get('id')}`：{one_line(item.get('text'))}")
                if item.get("basis"):
                    lines.append(f"  - 依据：{one_line(item.get('basis'))}")
                if item.get("impact"):
                    lines.append(f"  - 影响：{one_line(item.get('impact'))}")
                dimension_ids = item.get("dimension_ids")
                if isinstance(dimension_ids, list) and dimension_ids:
                    lines.append("  - 关联维度：" + "、".join(str(dim) for dim in dimension_ids))
        else:
            lines.append("- 无")
        lines.append("")
        questions = decisions.get("questions") or []
        lines.extend([f"## 需要你确认的问题与默认路径（全部 {len(questions)} 个）", ""])
        if questions:
            for item in questions:
                flag = "（需确认）" if item.get("needs_confirmation") else ""
                lines.append(f"- `{item.get('id')}`{flag}：{one_line(item.get('text'))}")
                lines.append(f"  - 默认路径：{one_line(item.get('default'))}")
                dimension_ids = item.get("dimension_ids")
                if isinstance(dimension_ids, list) and dimension_ids:
                    lines.append("  - 关联维度：" + "、".join(str(dim) for dim in dimension_ids))
        else:
            lines.append("- 无")
        lines.append("")

    if record.get("status") == "confirmed":
        lines.extend(
            [
                "## 本阶段确认记录",
                "",
                f"- 确认时间：{record.get('confirmed_at', '')}",
                f"- 确认方式：{record.get('confirmation_method', '')}",
                f"- 用户依据：{record.get('evidence', '')}",
                "",
            ]
        )
    elif record.get("status") == "rejected" and record.get("rejection_note"):
        lines.extend(["## 当前处理", "", f"- 用户要求修改：{record.get('rejection_note')}", ""])

    lines.extend(
        [
            "## 本阶段文件",
            "",
            "- 阶段产物：" + "、".join(f"`{name}`" for name in info["source_files"]),
            f"- 确认记录：`{info['record_file']}`",
            f"- 完整确认稿：`{info['summary_file']}`",
            "",
            "## 如何确认",
            "",
            "请完整确认本阶段全部关键点。如果全部同意，请明确回复“确认本阶段全部关键点”；"
            "如果需要调整，请指出需要修改的 REQ、ASM、Q 编号或字段。不得只确认简要内容。",
            "",
            f"PF 记录本阶段确认时必须运行含 `--stage {stage} --all-key-points` 的 "
            "`rw_confirm.py confirm`；未确认不得进入下一阶段。",
            "",
        ]
    )
    return "\n".join(lines)


def stage_record_path(run_dir: Path, stage: str) -> Path:
    return run_dir / STAGE_INFO[stage]["record_file"]


def stage_summary_path(run_dir: Path, stage: str) -> Path:
    return run_dir / STAGE_INFO[stage]["summary_file"]


def load_stage_record(run_dir: Path, stage: str) -> dict | None:
    path = stage_record_path(run_dir, stage)
    if not path.is_file():
        return None
    record = read_json(path)
    if not isinstance(record, dict):
        raise RuntimeError(f"{STAGE_INFO[stage]['record_file']} 必须是 JSON 对象")
    return record


def initial_stage_record(state: dict, stage: str, hashes: dict[str, str], digest: str) -> dict:
    return {
        "schema_version": "1.0",
        "tool": "requirements-workshop-confirmation",
        "kind": "stage_checkpoint",
        "stage": stage,
        "stage_title": STAGE_INFO[stage]["title"],
        "slug": state.get("slug"),
        "status": "pending",
        "summary_file": STAGE_INFO[stage]["summary_file"],
        "confirmation_scope": CONFIRMATION_SCOPE,
        "confirmed_key_points": None,
        "key_points": {},
        "source_sha256": digest,
        "source_files": hashes,
        "generated_at": now_iso(),
        "confirmed_at": None,
        "confirmed_by": None,
        "confirmation_method": None,
        "evidence": None,
        "rejected_at": None,
        "rejection_note": None,
        "history": [
            {
                "at": now_iso(),
                "action": "pending",
                "note": "生成包含本阶段全部关键点的确认稿，等待用户确认。",
                "source_sha256": digest,
            }
        ],
    }


def refresh_stage_record(
    run_dir: Path, state: dict, stage: str, existing: dict | None
) -> dict:
    hashes, digest = stage_snapshot(run_dir, stage)
    if existing is None:
        record = initial_stage_record(state, stage, hashes, digest)
        record["key_points"] = stage_key_points(run_dir, stage)
        return record
    record = dict(existing)
    history = record.get("history")
    history = list(history) if isinstance(history, list) else []
    scope_ok = (
        record.get("confirmation_scope") == CONFIRMATION_SCOPE
        and (record.get("status") != "confirmed" or record.get("confirmed_key_points") == "all")
    )
    if record.get("source_sha256") != digest or not scope_ok:
        if record.get("source_sha256") != digest:
            note = "本阶段关键内容已变化，旧确认失效，需要重新向用户确认全部关键点。"
        else:
            note = "确认范围已升级为全部关键点，旧确认失效，需要重新向用户确认全部关键点。"
        record.update(
            {
                "status": "pending",
                "source_sha256": digest,
                "source_files": hashes,
                "confirmation_scope": CONFIRMATION_SCOPE,
                "confirmed_key_points": None,
                "key_points": stage_key_points(run_dir, stage),
                "generated_at": now_iso(),
                "confirmed_at": None,
                "confirmed_by": None,
                "confirmation_method": None,
                "evidence": None,
                "rejected_at": None,
                "rejection_note": None,
            }
        )
        history.append(
            {
                "at": now_iso(),
                "action": "pending",
                "note": note,
                "source_sha256": digest,
            }
        )
    else:
        record["source_files"] = hashes
        record["confirmation_scope"] = CONFIRMATION_SCOPE
        record["confirmed_key_points"] = "all" if record.get("status") == "confirmed" else None
        record["key_points"] = stage_key_points(run_dir, stage)
        record["generated_at"] = now_iso()
    record["slug"] = state.get("slug")
    record["stage"] = stage
    record["stage_title"] = STAGE_INFO[stage]["title"]
    record["summary_file"] = STAGE_INFO[stage]["summary_file"]
    record["history"] = history
    return record


def write_stage_confirmation(run_dir: Path, state: dict, stage: str, record: dict) -> None:
    write_json(stage_record_path(run_dir, stage), record)
    write_text(stage_summary_path(run_dir, stage), stage_markdown(run_dir, state, stage, record))


def stage_record_errors(run_dir: Path, stage: str) -> list[str]:
    errors: list[str] = []
    info = STAGE_INFO[stage]
    summary_path = stage_summary_path(run_dir, stage)
    record_path = stage_record_path(run_dir, stage)
    if not record_path.is_file():
        return [f"{stage} 尚未确认（缺少 {info['record_file']}）"]
    if not summary_path.is_file() or summary_path.stat().st_size == 0:
        errors.append(f"{stage} 的确认稿缺失或为空")
    try:
        record = read_json(record_path)
    except (OSError, json.JSONDecodeError) as exc:
        return errors + [f"{stage} 确认记录无法读取：{exc}"]
    if record.get("status") != "confirmed":
        errors.append(f"{stage} 尚未确认（status={record.get('status')!r}）")
    record_stage = record.get("stage")
    if record_stage is not None and record_stage != stage:
        errors.append(f"{stage} 确认记录的 stage {record_stage!r} 与阶段不一致")
    state_path = run_dir / "STATE.json"
    if state_path.is_file():
        try:
            state = read_json(state_path)
        except (OSError, json.JSONDecodeError):
            state = None
        if isinstance(state, dict) and record.get("slug") is not None:
            if record.get("slug") != state.get("slug"):
                errors.append(f"{stage} 确认记录的 slug 与运行不一致")
    if (
        record.get("confirmation_scope") != CONFIRMATION_SCOPE
        or record.get("confirmed_key_points") != "all"
    ):
        errors.append(f"{stage} 的确认没有覆盖全部关键点")
    try:
        _hashes, digest = stage_snapshot(run_dir, stage)
    except RuntimeError as exc:
        return errors + [f"{stage} 所需文件缺失：{exc}"]
    if record.get("source_sha256") != digest:
        errors.append(f"{stage} 的关键内容已变化，旧确认失效")
    return errors


def previous_stage_errors(run_dir: Path, stage: str) -> list[str]:
    errors: list[str] = []
    for previous in STAGE_ORDER[: STAGE_ORDER.index(stage)]:
        errors.extend(stage_record_errors(run_dir, previous))
    return errors


def stage_confirmation_errors(run_dir: Path, pack: dict) -> list[str]:
    if pack.get("status") != "audited":
        return []
    errors: list[str] = []
    for stage in STAGE_ORDER:
        errors.extend(stage_record_errors(run_dir, stage))
    return errors


def final_confirmation_errors(run_dir: Path, state: dict, pack: dict) -> list[str]:
    """Validate the final all-key-points confirmation bound to current content."""
    errors: list[str] = []
    try:
        validate_finished(state, pack)
    except RuntimeError as exc:
        return [str(exc)]
    errors.extend(stage_confirmation_errors(run_dir, pack))
    record = load_existing_record(run_dir)
    if record is None:
        return errors + ["缺少 CONFIRMATION.json；先运行 summary 并取得用户确认"]
    if not (run_dir / SUMMARY_NAME).is_file() or (run_dir / SUMMARY_NAME).stat().st_size == 0:
        errors.append("缺少 CONFIRMATION.md；先运行 summary")
    try:
        _hashes, digest = source_snapshot(run_dir, pack)
    except RuntimeError as exc:
        return errors + [str(exc)]
    if record.get("source_sha256") != digest:
        errors.append("需求内容已变化，旧确认失效；请重新生成确认稿并请用户确认")
    if record.get("status") != "confirmed":
        errors.append(f"当前确认状态为 {record.get('status')!r}，尚未得到用户明确确认")
    if (
        record.get("confirmation_scope") != CONFIRMATION_SCOPE
        or record.get("confirmed_key_points") != "all"
    ):
        errors.append("当前确认记录没有覆盖全部关键点")
    if record.get("slug") is not None and state.get("slug") and record.get("slug") != state.get("slug"):
        errors.append("确认记录的 slug 与运行不一致")
    return errors


def stage_status_lines(run_dir: Path, pack: dict) -> list[str]:
    if pack.get("status") != "audited":
        return []
    lines = ["## 阶段关键点确认记录", ""]
    for stage in STAGE_ORDER:
        info = STAGE_INFO[stage]
        record_path = stage_record_path(run_dir, stage)
        if not record_path.is_file():
            lines.append(f"- `{stage}`（{info['title']}）：尚未确认")
            continue
        try:
            record = read_json(record_path)
        except (OSError, json.JSONDecodeError) as exc:
            lines.append(f"- `{stage}`（{info['title']}）：记录无法读取（{exc}）")
            continue
        errors = stage_record_errors(run_dir, stage)
        if errors:
            lines.append(f"- `{stage}`（{info['title']}）：未通过（{errors[0]}）")
        else:
            lines.append(
                f"- `{stage}`（{info['title']}）：已确认全部关键点"
                f"（{record.get('confirmation_method')}，{record.get('confirmed_at')}）"
            )
    lines.append("")
    return lines


def cmd_stage_summary(args) -> int:
    runs_root = Path(args.runs_root) if args.runs_root else default_runs_root()
    run_dir, state = load_state_only(runs_root, args.slug)
    stage = args.stage
    existing = load_stage_record(run_dir, stage)
    record = refresh_stage_record(run_dir, state, stage, existing)
    write_stage_confirmation(run_dir, state, stage, record)
    print(f"阶段确认稿已生成：{stage_summary_path(run_dir, stage)}")
    print(f"阶段确认记录：{stage_record_path(run_dir, stage)}")
    print(f"当前状态：{confirmation_status_label(record)}。")
    print("请向用户完整展示本阶段确认稿中的全部关键点并取得明确确认；不得只给简要摘要。")
    return 0


def cmd_stage_confirm(args) -> int:
    if not getattr(args, "all_key_points", False):
        raise RuntimeError(
            "记录阶段确认必须显式加上 --all-key-points；确认范围是本阶段全部关键点，不得只确认简要内容"
        )
    runs_root = Path(args.runs_root) if args.runs_root else default_runs_root()
    run_dir, state = load_state_only(runs_root, args.slug)
    stage = args.stage
    existing = load_stage_record(run_dir, stage)
    if existing is None:
        raise RuntimeError(
            f"尚无 {stage} 阶段确认稿；请先运行 summary --stage {stage} 并向用户完整展示"
        )
    hashes, digest = stage_snapshot(run_dir, stage)
    if existing.get("source_sha256") != digest:
        raise RuntimeError(
            f"{stage} 阶段关键内容已变化，旧确认稿已过期；请重新运行 summary --stage {stage} 并向用户确认"
        )
    summary_path = stage_summary_path(run_dir, stage)
    if not summary_path.is_file() or summary_path.stat().st_size == 0:
        raise RuntimeError(f"{stage} 阶段确认稿缺失或为空；请先运行 summary --stage {stage}")
    previous_errors = previous_stage_errors(run_dir, stage)
    if previous_errors:
        raise RuntimeError("必须先完成前置阶段确认：" + "；".join(previous_errors))
    if (
        existing.get("status") == "confirmed"
        and existing.get("confirmation_scope") == CONFIRMATION_SCOPE
        and existing.get("confirmed_key_points") == "all"
    ):
        print(f"当前 {stage} 阶段已处于全部关键点确认状态：{stage_record_path(run_dir, stage)}")
        return 0
    record = dict(existing)
    history = record.get("history")
    history = list(history) if isinstance(history, list) else []
    at = now_iso()
    key_points = stage_key_points(run_dir, stage)
    record.update(
        {
            "status": "confirmed",
            "source_sha256": digest,
            "source_files": hashes,
            "confirmation_scope": CONFIRMATION_SCOPE,
            "confirmed_key_points": "all",
            "key_points": key_points,
            "confirmed_at": at,
            "confirmed_by": "user",
            "confirmation_method": args.method,
            "evidence": args.evidence.strip(),
            "rejected_at": None,
            "rejection_note": None,
            "generated_at": at,
        }
    )
    history.append(
        {
            "at": at,
            "action": "confirmed",
            "stage": stage,
            "method": args.method,
            "by": "user",
            "evidence": args.evidence.strip(),
            "scope": CONFIRMATION_SCOPE,
            "confirmed_key_points": "all",
            "key_points": key_points,
            "source_sha256": digest,
        }
    )
    record["history"] = history
    write_stage_confirmation(run_dir, state, stage, record)
    print(f"已记录用户对 {stage} 阶段全部关键点的确认：{stage_record_path(run_dir, stage)}")
    return 0


def cmd_stage_reject(args) -> int:
    runs_root = Path(args.runs_root) if args.runs_root else default_runs_root()
    run_dir, state = load_state_only(runs_root, args.slug)
    stage = args.stage
    existing = load_stage_record(run_dir, stage)
    if existing is None:
        raise RuntimeError(
            f"尚无 {stage} 阶段确认稿；请先运行 summary --stage {stage} 并向用户完整展示，再记录修改意见"
        )
    hashes, digest = stage_snapshot(run_dir, stage)
    if existing.get("source_sha256") != digest:
        raise RuntimeError(f"{stage} 阶段关键内容已变化，旧确认稿已过期；请重新运行 summary --stage {stage}")
    record = dict(existing)
    history = record.get("history")
    history = list(history) if isinstance(history, list) else []
    at = now_iso()
    record.update(
        {
            "status": "rejected",
            "source_sha256": digest,
            "source_files": hashes,
            "confirmation_scope": CONFIRMATION_SCOPE,
            "confirmed_key_points": None,
            "key_points": stage_key_points(run_dir, stage),
            "confirmed_at": None,
            "confirmed_by": None,
            "confirmation_method": None,
            "evidence": None,
            "rejected_at": at,
            "rejection_note": args.note.strip(),
            "generated_at": at,
        }
    )
    history.append(
        {
            "at": at,
            "action": "rejected",
            "stage": stage,
            "note": args.note.strip(),
            "source_sha256": digest,
        }
    )
    record["history"] = history
    write_stage_confirmation(run_dir, state, stage, record)
    print(f"已记录用户对 {stage} 阶段的修改意见：{stage_record_path(run_dir, stage)}")
    return 0


def cmd_stage_check(args) -> int:
    runs_root = Path(args.runs_root) if args.runs_root else default_runs_root()
    run_dir, _state = load_state_only(runs_root, args.slug)
    stage = args.stage
    previous_errors = previous_stage_errors(run_dir, stage)
    if previous_errors:
        print("阶段确认检查 FAIL：前置阶段尚未确认：" + "；".join(previous_errors))
        return 1
    errors = stage_record_errors(run_dir, stage)
    if errors:
        print("阶段确认检查 FAIL：" + "；".join(errors))
        return 1
    record = read_json(stage_record_path(run_dir, stage))
    print(
        f"阶段确认检查 PASS：{run_dir}（{stage} 已由用户确认全部关键点，"
        f"source_sha256={record.get('source_sha256')}）"
    )
    return 0


def add_run_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--slug", required=True, help="RW 运行 slug")
    parser.add_argument("--runs-root", help="运行根目录（默认 RW 的 output/）")
    parser.add_argument(
        "--stage",
        choices=STAGE_ORDER,
        help="只处理某个执行阶段的关键点（baseline/audit/closure）；省略表示最终交付确认",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Requirements Workshop 用户确认工具：按执行阶段确认全部关键点，并校验确认状态"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("summary", help="生成/刷新包含全部关键点的 CONFIRMATION.md 与 CONFIRMATION.json（待确认）")
    add_run_args(p)
    p.set_defaults(func=cmd_summary)

    p = sub.add_parser("confirm", help="记录用户对全部关键点的明确确认（须先运行 summary 并完整展示确认稿）")
    add_run_args(p)
    p.add_argument("--method", required=True, choices=("conversation", "document"), help="用户确认方式")
    p.add_argument("--evidence", required=True, help="用户明确确认全部关键点的依据，例如用户回复原文或文档记录")
    p.add_argument(
        "--all-key-points",
        action="store_true",
        help="必须显式声明用户已确认确认稿中的全部关键点；不允许只确认简要内容",
    )
    p.set_defaults(func=cmd_confirm)

    p = sub.add_parser("reject", help="记录用户驳回/修改意见")
    add_run_args(p)
    p.add_argument("--note", required=True, help="用户要求修改的具体内容")
    p.set_defaults(func=cmd_reject)

    p = sub.add_parser("check", help="只读检查当前需求内容是否已获用户确认")
    add_run_args(p)
    p.set_defaults(func=cmd_check)
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (RuntimeError, OSError, ValueError) as exc:
        print(f"RW 确认错误：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
