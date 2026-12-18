#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Programmatic runtime controller for a Prompt Foundry run.

Usage:
    python checks/foundry_run.py init --slug <slug> --route BUILD|FOUNDRY|META --goal "<goal>" [--execution-mode SOLO|ORCH|MESH] [--execution-reason "..."]
    python checks/foundry_run.py mode --slug <slug> --execution-mode SOLO|ORCH|MESH [--reason "..."]
    python checks/foundry_run.py candidate --slug <slug> --text "<candidate>"
    python checks/foundry_run.py gate --slug <slug> [--json] [--expect-route ROUTE --expect-mode MODE]
    python checks/foundry_run.py verify --slug <slug> [--json] [--expect-route ROUTE --expect-mode MODE]
    python checks/foundry_run.py status --slug <slug> [--json]
    python checks/foundry_run.py stop --slug <slug> --reason "<reason>"
    python checks/foundry_run.py selftest

The controller keeps machine state in foundry-run/<slug>/STATE.json and a
human-readable STATE.md, logs events to runtime.log.jsonl, and advances a
strict stage machine:

    intent (done by init) -> contract -> plan -> produce -> verify -> package -> done

Only `gate` advances a stage. At verify/package, gate actually runs
checks/run_checks.py with --run-task-checks, so declared task checks are
executed rather than merely described. `verify` is the non-mutating interface
for an external orchestrator or CI (it does not write STATE, but it does
execute the declared task checks, so use it on trusted packages): it requires
a completed run and re-runs the
structural/runtime checks without trusting earlier self-reports.

STATE.json route/execution_mode are cross-checked against the append-only
init/mode records in runtime.log.jsonl. An external runner that needs an
adversarial trust anchor should pass the route and mode it chose itself via
--expect-route/--expect-mode instead of deriving them from the workspace.

Execution mode SOLO (default) runs in the current session. ORCH selects
external multi-session task orchestration: the plan stage must write
orchestration/plan.json and session briefs and run checks/orchestrate.py init;
plan gate validates the orchestration plan, and verify/package gates validate
all sessions via run_checks.py. ORCH sessions are launched as new top-level
sessions (serial/parallel/hybrid), not in-session subagents. MESH selects the
session mesh for systems with subsystems: the main system and every
subsystem/module/content session run in separate top-level sessions, declared
in system/registry.json, with file handoff, registered skills for fixed
procedures, dynamically addable sessions (sync) and the same orchestrate.py
completion checks.

All commands except `selftest` accept --root <workspace> (default: the
directory containing this checks/ folder) and --json for machine-readable
output. LITE is a direct-answer route and does not use this controller.
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
ROUTES = ("BUILD", "FOUNDRY", "META")
EXECUTION_MODES = ("SOLO", "ORCH", "MESH")
STAGES = ("contract", "plan", "produce", "verify", "package", "done")
NEXT_STAGE = {
    "contract": "plan",
    "plan": "produce",
    "produce": "verify",
    "verify": "package",
    "package": "done",
}
META_FILES = {
    "BRIEF.md",
    "EVAL.md",
    "manifest.json",
    "STATE.md",
    "STATE.json",
    "runtime.log.jsonl",
}
SKIP_DIRS = {".git", "__pycache__", ".venv", "node_modules"}
TID_RE = re.compile(r"(?<![A-Za-z0-9_])T\d+(?![A-Za-z0-9_])")
SLUG_RE = re.compile(r"^[A-Za-z0-9\u4e00-\u9fff][A-Za-z0-9\u4e00-\u9fff._-]{0,63}$")
NEAR_DUPLICATE_THRESHOLD = 0.85
MIN_NEAR_DUPLICATE_LENGTH = 30


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def write_text_atomic(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def normalize_candidate(text: str) -> str:
    """Normalize a candidate for exact/near-duplicate comparison."""
    return "".join(unicodedata.normalize("NFKC", str(text)).casefold().split())


def candidates_are_near_duplicates(a: str, b: str) -> bool:
    """Deterministic near-duplicate test (exact match or long-text similarity)."""
    if a == b:
        return True
    if min(len(a), len(b)) < MIN_NEAR_DUPLICATE_LENGTH:
        return False
    return difflib.SequenceMatcher(None, a, b).ratio() >= NEAR_DUPLICATE_THRESHOLD


def distinct_candidate_clusters(texts: list[str]) -> list[list[str]]:
    """Greedy clustering of normalized candidates by near-duplicate similarity."""
    clusters: list[list[str]] = []
    for text in texts:
        for cluster in clusters:
            if any(candidates_are_near_duplicates(text, member) for member in cluster):
                cluster.append(text)
                break
        else:
            clusters.append([text])
    return clusters


def run_dir(root: Path, slug: str) -> Path:
    if not isinstance(slug, str) or not SLUG_RE.fullmatch(slug.strip()) or slug.strip() in {".", ".."}:
        raise RuntimeError(
            "slug must be 1-64 letters, digits, CJK characters, '.', '_' or '-' (no path separators)"
        )
    return root / "foundry-run" / slug.strip()


def next_action(state: dict) -> str:
    if state.get("status") == "stopped":
        return "运行已停止；记录停机原因并交付最强部分与缺口。"
    stage = state.get("stage")
    slug = state.get("slug", "<slug>")
    mode = str(state.get("execution_mode") or "SOLO").upper()
    if stage == "contract":
        text = f"写 BRIEF.md（至少 T1），然后运行 `python checks/foundry_run.py gate --slug {slug}`。"
        if mode == "ORCH":
            text += " ORCH：BRIEF 中写明执行模式、触发理由与会话预算。"
        if mode == "MESH":
            text += " MESH：BRIEF 写明主系统与子系统（如 RW）各自在独立顶层会话执行，并记录 registry 与技能。"
        return text
    if stage == "plan":
        text = (
            f"用 `python checks/foundry_run.py candidate --slug {slug} --text \"...\"` 记录至少 2 条"
            "真正不同的候选，然后运行 gate。"
        )
        if mode == "ORCH":
            text += (
                " ORCH：写 orchestration/plan.json 与会话任务书（sessions/*.md），运行"
                " `python checks/orchestrate.py init foundry-run/<slug>` 后再 gate；gate 会校验编排计划。"
            )
        if mode == "MESH":
            text += (
                " MESH：确认 system/registry.json，写 orchestration/plan.json（mode=MESH）与会话任务书"
                "（子系统/模块/内容会话各用新的顶层会话，固定流程引用 skills/），运行"
                " `python checks/orchestrate.py init foundry-run/<slug>` 后再 gate。"
            )
        return text
    if stage == "produce":
        if mode in {"ORCH", "MESH"}:
            return (
                "按 orchestration/plan.json 用 `python checks/orchestrate.py run foundry-run/<slug>`（auto）"
                "通过 DSH 新建顶层会话并记录证据；没有 DSH 能力时才把 launch 设 manual 并用 `next`/`record`；"
                "MESH 下子系统与主系统分开，需要新会话时追加计划并 `sync`；全部 done 并验证启动证据后集成并运行 gate。"
                "gate 会校验编排计划，verify/package 会运行 run_checks。"
            )
        return "按 BRIEF 与所选 playbook 产出真实成品，然后运行 gate。"
    if stage == "verify":
        if mode in {"ORCH", "MESH"}:
            return (
                "完成 verify 会话与集成，确认 `python checks/orchestrate.py check foundry-run/<slug> --complete` 通过；"
                f"manifest.json 写 execution_mode={mode} 与 orchestration 路径；写 EVAL 后运行 gate。"
            )
        return (
            "写 manifest.json 与 EVAL.md、登记 task_checks；运行 gate。"
            "gate 会实际执行 run_checks.py --run-task-checks 与声明的任务检查。"
        )
    if stage == "package":
        text = "完成最终文件与 manifest/EVAL；运行 gate 复检并进入 done。"
        if mode in {"ORCH", "MESH"}:
            text += " 保留 orchestration/ 的计划、任务书、结果与 launch 证据。"
        return text
    if stage == "done":
        return f"交付；外部可运行 `python checks/foundry_run.py verify --slug {slug}` 复核。"
    return "更新状态并运行 gate。"


def render_state_md(state: dict) -> str:
    lines = [
        f"# STATE · {state.get('slug', '')}",
        "",
        "## 目标",
        str(state.get("goal", "")).strip() or "（未记录）",
        "",
        "## 当前阶段",
        f"{state.get('stage', '')}（路由：{state.get('route', '')}；状态：{state.get('status', '')}）",
        f"执行模式：{str(state.get('execution_mode') or 'SOLO').upper()}"
        + (f"（{state.get('execution_reason')}）" if state.get("execution_reason") else ""),
        "",
        "## 下一步",
        next_action(state),
        "",
        "## 已完成阶段",
    ]
    completed = state.get("completed_stages") or []
    if completed:
        lines.extend(f"- {item}" for item in completed)
    else:
        lines.append("- 无")
    if state.get("stop_reason"):
        lines.extend(["", "## 停机原因", str(state["stop_reason"])])
    lines.extend(["", "## 候选"])
    candidates = state.get("candidates") or []
    if candidates:
        for index, candidate in enumerate(candidates, start=1):
            text = candidate.get("text") if isinstance(candidate, dict) else candidate
            lines.append(f"- C{index}: {text}")
    else:
        lines.append("- 尚未记录")
    last = state.get("last_gate")
    if isinstance(last, dict):
        lines.extend(
            [
                "",
                "## 最近一次 gate",
                f"- 阶段：{last.get('stage', '')}",
                f"- 结果：{'通过' if last.get('ok') else '失败'}",
                f"- 时间：{last.get('at', '')}",
            ]
        )
        for error in (last.get("errors") or [])[:5]:
            lines.append(f"- 失败项：{error}")
    return "\n".join(lines) + "\n"


def save_state(rd: Path, state: dict) -> None:
    state["updated_at"] = now()
    write_text_atomic(rd / "STATE.json", json.dumps(state, ensure_ascii=False, indent=2) + "\n")
    write_text_atomic(rd / "STATE.md", render_state_md(state))


def load_state(root: Path, slug: str) -> tuple[Path, dict]:
    rd = run_dir(root, slug)
    state_file = rd / "STATE.json"
    if not state_file.is_file():
        raise RuntimeError(f"no runtime state found at {state_file}; run `init --slug {slug} --route ... --goal ...` first")
    try:
        state = json.loads(read_text(state_file))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"STATE.json is not valid JSON: {exc}") from exc
    if not isinstance(state, dict):
        raise RuntimeError("STATE.json must contain a JSON object")
    return rd, state


def log_event(rd: Path, event: str, **fields) -> None:
    record = {"at": now(), "event": event}
    record.update(fields)
    log_path = rd / "runtime.log.jsonl"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def validate_contract(rd: Path) -> list[str]:
    brief = rd / "BRIEF.md"
    if not brief.is_file():
        return ["contract stage requires BRIEF.md"]
    if not TID_RE.search(read_text(brief)):
        return ["BRIEF.md must contain at least one acceptance id such as T1"]
    return []


def validate_plan(rd: Path, root: Path, state: dict, complete: bool = False) -> list[str]:
    errors: list[str] = []
    candidates = state.get("candidates") or []
    normalized_candidates: list[str] = []
    for candidate in candidates:
        if isinstance(candidate, dict):
            text = candidate.get("text")
        else:
            text = candidate
        if isinstance(text, str) and text.strip():
            normalized_candidates.append(normalize_candidate(text))
    clusters = distinct_candidate_clusters(normalized_candidates)
    if len(clusters) < 2:
        errors.append(
            f"plan stage requires at least 2 genuinely different candidates "
            f"(currently {len(clusters)} distinct group(s) after exact/near-duplicate detection, "
            f"threshold={NEAR_DUPLICATE_THRESHOLD}, min_length={MIN_NEAR_DUPLICATE_LENGTH}); "
            "near-duplicate rewrites do not count; "
            "record genuinely different candidates with `candidate --slug <slug> --text ...`"
        )
    if str(state.get("execution_mode") or "SOLO").upper() in {"ORCH", "MESH"}:
        controller = root / "checks" / "orchestrate.py"
        if not controller.is_file():
            errors.append(f"ORCH/MESH plan check requires checks/orchestrate.py at {controller}")
        else:
            try:
                command = [sys.executable, str(controller), "check", str(rd), "--json"]
                if complete:
                    command.append("--complete")
                proc = subprocess.run(
                    command,
                    cwd=str(root),
                    capture_output=True,
                    text=True,
                    timeout=120,
                )
            except (OSError, subprocess.TimeoutExpired) as exc:
                errors.append(f"could not run orchestration plan check: {exc}")
            else:
                payload = None
                try:
                    payload = json.loads(proc.stdout)
                except (json.JSONDecodeError, TypeError):
                    payload = None
                if isinstance(payload, dict):
                    for item in payload.get("errors") or []:
                        errors.append(f"orchestration: {item}")
                else:
                    tail = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()[-500:]
                    errors.append("orchestration plan check did not return valid JSON" + (f": {tail}" if tail else ""))
                if proc.returncode != 0 and not any("orchestration" in item for item in errors):
                    errors.append(f"orchestration plan check exited {proc.returncode}")
                if proc.returncode == 0 and isinstance(payload, dict) and payload.get("ok") is False:
                    errors.append("orchestration plan check reported ok=false")
    return errors


def validate_manifest_consistency(rd: Path, state: dict) -> list[str]:
    """Reject a manifest that silently downgrades route or execution mode."""
    manifest_path = rd / "manifest.json"
    if not manifest_path.is_file():
        return []
    try:
        manifest = json.loads(read_text(manifest_path))
    except json.JSONDecodeError:
        return []
    if not isinstance(manifest, dict):
        return []
    errors: list[str] = []
    state_route = str(state.get("route") or "").strip().upper()
    manifest_route = manifest.get("route")
    if isinstance(manifest_route, str) and manifest_route.strip() and state_route:
        if manifest_route.strip().upper() != state_route:
            errors.append(
                f"manifest.route {manifest_route!r} does not match run route {state_route!r}"
            )
    state_mode = str(state.get("execution_mode") or "SOLO").strip().upper()
    raw_mode = manifest.get("execution_mode", "SOLO")
    manifest_mode = raw_mode.strip().upper() if isinstance(raw_mode, str) and raw_mode.strip() else "SOLO"
    if manifest_mode != state_mode:
        errors.append(
            f"manifest.execution_mode {manifest_mode!r} does not match run execution_mode {state_mode!r}"
        )
    return errors


def runtime_log_expectations(rd: Path) -> tuple[dict | None, list[str]]:
    """Derive route and execution mode from the controller's append-only log."""
    log_path = rd / "runtime.log.jsonl"
    if not log_path.is_file():
        return None, ["runtime.log.jsonl is missing; cannot verify route/execution_mode provenance"]
    init_route = None
    init_mode = None
    found_init = False
    for line_number, line in enumerate(read_text(log_path).splitlines(), start=1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            return None, [f"runtime.log.jsonl line {line_number} is not valid JSON"]
        if not isinstance(record, dict):
            continue
        event = record.get("event")
        if event == "init":
            found_init = True
            route = record.get("route")
            mode = record.get("execution_mode", "SOLO")
            init_route = route.strip().upper() if isinstance(route, str) else None
            init_mode = mode.strip().upper() if isinstance(mode, str) else "SOLO"
        elif event == "mode" and isinstance(record.get("execution_mode"), str):
            init_mode = record["execution_mode"].strip().upper()
    if not found_init or init_route is None or init_mode is None:
        return None, ["runtime.log.jsonl has no valid init record"]
    return {"route": init_route, "execution_mode": init_mode}, []


def validate_state_provenance(rd: Path, state: dict) -> list[str]:
    """Reject direct STATE.json edits that contradict the controller log."""
    expected, errors = runtime_log_expectations(rd)
    if expected is None:
        return errors
    state_route = str(state.get("route") or "").strip().upper()
    state_mode = str(state.get("execution_mode") or "SOLO").strip().upper()
    if state_route != expected["route"]:
        errors.append(
            f"STATE.json route {state_route!r} does not match runtime log init route {expected['route']!r}"
        )
    if state_mode != expected["execution_mode"]:
        errors.append(
            f"STATE.json execution_mode {state_mode!r} does not match runtime log execution_mode {expected['execution_mode']!r}"
        )
    # Candidate edits must also be anchored in the append-only log.
    log_path = rd / "runtime.log.jsonl"
    logged: list[str] = []
    try:
        for line in read_text(log_path).splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            if isinstance(record, dict) and record.get("event") == "candidate" and isinstance(record.get("text"), str):
                logged.append(record["text"])
    except (OSError, json.JSONDecodeError):
        # runtime_log_expectations already reports unreadable logs.
        return errors
    current: list[str] = []
    for candidate in state.get("candidates") or []:
        text = candidate.get("text") if isinstance(candidate, dict) else candidate
        if isinstance(text, str):
            current.append(text)
    if current != logged:
        errors.append(
            "STATE.json candidates do not match runtime.log.jsonl candidate events "
            f"(state={len(current)} candidate(s), log={len(logged)}); record candidates with the candidate command"
        )
    return errors


def check_expected(args: argparse.Namespace, state: dict) -> list[str]:
    """Compare state with route/mode supplied from outside the workspace."""
    errors: list[str] = []
    expected_route = getattr(args, "expect_route", None)
    if isinstance(expected_route, str) and expected_route.strip():
        if str(state.get("route") or "").strip().upper() != expected_route.strip().upper():
            errors.append(
                f"state route {state.get('route')!r} does not match externally expected route {expected_route!r}"
            )
    expected_mode = getattr(args, "expect_mode", None)
    if isinstance(expected_mode, str) and expected_mode.strip():
        state_mode = str(state.get("execution_mode") or "SOLO").strip().upper()
        if state_mode != expected_mode.strip().upper():
            errors.append(
                f"state execution_mode {state_mode!r} does not match externally expected mode {expected_mode!r}"
            )
    return errors


def deliverable_files(rd: Path) -> list[Path]:
    found: list[Path] = []
    for path in sorted(rd.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(rd)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        if len(rel.parts) == 1 and rel.name in META_FILES:
            continue
        try:
            if path.stat().st_size > 0:
                found.append(rel)
        except OSError:
            continue
    return found


def validate_produce(rd: Path) -> list[str]:
    if not deliverable_files(rd):
        return ["produce stage requires at least one non-empty deliverable file (not BRIEF/EVAL/manifest/STATE)"]
    return []


def run_run_checks(root: Path, rd: Path, timeout: int) -> dict:
    script = root / "checks" / "run_checks.py"
    if not script.is_file():
        return {
            "ok": False,
            "exit_code": None,
            "errors": [f"run_checks.py not found at {script}"],
            "task_checks": [],
        }
    command = [
        sys.executable,
        str(script),
        str(rd),
        "--run-task-checks",
        "--task-timeout",
        str(timeout),
    ]
    try:
        proc = subprocess.run(
            command,
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=3600,
        )
    except Exception as exc:  # noqa: BLE001
        return {
            "ok": False,
            "exit_code": None,
            "errors": [f"could not run run_checks.py: {exc}"],
            "task_checks": [],
        }
    payload = None
    try:
        payload = json.loads(proc.stdout)
    except (json.JSONDecodeError, TypeError):
        payload = None
    errors: list[str] = []
    task_checks: list[dict] = []
    if isinstance(payload, dict):
        raw_errors = payload.get("errors")
        if isinstance(raw_errors, list):
            errors.extend(str(item) for item in raw_errors)
        for item in payload.get("task_check_results") or []:
            if isinstance(item, dict):
                task_checks.append(
                    {
                        "name": item.get("name"),
                        "command": item.get("command"),
                        "exit_code": item.get("exit_code"),
                    }
                )
    else:
        tail = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()[-1000:]
        errors.append("run_checks.py did not return valid JSON" + (f": {tail}" if tail else ""))
    if proc.returncode != 0 and not errors:
        errors.append(f"run_checks.py exited {proc.returncode}")
    if proc.returncode == 0 and isinstance(payload, dict) and payload.get("ok") is False and not errors:
        errors.append("run_checks.py reported ok=false")
    return {
        "ok": proc.returncode == 0 and isinstance(payload, dict) and bool(payload.get("ok")),
        "exit_code": proc.returncode,
        "errors": errors,
        "task_checks": task_checks,
    }


def validate_stage(rd: Path, root: Path, state: dict, stage: str, timeout: int) -> dict:
    errors: list[str] = validate_state_provenance(rd, state)
    checks: dict | None = None
    if stage in STAGES:
        errors.extend(validate_contract(rd))
    if stage in {"plan", "produce", "verify", "package", "done"}:
        errors.extend(validate_plan(rd, root, state, complete=stage in {"produce", "verify", "package", "done"}))
    if stage in {"produce", "verify", "package", "done"}:
        errors.extend(validate_produce(rd))
    if stage in {"verify", "package", "done"}:
        errors.extend(validate_manifest_consistency(rd, state))
        checks = run_run_checks(root, rd, timeout)
        errors.extend(checks["errors"])
    return {"ok": not errors, "errors": errors, "run_checks": checks}


def gate_record(stage: str, result: dict) -> dict:
    checks = result.get("run_checks")
    return {
        "at": now(),
        "stage": stage,
        "ok": bool(result["ok"]),
        "errors": result["errors"][:30],
        "run_checks_exit": checks.get("exit_code") if isinstance(checks, dict) else None,
        "task_checks": checks.get("task_checks") if isinstance(checks, dict) else [],
    }


def emit(args: argparse.Namespace, payload: dict, human: str) -> int:
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(human)
    return 0 if payload.get("ok") else 1


def fail(args: argparse.Namespace, message: str, **extra) -> int:
    payload = {"ok": False, "error": message}
    payload.update(extra)
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"FAIL: {message}", file=sys.stderr)
    return 1


def cmd_init(args: argparse.Namespace) -> int:
    root = Path(args.root).expanduser().resolve()
    slug = args.slug.strip()
    route = args.route.strip().upper()
    execution_mode = str(getattr(args, "execution_mode", "SOLO") or "SOLO").strip().upper()
    if execution_mode not in EXECUTION_MODES:
        return fail(args, "execution-mode must be SOLO, ORCH or MESH")
    if route not in ROUTES:
        return fail(
            args,
            "route must be BUILD, FOUNDRY or META (LITE does not use the runtime controller)",
        )
    if not SLUG_RE.fullmatch(slug) or slug in {".", ".."}:
        return fail(args, "slug must be 1-64 letters, digits, CJK characters, '.', '_' or '-' (no path separators)")
    rd = run_dir(root, slug)
    if rd.exists() and any(rd.iterdir()):
        return fail(args, f"run directory already exists and is not empty: {rd}")
    rd.mkdir(parents=True, exist_ok=True)
    state = {
        "schema": 1,
        "slug": slug,
        "route": route,
        "goal": args.goal.strip(),
        "execution_mode": execution_mode,
        "execution_reason": str(getattr(args, "execution_reason", "") or "").strip(),
        "status": "active",
        "stage": "contract",
        "completed_stages": ["intent"],
        "created_at": now(),
        "updated_at": now(),
        "candidates": [],
        "gate_history": [],
        "last_gate": None,
    }
    save_state(rd, state)
    log_event(rd, "init", route=route, goal=state["goal"], execution_mode=execution_mode)
    payload = {
        "ok": True,
        "run_dir": str(rd),
        "stage": state["stage"],
        "status": state["status"],
        "next_action": next_action(state),
    }
    return emit(
        args,
        payload,
        f"init ok: {rd}\nstage: {state['stage']}\nnext: {next_action(state)}",
    )


def cmd_mode(args: argparse.Namespace) -> int:
    root = Path(args.root).expanduser().resolve()
    try:
        rd, state = load_state(root, args.slug)
    except RuntimeError as exc:
        return fail(args, str(exc))
    if state.get("status") in {"done", "stopped"}:
        return fail(args, f"cannot change execution mode for a {state.get('status')} run")
    provenance = validate_state_provenance(rd, state)
    if provenance:
        return fail(args, "; ".join(provenance))
    mode = args.execution_mode.strip().upper()
    if mode not in EXECUTION_MODES:
        return fail(args, "execution-mode must be SOLO, ORCH or MESH")
    current_mode = str(state.get("execution_mode") or "SOLO").strip().upper()
    if mode != current_mode:
        if not isinstance(args.reason, str) or not args.reason.strip():
            return fail(args, "changing execution mode requires --reason")
        if state.get("stage") not in {"contract", "plan"}:
            return fail(
                args,
                "execution mode can only be changed during the contract or plan stage",
            )
        if current_mode in {"ORCH", "MESH"} and mode != current_mode:
            orchestration_dir = rd / "orchestration"
            if orchestration_dir.is_dir() and any(p.is_file() for p in orchestration_dir.rglob("*")):
                return fail(
                    args,
                    f"cannot change {current_mode} to {mode} after orchestration artifacts exist; "
                    "keep the mode or remove orchestration/ deliberately",
                )
    state["execution_mode"] = mode
    if args.reason is not None:
        state["execution_reason"] = args.reason.strip()
    save_state(rd, state)
    log_event(rd, "mode", execution_mode=mode, reason=state.get("execution_reason", ""))
    payload = {
        "ok": True,
        "slug": state.get("slug"),
        "execution_mode": mode,
        "execution_reason": state.get("execution_reason", ""),
        "next_action": next_action(state),
    }
    return emit(
        args,
        payload,
        f"execution mode set to {mode}: {rd}\nnext: {next_action(state)}",
    )


def cmd_candidate(args: argparse.Namespace) -> int:
    root = Path(args.root).expanduser().resolve()
    try:
        rd, state = load_state(root, args.slug)
    except RuntimeError as exc:
        return fail(args, str(exc))
    if state.get("status") != "active":
        return fail(args, f"run is not active (status={state.get('status')})")
    if state.get("stage") != "plan":
        return fail(args, f"candidates can only be recorded during the plan stage (current: {state.get('stage')})")
    text = args.text.strip()
    if not text:
        return fail(args, "candidate text must not be empty")
    state.setdefault("candidates", []).append({"text": text, "at": now()})
    save_state(rd, state)
    log_event(rd, "candidate", text=text, count=len(state["candidates"]))
    payload = {
        "ok": True,
        "slug": state["slug"],
        "candidates": len(state["candidates"]),
        "stage": state["stage"],
    }
    return emit(args, payload, f"candidate recorded; total candidates: {len(state['candidates'])}")


def cmd_status(args: argparse.Namespace) -> int:
    root = Path(args.root).expanduser().resolve()
    try:
        rd, state = load_state(root, args.slug)
    except RuntimeError as exc:
        if getattr(args, "json", False):
            print(json.dumps({"ok": False, "exists": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        else:
            print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    payload = {
        "ok": True,
        "exists": True,
        "run_dir": str(rd),
        "stage": state.get("stage"),
        "status": state.get("status"),
        "route": state.get("route"),
        "execution_mode": state.get("execution_mode", "SOLO"),
        "candidates": len(state.get("candidates") or []),
        "next_action": next_action(state),
        "state": state,
    }
    human = (
        f"{state.get('slug')}: stage={state.get('stage')} status={state.get('status')} "
        f"route={state.get('route')} mode={state.get('execution_mode', 'SOLO')} "
        f"candidates={len(state.get('candidates') or [])}\n"
        f"next: {next_action(state)}"
    )
    return emit(args, payload, human)


def cmd_gate(args: argparse.Namespace) -> int:
    root = Path(args.root).expanduser().resolve()
    try:
        rd, state = load_state(root, args.slug)
    except RuntimeError as exc:
        return fail(args, str(exc))
    expected_errors = check_expected(args, state)
    if expected_errors:
        return fail(args, "; ".join(expected_errors), errors=expected_errors)
    if state.get("status") == "stopped":
        return fail(args, "run is stopped; gate will not advance it")
    stage = state.get("stage")
    if stage not in STAGES:
        return fail(args, f"unknown runtime stage: {stage!r}")
    stage_before = stage
    result = validate_stage(rd, root, state, stage, args.task_timeout)
    record = gate_record(stage, result)
    state.setdefault("gate_history", []).append(record)
    state["last_gate"] = record
    if result["ok"]:
        completed = state.setdefault("completed_stages", [])
        if stage != "done":
            if stage not in completed:
                completed.append(stage)
            if stage == "package":
                state["stage"] = "done"
                state["status"] = "done"
            else:
                state["stage"] = NEXT_STAGE[stage]
        else:
            state["stage"] = "done"
            state["status"] = "done"
        exit_code = 0
    else:
        if stage == "done":
            state["stage"] = "package"
            state["status"] = "active"
            state["completed_stages"] = [
                item for item in state.get("completed_stages", []) if item != "package"
            ]
        exit_code = 1
    save_state(rd, state)
    log_event(
        rd,
        "gate",
        stage=stage_before,
        ok=result["ok"],
        errors=result["errors"],
        run_checks=result.get("run_checks"),
    )
    payload = {
        "ok": result["ok"],
        "slug": state.get("slug"),
        "stage_before": stage_before,
        "stage_after": state.get("stage"),
        "status": state.get("status"),
        "errors": result["errors"],
        "run_checks_exit": record.get("run_checks_exit"),
        "task_checks": record.get("task_checks"),
        "next_action": next_action(state),
    }
    if result["ok"]:
        human = (
            f"gate {stage_before} PASS -> {state.get('stage')}"
            + (f"\nnext: {next_action(state)}")
        )
    else:
        human = f"gate {stage_before} FAIL (stage stays {state.get('stage')}):\n" + "\n".join(
            f"  - {item}" for item in result["errors"][:10]
        )
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(human)
    return exit_code


def cmd_verify(args: argparse.Namespace) -> int:
    root = Path(args.root).expanduser().resolve()
    try:
        rd, state = load_state(root, args.slug)
    except RuntimeError as exc:
        return fail(args, str(exc))
    expected_errors = check_expected(args, state)
    if expected_errors:
        return fail(args, "; ".join(expected_errors), errors=expected_errors)
    if state.get("status") != "done" or state.get("stage") != "done":
        return fail(
            args,
            f"run is not complete (stage={state.get('stage')}, status={state.get('status')}); "
            "external verification requires a done run",
            stage=state.get("stage"),
            status=state.get("status"),
        )
    result = validate_stage(rd, root, state, "done", args.task_timeout)
    payload = {
        "ok": result["ok"],
        "slug": state.get("slug"),
        "route": state.get("route"),
        "stage": state.get("stage"),
        "status": state.get("status"),
        "errors": result["errors"],
        "run_checks_exit": (result.get("run_checks") or {}).get("exit_code"),
        "task_checks": (result.get("run_checks") or {}).get("task_checks"),
    }
    human = (
        f"external verify {'PASS' if result['ok'] else 'FAIL'}: {state.get('slug')}"
        + ("" if result["ok"] else "\n" + "\n".join(f"  - {item}" for item in result["errors"][:10]))
    )
    return emit(args, payload, human)


def cmd_stop(args: argparse.Namespace) -> int:
    root = Path(args.root).expanduser().resolve()
    try:
        rd, state = load_state(root, args.slug)
    except RuntimeError as exc:
        return fail(args, str(exc))
    if state.get("status") == "done":
        return fail(args, "run is already complete; use verify/gate instead of stop")
    reason = args.reason.strip()
    if not reason:
        return fail(args, "stop reason must not be empty")
    state["status"] = "stopped"
    state["stop_reason"] = reason
    save_state(rd, state)
    log_event(rd, "stop", reason=reason, stage=state.get("stage"))
    payload = {"ok": True, "slug": state.get("slug"), "status": "stopped", "reason": reason}
    return emit(args, payload, f"stopped {state.get('slug')}: {reason}")


def _find_run_checks(here: Path) -> Path | None:
    for name in ("run_checks.py", "B_RUN_CHECKS.py"):
        candidate = here / name
        if candidate.is_file():
            return candidate
    return None


def _find_orchestrator(here: Path) -> Path | None:
    for name in ("orchestrate.py", "B_ORCHESTRATE.py"):
        candidate = here / name
        if candidate.is_file():
            return candidate
    return None


def cmd_selftest(args: argparse.Namespace) -> int:
    """Negative and mutation tests for the controller and its integration with run_checks."""
    cases: list[str] = []
    with tempfile.TemporaryDirectory(prefix="pf_runtime_selftest_") as tmp:
        base = Path(tmp)
        workspace = base / "b"
        checks = workspace / "checks"
        checks.mkdir(parents=True)
        source_checks = _find_run_checks(Path(__file__).resolve().parent)
        if source_checks is None:
            print("FAIL: cannot find run_checks.py or B_RUN_CHECKS.py next to the controller", file=sys.stderr)
            return 1
        shutil.copy2(source_checks, checks / "run_checks.py")
        source_orchestrator = _find_orchestrator(Path(__file__).resolve().parent)
        if source_orchestrator is None:
            print("FAIL: cannot find orchestrate.py or B_ORCHESTRATE.py next to the controller", file=sys.stderr)
            return 1
        shutil.copy2(source_orchestrator, checks / "orchestrate.py")
        shutil.copy2(Path(__file__).resolve(), checks / "foundry_run.py")
        script = checks / "foundry_run.py"

        def run(args: list[str], expect: int = 0) -> subprocess.CompletedProcess:
            proc = subprocess.run(
                [sys.executable, str(script)] + args + ["--root", str(workspace)],
                cwd=str(workspace),
                capture_output=True,
                text=True,
                timeout=120,
            )
            if proc.returncode != expect:
                raise AssertionError(
                    f"{args}: expected exit {expect}, got {proc.returncode}\n"
                    f"stdout: {proc.stdout[:2000]}\nstderr: {proc.stderr[:1000]}"
                )
            return proc

        def run_orchestrator(args: list[str], expect: int = 0) -> subprocess.CompletedProcess:
            proc = subprocess.run(
                [sys.executable, str(checks / "orchestrate.py")] + args,
                cwd=str(workspace),
                capture_output=True,
                text=True,
                timeout=120,
            )
            if proc.returncode != expect:
                raise AssertionError(
                    f"orchestrate {args}: expected exit {expect}, got {proc.returncode}\n"
                    f"stdout: {proc.stdout[:2000]}\nstderr: {proc.stderr[:1000]}"
                )
            return proc

        rd = workspace / "foundry-run" / "alpha"
        run(["init", "--slug", "alpha", "--route", "BUILD", "--goal", "selftest goal"])
        assert (rd / "STATE.json").is_file() and (rd / "STATE.md").is_file()
        cases.append("init creates STATE.json/STATE.md")

        run(["gate", "--slug", "alpha"], expect=1)
        cases.append("contract gate rejects missing BRIEF.md")
        (rd / "BRIEF.md").write_text(
            "# BRIEF\n\n## 验收测试\n- T1: report exists and a task check runs\n",
            encoding="utf-8",
        )
        run(["gate", "--slug", "alpha"])
        cases.append("contract gate advances after BRIEF T1")

        run(["gate", "--slug", "alpha"], expect=1)
        cases.append("plan gate rejects fewer than 2 candidates")
        run(["candidate", "--slug", "alpha", "--text", "candidate one"])
        run(["candidate", "--slug", "alpha", "--text", "candidate two"])
        run(["gate", "--slug", "alpha"])
        cases.append("plan gate advances after 2 candidates")

        run(["gate", "--slug", "alpha"], expect=1)
        cases.append("produce gate rejects missing deliverable")
        (rd / "report.md").write_text("# Report\n\nA concrete and non-empty report.\n", encoding="utf-8")
        run(["gate", "--slug", "alpha"])
        cases.append("produce gate advances after deliverable")

        (rd / "EVAL.md").write_text(
            "# EVAL\n\n## 验收结果\n- T1: 通过；python task_check.py 退出码 0\n",
            encoding="utf-8",
        )
        task_script = rd / "task_check.py"
        task_script.write_text(
            "#!/usr/bin/env python3\nfrom pathlib import Path\nPath('task_ran.flag').write_text('ran', encoding='utf-8')\nraise SystemExit(1)\n",
            encoding="utf-8",
        )
        manifest = {
            "route": "BUILD",
            "files": ["BRIEF.md", "EVAL.md", "STATE.md", "report.md", "task_check.py"],
            "task_checks": [
                {
                    "name": "selftest task check",
                    "command": "python task_check.py",
                    "script": "task_check.py",
                    "evidence": "python task_check.py",
                }
            ],
        }
        (rd / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        failed = run(["gate", "--slug", "alpha"], expect=1)
        assert (rd / "task_ran.flag").exists()
        state = json.loads((rd / "STATE.json").read_text(encoding="utf-8"))
        assert state["stage"] == "verify" and state["status"] == "active"
        cases.append("verify gate actually executes task check and fails on non-zero exit")

        task_script.write_text(
            "#!/usr/bin/env python3\nfrom pathlib import Path\nPath('task_ran.flag').write_text('ran', encoding='utf-8')\nraise SystemExit(0)\n",
            encoding="utf-8",
        )
        run(["gate", "--slug", "alpha"])
        assert (rd / "task_ran.flag").is_file()
        cases.append("verify gate executes passing task check and records side effect")

        run(["gate", "--slug", "alpha"])
        state = json.loads((rd / "STATE.json").read_text(encoding="utf-8"))
        assert state["status"] == "done" and state["stage"] == "done"
        cases.append("package gate reaches done")

        run(["verify", "--slug", "alpha"])
        cases.append("external verify passes a completed run")

        (rd / "report.md").write_text("# Report\n\nTODO\n", encoding="utf-8")
        run(["gate", "--slug", "alpha"], expect=1)
        state = json.loads((rd / "STATE.json").read_text(encoding="utf-8"))
        assert state["status"] == "active" and state["stage"] == "package"
        cases.append("mutation after done is detected; gate demotes run")
        (rd / "report.md").write_text("# Report\n\nA repaired concrete report.\n", encoding="utf-8")
        run(["gate", "--slug", "alpha"])
        run(["verify", "--slug", "alpha"])
        cases.append("repair restores done and passes external verify")

        manifest_path = rd / "manifest.json"
        original_manifest = manifest_path.read_text(encoding="utf-8")
        data = json.loads(original_manifest)
        data["route"] = "LITE"
        manifest_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        failed = run(["verify", "--slug", "alpha"], expect=1)
        assert "route" in (failed.stdout + failed.stderr)
        manifest_path.write_text(original_manifest, encoding="utf-8")
        cases.append("external verify rejects manifest.route downgrade")

        state_path = rd / "STATE.json"
        original_state = state_path.read_text(encoding="utf-8")
        data = json.loads(original_state)
        data["execution_mode"] = "ORCH"
        state_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        failed = run(["verify", "--slug", "alpha"], expect=1)
        assert "execution_mode" in (failed.stdout + failed.stderr)
        state_path.write_text(original_state, encoding="utf-8")
        run(["verify", "--slug", "alpha"])
        cases.append("external verify rejects missing/mismatched execution_mode")

        data = json.loads(original_state)
        data["route"] = "LITE"
        state_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        data = json.loads(original_manifest)
        data["route"] = "LITE"
        manifest_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        failed = run(["verify", "--slug", "alpha"], expect=1)
        assert "init route" in (failed.stdout + failed.stderr)
        state_path.write_text(original_state, encoding="utf-8")
        manifest_path.write_text(original_manifest, encoding="utf-8")
        cases.append("direct STATE.json route tampering is rejected against the runtime log")

        failed = run(["verify", "--slug", "alpha", "--expect-route", "FOUNDRY"], expect=1)
        assert "expected route" in (failed.stdout + failed.stderr)
        run(["verify", "--slug", "alpha", "--expect-route", "BUILD", "--expect-mode", "SOLO"])
        cases.append("external verify checks externally expected route and execution mode")

        gamma = workspace / "foundry-run" / "gamma"
        run(["init", "--slug", "gamma", "--route", "BUILD", "--goal", "duplicate candidate selftest"])
        (gamma / "BRIEF.md").write_text(
            "# BRIEF\n\n## 验收测试\n- T1: report exists\n", encoding="utf-8"
        )
        run(["gate", "--slug", "gamma"])
        run(["candidate", "--slug", "gamma", "--text", "same candidate"])
        run(["candidate", "--slug", "gamma", "--text", " same   candidate "])
        failed = run(["gate", "--slug", "gamma"], expect=1)
        assert "distinct" in (failed.stdout + failed.stderr)
        cases.append("plan gate rejects duplicate candidate text")
        state_path_gamma = gamma / "STATE.json"
        original_gamma_state = state_path_gamma.read_text(encoding="utf-8")
        data = json.loads(original_gamma_state)
        data["candidates"].append({"text": "injected without the candidate command", "at": "2026-01-01T00:00:00+00:00"})
        state_path_gamma.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        injected = run(["gate", "--slug", "gamma"], expect=1)
        assert "candidates do not match" in (injected.stdout + injected.stderr)
        state_path_gamma.write_text(original_gamma_state, encoding="utf-8")
        cases.append("plan gate rejects candidates not present in the runtime log")

        nd = workspace / "foundry-run" / "nd"
        run(["init", "--slug", "nd", "--route", "BUILD", "--goal", "near-duplicate candidate selftest"])
        (nd / "BRIEF.md").write_text(
            "# BRIEF\n\n## 验收测试\n- T1: report exists\n", encoding="utf-8"
        )
        run(["gate", "--slug", "nd"])
        run(["candidate", "--slug", "nd", "--text",
             "在 checks/foundry_run.py 的候选去重中加入确定性的近似重复检测：对空白归一化和 casefold 后的候选文本计算相似度，超过固定阈值判为近似重复。"])
        run(["candidate", "--slug", "nd", "--text",
             "在checks/foundry_run.py候选去重中加入确定性的近似重复检测，对空白归一化和casefold后的候选文本计算相似度，超过固定阈值判为近似重复。"])
        failed = run(["gate", "--slug", "nd"], expect=1)
        assert "near-duplicate" in (failed.stdout + failed.stderr)
        cases.append("plan gate rejects near-duplicate candidate rewrites")

        omega = workspace / "foundry-run" / "omega"
        run(
            [
                "init",
                "--slug",
                "omega",
                "--route",
                "BUILD",
                "--goal",
                "orch selftest",
                "--execution-mode",
                "ORCH",
            ]
        )
        (omega / "BRIEF.md").write_text(
            "# BRIEF\n\n## 验收测试\n- T1: outputs exist\n", encoding="utf-8"
        )
        run(["gate", "--slug", "omega"])
        run(["candidate", "--slug", "omega", "--text", "orch candidate A"])
        run(["candidate", "--slug", "omega", "--text", "orch candidate B"])
        orchestration_dir = omega / "orchestration"
        (orchestration_dir / "sessions").mkdir(parents=True, exist_ok=True)
        session_budget = {
            "max_attempts": 2,
            "max_tokens": 1000,
            "max_tool_calls": 5,
            "max_seconds": 60,
        }
        sessions = [
            {
                "id": "w1",
                "kind": "work",
                "title": "work 1",
                "depends_on": [],
                "brief": "orchestration/sessions/w1.md",
                "inputs": ["BRIEF.md"],
                "outputs": ["parts/w1/a.md"],
                "write_scope": ["parts/w1/"],
                "acceptance": ["T1"],
                "budget": dict(session_budget),
            },
            {
                "id": "w2",
                "kind": "work",
                "title": "work 2",
                "depends_on": [],
                "brief": "orchestration/sessions/w2.md",
                "inputs": ["BRIEF.md"],
                "outputs": ["parts/w2/b.md"],
                "write_scope": ["parts/w2/"],
                "acceptance": ["T1"],
                "budget": dict(session_budget),
            },
            {
                "id": "v1",
                "kind": "verify",
                "title": "independent verify",
                "depends_on": ["w1", "w2"],
                "brief": "orchestration/sessions/v1.md",
                "inputs": ["BRIEF.md"],
                "outputs": ["verification/v1/report.md"],
                "write_scope": ["verification/v1/"],
                "acceptance": ["T1"],
                "budget": dict(session_budget),
            },
        ]
        plan = {
            "schema": 1,
            "mode": "ORCH",
            "launch": "manual",
            "slug": "omega",
            "topology": "parallel",
            "reason": "runtime selftest",
            "budget": {"max_sessions": 8},
            "sessions": sessions,
        }
        (orchestration_dir / "plan.json").write_text(
            json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        brief_template = (
            "# 任务书 {sid}\n\n## 目标\n完成工作。\n\n## 输入\nBRIEF.md\n\n"
            "## 输出\n{out}\n\n## 写范围\n{scope}\n\n## 验收与证据\n运行检查并填结果。\n\n"
            "## 上下文与预算\n只读输入。\n\n## 停机\n预算用尽即停。\n"
        )
        for session in sessions:
            (omega / session["brief"]).write_text(
                brief_template.format(
                    sid=session["id"], out=session["outputs"][0], scope=session["write_scope"][0]
                ),
                encoding="utf-8",
            )
        run_orchestrator(["init", str(omega), "--json"])
        plan_path = omega / "orchestration" / "plan.json"
        original_plan_text = plan_path.read_text(encoding="utf-8")
        plan_data = json.loads(original_plan_text)
        plan_data["mode"] = "MESH"
        plan_path.write_text(json.dumps(plan_data, ensure_ascii=False, indent=2), encoding="utf-8")
        mode_mismatch = run(["gate", "--slug", "omega"], expect=1)
        assert "execution_mode" in (mode_mismatch.stdout + mode_mismatch.stderr)
        plan_path.write_text(original_plan_text, encoding="utf-8")
        cases.append("plan mode must match the run execution_mode")
        downgrade = run(
            ["mode", "--slug", "omega", "--execution-mode", "SOLO", "--reason", "try downgrade"],
            expect=1,
        )
        assert "orchestration" in (downgrade.stdout + downgrade.stderr)
        cases.append("ORCH cannot be silently downgraded after orchestration artifacts exist")
        run(["gate", "--slug", "omega"])
        (omega / "report.md").write_text(
            "# Report\n\nAn integrated deliverable from pending ORCH sessions.\n", encoding="utf-8"
        )
        omega_state_path = omega / "STATE.json"
        omega_original_state = omega_state_path.read_text(encoding="utf-8")
        data = json.loads(omega_original_state)
        data["execution_mode"] = "SOLO"
        omega_state_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        tampered = run(["gate", "--slug", "omega"], expect=1)
        assert "execution_mode" in (tampered.stdout + tampered.stderr)
        omega_state_path.write_text(omega_original_state, encoding="utf-8")
        cases.append("direct STATE.json execution_mode tampering is rejected for ORCH")
        failed = run(["gate", "--slug", "omega", "--json"], expect=1)
        payload = json.loads(failed.stdout)
        assert any(
            "orchestration" in str(item).lower()
            or "session" in str(item).lower()
            or "complete" in str(item).lower()
            for item in payload["errors"]
        ), payload["errors"]
        omega_state = json.loads((omega / "STATE.json").read_text(encoding="utf-8"))
        assert omega_state["stage"] == "produce" and omega_state["status"] == "active"
        cases.append("ORCH produce gate rejects incomplete external orchestration")

        # MESH: the main system and a subsystem run in separate sessions; the
        # plan gate validates the registry/skills and the produce gate requires
        # the subsystem session to be complete.
        (workspace / "AGENTS.md").write_text("# main fixture\n", encoding="utf-8")
        (workspace / "INDEX.md").write_text("# main index fixture\n", encoding="utf-8")
        subsystem_dir = workspace / "sub"
        (subsystem_dir / "output").mkdir(parents=True, exist_ok=True)
        (subsystem_dir / "AGENTS.md").write_text("# subsystem fixture\n", encoding="utf-8")
        (subsystem_dir / "INDEX.md").write_text("# subsystem index fixture\n", encoding="utf-8")
        (workspace / "skills" / "session-mesh").mkdir(parents=True, exist_ok=True)
        (workspace / "skills" / "session-mesh" / "SKILL.md").write_text(
            "---\nname: session-mesh\ndescription: fixture skill for MESH selftest\n---\n\n# skill\n",
            encoding="utf-8",
        )
        (workspace / "system").mkdir(exist_ok=True)
        (workspace / "system" / "registry.json").write_text(
            json.dumps(
                {
                    "schema": 1,
                    "name": "runtime-selftest",
                    "main": {"id": "main", "entry": "AGENTS.md", "index": "INDEX.md"},
                    "subsystems": [
                        {
                            "id": "sub",
                            "entry": "sub/AGENTS.md",
                            "index": "sub/INDEX.md",
                            "trigger": "fixture",
                        }
                    ],
                    "skills": [{"id": "session-mesh", "path": "skills/session-mesh/SKILL.md"}],
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        mesh = workspace / "foundry-run" / "mesh"
        run(
            [
                "init",
                "--slug",
                "mesh",
                "--route",
                "BUILD",
                "--goal",
                "mesh selftest",
                "--execution-mode",
                "MESH",
                "--execution-reason",
                "subsystem must run in its own session",
            ]
        )
        (mesh / "BRIEF.md").write_text(
            "# BRIEF\n\n## 验收测试\n- T1: subsystem output exists\n", encoding="utf-8"
        )
        run(["gate", "--slug", "mesh"])
        run(["candidate", "--slug", "mesh", "--text", "mesh candidate A"])
        run(["candidate", "--slug", "mesh", "--text", "mesh candidate B"])
        mesh_orchestration = mesh / "orchestration"
        (mesh_orchestration / "sessions").mkdir(parents=True, exist_ok=True)
        mesh_session = {
            "id": "sub1",
            "kind": "subsystem",
            "system": "sub",
            "entry": "sub/AGENTS.md",
            "title": "run the subsystem in its own top-level session",
            "depends_on": [],
            "brief": "orchestration/sessions/sub1.md",
            "path_base": "root",
            "inputs": ["foundry-run/mesh/BRIEF.md"],
            "outputs": ["sub/output/result.md"],
            "write_scope": ["sub/output/"],
            "skills": ["skills/session-mesh/SKILL.md"],
            "acceptance": ["T1"],
            "budget": session_budget,
        }
        mesh_plan = {
            "schema": 1,
            "mode": "MESH",
            "launch": "manual",
            "slug": "mesh",
            "main": {"id": "main", "entry": "AGENTS.md", "index": "INDEX.md"},
            "reason": "subsystem session separation",
            "budget": {"max_sessions": 4},
            "sessions": [mesh_session],
        }
        (mesh_orchestration / "plan.json").write_text(
            json.dumps(mesh_plan, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (mesh_orchestration / "sessions" / "sub1.md").write_text(
            "# 任务书 sub1\n\n## 目标\n完成子系统工作。\n\n## 入口与技能\n"
            "入口：sub/AGENTS.md\n技能：skills/session-mesh/SKILL.md\n\n"
            "## 输入\nfoundry-run/mesh/BRIEF.md\n\n## 输出\nsub/output/result.md\n\n"
            "## 写范围\nsub/output/\n\n## 验收与证据\n运行确定性检查并记录退出码。\n\n"
            "## 上下文与预算\n只读任务书列出的输入与技能。\n\n## 停机\n预算用尽即停。\n",
            encoding="utf-8",
        )
        run_orchestrator(["init", str(mesh), "--json"])
        run(["gate", "--slug", "mesh"])
        failed = run(["gate", "--slug", "mesh"], expect=1)
        assert "not done" in (failed.stdout + failed.stderr), failed.stdout + failed.stderr
        cases.append("MESH plan gate validates registry/skills; produce gate waits for the subsystem session")
        (workspace / "sub" / "output" / "result.md").write_text(
            "# subsystem output\n\nconcrete content\n", encoding="utf-8"
        )
        (mesh_orchestration / "results").mkdir(parents=True, exist_ok=True)
        (mesh_orchestration / "results" / "sub1.json").write_text(
            json.dumps(
                {
                    "session": "sub1",
                    "status": "done",
                    "summary": "subsystem session done",
                    "outputs": ["sub/output/result.md"],
                    "checks": [{"command": "python -c \"print('ok')\"", "exit_code": 0, "evidence": "ok"}],
                    "issues": [],
                    "next": "",
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        run_orchestrator(["record", str(mesh), "--session", "sub1", "--status", "done", "--json"])
        (mesh / "report.md").write_text("# Report\n\nIntegrated deliverable.\n", encoding="utf-8")
        run(["gate", "--slug", "mesh"])
        cases.append("MESH produce gate advances after the subsystem session is done")

        meta_rd = workspace / "foundry-run" / "meta"
        run(["init", "--slug", "meta", "--route", "META", "--goal", "meta selftest"])
        (meta_rd / "BRIEF.md").write_text(
            "# BRIEF\n\n## 验收测试\n- T1: system has a runnable mechanism\n",
            encoding="utf-8",
        )
        run(["gate", "--slug", "meta"])
        run(["candidate", "--slug", "meta", "--text", "candidate A"])
        run(["candidate", "--slug", "meta", "--text", "candidate B"])
        run(["gate", "--slug", "meta"])
        (meta_rd / "INDEX.md").write_text("# INDEX\n\nA deliverable system index.\n", encoding="utf-8")
        (meta_rd / "README.md").write_text("# README\n\nDocumentation only.\n", encoding="utf-8")
        (meta_rd / "EVAL.md").write_text(
            "# EVAL\n\n## 验收结果\n- T1: 通过；python task_check.py 退出码 0\n",
            encoding="utf-8",
        )
        (meta_rd / "task_check.py").write_text("print('ok')\n", encoding="utf-8")
        meta_manifest = {
            "route": "META",
            "files": ["BRIEF.md", "EVAL.md", "STATE.md", "INDEX.md", "README.md", "task_check.py"],
            "task_checks": [
                {
                    "name": "document as script",
                    "command": "python task_check.py",
                    "script": "README.md",
                    "evidence": "python task_check.py",
                }
            ],
        }
        (meta_rd / "manifest.json").write_text(
            json.dumps(meta_manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        run(["gate", "--slug", "meta"])
        failed = run(["gate", "--slug", "meta"], expect=1)
        assert "script" in (failed.stdout + failed.stderr)
        cases.append("META gate rejects a Markdown file as the runnable task-check script")

        status_json = run(["status", "--slug", "alpha", "--json"])
        payload = json.loads(status_json.stdout)
        assert payload["ok"] and payload["state"]["status"] == "done"
        cases.append("status --json exposes machine-readable state")

        lite = run(
            ["init", "--slug", "lite", "--route", "LITE", "--goal", "not allowed"],
            expect=1,
        )
        assert "route must be BUILD, FOUNDRY or META" in (lite.stdout + lite.stderr)
        cases.append("init rejects LITE (direct-answer route)")
        traversal = run(["status", "--slug", "../escape"], expect=1)
        assert "slug" in (traversal.stdout + traversal.stderr)
        absolute = run(["gate", "--slug", "/tmp/escape"], expect=1)
        assert "slug" in (absolute.stdout + absolute.stderr)
        cases.append("non-init commands reject traversal slugs")

    print(json.dumps({"ok": True, "cases": cases, "count": len(cases)}, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--root",
        default=str(DEFAULT_ROOT),
        help="B workspace root (default: directory containing this checks/ folder)",
    )
    common.add_argument("--json", action="store_true", help="emit JSON instead of human-readable text")

    parser = argparse.ArgumentParser(
        description="Programmatic runtime controller for Prompt Foundry (B) runs.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init", parents=[common], help="create a run and its machine state")
    p.add_argument("--slug", required=True, help="run directory name under foundry-run/")
    p.add_argument("--route", required=True, help="BUILD | FOUNDRY | META")
    p.add_argument("--goal", required=True, help="one-line run goal")
    p.add_argument(
        "--execution-mode",
        choices=["SOLO", "ORCH", "MESH"],
        default="SOLO",
        help="SOLO (current session), ORCH (external task orchestration) or MESH (main/subsystem session mesh)",
    )
    p.add_argument("--execution-reason", default="", help="why ORCH or MESH is used (scale/context/parallelism/subsystems)")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("mode", parents=[common], help="switch execution mode (SOLO/ORCH/MESH) for an active run")
    p.add_argument("--slug", required=True)
    p.add_argument("--execution-mode", required=True, choices=["SOLO", "ORCH", "MESH"])
    p.add_argument("--reason", default=None, help="reason for the mode (recommended for ORCH)")
    p.set_defaults(func=cmd_mode)

    p = sub.add_parser("candidate", parents=[common], help="record a candidate during the plan stage")
    p.add_argument("--slug", required=True)
    p.add_argument("--text", required=True)
    p.set_defaults(func=cmd_candidate)

    p = sub.add_parser("status", parents=[common], help="show machine state and next action")
    p.add_argument("--slug", required=True)
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("gate", parents=[common], help="validate the current stage; advance only on success")
    p.add_argument("--slug", required=True)
    p.add_argument("--task-timeout", type=int, default=300, help="per task-check timeout in seconds")
    p.add_argument("--expect-route", help="externally expected route (BUILD/FOUNDRY/META); fail if state differs")
    p.add_argument("--expect-mode", help="externally expected execution mode (SOLO/ORCH); fail if state differs")
    p.set_defaults(func=cmd_gate)

    p = sub.add_parser(
        "verify",
        parents=[common],
        help="non-mutating external final verification for a done run (does not write STATE; executes declared task checks)",
    )
    p.add_argument("--slug", required=True)
    p.add_argument("--task-timeout", type=int, default=300, help="per task-check timeout in seconds")
    p.add_argument("--expect-route", help="externally expected route (BUILD/FOUNDRY/META); fail if state differs")
    p.add_argument("--expect-mode", help="externally expected execution mode (SOLO/ORCH); fail if state differs")
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("stop", parents=[common], help="mark a non-complete run honestly stopped")
    p.add_argument("--slug", required=True)
    p.add_argument("--reason", required=True)
    p.set_defaults(func=cmd_stop)

    p = sub.add_parser("selftest", parents=[common], help="run negative and mutation tests in a temp workspace")
    p.set_defaults(func=cmd_selftest)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except AssertionError as exc:
        print(f"SELFTEST FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
