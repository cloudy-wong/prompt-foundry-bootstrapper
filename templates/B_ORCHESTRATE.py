#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""External multi-session orchestration controller for ORCH runs.

Usage:
    python checks/orchestrate.py init <run_dir> [--force] [--json]
    python checks/orchestrate.py next <run_dir> [--json]
    python checks/orchestrate.py record <run_dir> --session ID --status done|failed|blocked [--result orchestrations/results/ID.json] [--json]
    python checks/orchestrate.py check <run_dir> [--complete] [--json]
    python checks/orchestrate.py status <run_dir> [--json]
    python checks/orchestrate.py selftest

ORCH is an execution mode orthogonal to the route (LITE/BUILD/FOUNDRY/META).
The main session acts as controller: it writes orchestration/plan.json and one
self-contained brief per session, launches each ready session as a NEW top-level
session (serially, in parallel, or hybrid), then records each result. Sessions
write only their declared write_scope plus their result JSON. The controller
does not trust self-reports: `check --complete` re-validates every result and
output, and run_checks.py calls it for delivered packages declaring
manifest.execution_mode == "ORCH".

This script is stdlib-only and deterministic. It does not launch model sessions
itself; use `next` to get ready sessions and launch prompts (or use `launch`
files with your Harness session API/CLI). Manual launches are supported; in
manual mode token/tool/time usage is unmeasured and must be reported as such.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

B_ROOT = Path(__file__).resolve().parent.parent
PLAN_REL = "orchestration/plan.json"
STATE_REL = "orchestration/state.json"
RESULTS_DIR = "orchestration/results"
LAUNCH_DIR = "orchestration/launch"
KINDS = {"work", "integrate", "verify"}
TOPOLOGIES = {"serial", "parallel", "hybrid"}
PROTECTED_FILES = {
    "BRIEF.md",
    "EVAL.md",
    "manifest.json",
    "STATE.md",
    "STATE.json",
    "runtime.log.jsonl",
}
SESSION_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$")
BRIEF_REQUIRED = (
    ("目标", r"目标|\bgoal\b"),
    ("输入", r"输入|\binputs?\b"),
    ("输出", r"输出|\boutputs?\b"),
    ("验收", r"验收|\bacceptance\b"),
    ("写范围", r"写范围|\bwrite[\s_-]*scope\b"),
    ("预算", r"预算|\bbudget\b"),
    ("上下文", r"上下文|\bcontext\b"),
    ("停机", r"停机|\bstop\b"),
)


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def read_json(path: Path) -> tuple[dict | None, str | None]:
    try:
        data = json.loads(read_text(path))
    except FileNotFoundError:
        return None, f"missing file: {path}"
    except json.JSONDecodeError as exc:
        return None, f"invalid JSON in {path}: {exc}"
    if not isinstance(data, dict):
        return None, f"{path} must contain a JSON object"
    return data, None


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def clean_rel(value: object) -> str | None:
    """Normalize a relative path; return None for unsafe/empty paths."""
    if not isinstance(value, str) or not value.strip():
        return None
    raw = value.strip().replace("\\", "/")
    if raw.startswith("/") or re.match(r"^[A-Za-z]:", raw):
        return None
    parts = [part for part in raw.split("/") if part not in ("", ".")]
    if not parts or any(part == ".." for part in parts):
        return None
    return "/".join(parts)


def is_within(child: str, parent: str) -> bool:
    child_parts = child.split("/")
    parent_parts = parent.split("/")
    return len(child_parts) >= len(parent_parts) and child_parts[: len(parent_parts)] == parent_parts


def overlaps(a: str, b: str) -> bool:
    return is_within(a, b) or is_within(b, a)


def is_protected(path: str) -> bool:
    if path in PROTECTED_FILES:
        return True
    if path == "orchestration" or path.startswith("orchestration/"):
        return True
    return False


def positive_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def normalize_session_paths(session: dict) -> tuple[dict | None, list[str]]:
    """Validate path-like fields of one plan session; return (cleaned, errors)."""
    errors: list[str] = []
    cleaned = dict(session)
    for field in ("inputs", "outputs", "write_scope"):
        raw = session.get(field)
        if not isinstance(raw, list) or not raw:
            errors.append(f"session {session.get('id')!r}: {field} must be a non-empty list of relative paths")
            cleaned[field] = []
            continue
        values: list[str] = []
        for item in raw:
            rel = clean_rel(item)
            if rel is None:
                errors.append(f"session {session.get('id')!r}: unsafe or empty path in {field}: {item!r}")
                continue
            values.append(rel)
        cleaned[field] = values
    brief = clean_rel(session.get("brief"))
    if brief is None:
        errors.append(f"session {session.get('id')!r}: brief must be a safe relative path")
    cleaned["brief"] = brief
    return cleaned, errors


def dependency_closure(sessions: list[dict], errors: list[str]) -> dict[str, set[str]]:
    """Return {id: all transitive dependency ids}; report cycles/bad edges."""
    by_id = {str(s.get("id")): s for s in sessions}
    deps: dict[str, list[str]] = {}
    for sid, session in by_id.items():
        raw = session.get("depends_on", [])
        if not isinstance(raw, list):
            errors.append(f"session {sid}: depends_on must be a list of session ids")
            raw = []
        clean: list[str] = []
        for dep in raw:
            if not isinstance(dep, str) or dep not in by_id:
                errors.append(f"session {sid}: depends_on references unknown session {dep!r}")
            elif dep == sid:
                errors.append(f"session {sid}: cannot depend on itself")
            else:
                clean.append(dep)
        deps[sid] = clean

    closure: dict[str, set[str]] = {}
    visiting: set[str] = set()
    done: set[str] = set()

    def visit(sid: str) -> set[str]:
        if sid in done:
            return closure[sid]
        if sid in visiting:
            errors.append(f"dependency cycle detected at session {sid}")
            return set()
        visiting.add(sid)
        found: set[str] = set()
        for dep in deps.get(sid, []):
            found.add(dep)
            found.update(visit(dep))
        visiting.discard(sid)
        done.add(sid)
        closure[sid] = found
        return found

    for sid in by_id:
        visit(sid)
    return closure


def validate_brief(run_dir: Path, session_id: str, brief_rel: str, errors: list[str]) -> None:
    path = run_dir / brief_rel
    if not path.is_file():
        errors.append(f"session {session_id}: brief does not exist: {brief_rel}")
        return
    text = read_text(path)
    if not text.strip():
        errors.append(f"session {session_id}: brief is empty: {brief_rel}")
        return
    for label, pattern in BRIEF_REQUIRED:
        if not re.search(pattern, text, flags=re.IGNORECASE):
            errors.append(f"session {session_id}: brief missing required field/section: {label}")


def validate_plan(run_dir: Path) -> tuple[dict | None, list[str]]:
    errors: list[str] = []
    plan_path = run_dir / PLAN_REL
    plan, err = read_json(plan_path)
    if err:
        return None, [f"{PLAN_REL}: {err}"]
    assert plan is not None
    if plan.get("schema") != 1:
        errors.append(f"{PLAN_REL}: schema must be 1")
    if plan.get("mode") != "ORCH":
        errors.append(f"{PLAN_REL}: mode must be 'ORCH'")
    if isinstance(plan.get("slug"), str) and plan["slug"] and plan["slug"] != run_dir.name:
        errors.append(f"{PLAN_REL}: slug {plan['slug']!r} does not match run directory name {run_dir.name!r}")
    if not isinstance(plan.get("reason"), str) or not plan["reason"].strip():
        errors.append(f"{PLAN_REL}: reason must explain why external orchestration is used")
    topology = plan.get("topology")
    if topology not in TOPOLOGIES:
        errors.append(f"{PLAN_REL}: topology must be one of {sorted(TOPOLOGIES)}")
    budget = plan.get("budget")
    max_sessions = None
    if not isinstance(budget, dict):
        errors.append(f"{PLAN_REL}: budget must be an object")
    else:
        max_sessions = budget.get("max_sessions")
        if not positive_int(max_sessions):
            errors.append(f"{PLAN_REL}: budget.max_sessions must be a positive integer")
        for key in ("max_total_tokens", "max_total_seconds"):
            if key in budget and not positive_int(budget[key]):
                errors.append(f"{PLAN_REL}: budget.{key} must be a positive integer when present")
    sessions = plan.get("sessions")
    if not isinstance(sessions, list) or len(sessions) < 2:
        errors.append(f"{PLAN_REL}: sessions must be a list with at least 2 entries")
        return plan, errors

    clean_sessions: list[dict] = []
    ids: list[str] = []
    for index, raw in enumerate(sessions, start=1):
        if not isinstance(raw, dict):
            errors.append(f"{PLAN_REL}: sessions[{index}] must be an object")
            continue
        sid = raw.get("id")
        if not isinstance(sid, str) or not SESSION_ID_RE.fullmatch(sid):
            errors.append(f"{PLAN_REL}: sessions[{index}].id must match {SESSION_ID_RE.pattern}")
            continue
        if sid in ids:
            errors.append(f"{PLAN_REL}: duplicate session id: {sid}")
            continue
        ids.append(sid)
        if raw.get("kind") not in KINDS:
            errors.append(f"session {sid}: kind must be one of {sorted(KINDS)}")
        if not isinstance(raw.get("title"), str) or not raw["title"].strip():
            errors.append(f"session {sid}: title must be non-empty")
        session, path_errors = normalize_session_paths(raw)
        errors.extend(path_errors)
        assert session is not None
        acceptance = raw.get("acceptance")
        if not isinstance(acceptance, list) or not acceptance or not all(
            isinstance(item, str) and item.strip() for item in acceptance
        ):
            errors.append(f"session {sid}: acceptance must be a non-empty list of strings")
        session_budget = raw.get("budget")
        if not isinstance(session_budget, dict):
            errors.append(f"session {sid}: budget must be an object")
        else:
            for key in ("max_attempts", "max_tokens", "max_tool_calls", "max_seconds"):
                if not positive_int(session_budget.get(key)):
                    errors.append(f"session {sid}: budget.{key} must be a positive integer")
        for scope in session.get("write_scope", []):
            if is_protected(scope):
                errors.append(f"session {sid}: write_scope may not touch protected path {scope}")
        for output in session.get("outputs", []):
            if is_protected(output):
                errors.append(f"session {sid}: outputs may not touch protected path {output}")
            if not any(is_within(output, scope) for scope in session.get("write_scope", [])):
                errors.append(f"session {sid}: output {output} is outside declared write_scope")
        for item in session.get("inputs", []):
            if is_protected(item) and item.startswith("orchestration/"):
                # Reading the plan/state is not a work input; avoid feedback loops.
                errors.append(f"session {sid}: inputs may not include orchestration control file {item}")
        if session.get("brief"):
            validate_brief(run_dir, sid, session["brief"], errors)
        clean_sessions.append(session)

    if len(clean_sessions) != len(sessions):
        return plan, errors
    plan["sessions"] = clean_sessions

    closure = dependency_closure(clean_sessions, errors)
    by_id = {s["id"]: s for s in clean_sessions}
    work_ids = [s["id"] for s in clean_sessions if s.get("kind") == "work"]
    verify_ids = [s["id"] for s in clean_sessions if s.get("kind") == "verify"]

    if len(work_ids) < 2:
        errors.append("plan requires at least 2 kind=work sessions (parallel/serial work packages)")
    if not verify_ids:
        errors.append("plan requires at least 1 kind=verify session with a fresh context")
    if verify_ids:
        non_verify = [sid for sid in by_id if sid not in verify_ids]
        for vid in verify_ids:
            missing = [sid for sid in non_verify if sid not in closure.get(vid, set())]
            if missing:
                errors.append(
                    f"verify session {vid}: must depend on all non-verify sessions (missing: {', '.join(missing)})"
                )
            for other in clean_sessions:
                if vid in closure.get(other["id"], set()):
                    errors.append(f"session {other['id']}: must not depend on verify session {vid}")
            for other in clean_sessions:
                if other["id"] in verify_ids:
                    continue
                for a in by_id[vid].get("write_scope", []):
                    for b in other.get("write_scope", []):
                        if overlaps(a, b):
                            errors.append(
                                f"verify session {vid}: write_scope {a} overlaps non-verify session {other['id']} scope {b}"
                            )

    if len(work_ids) >= 2:
        ordered = False
        incomparable = False
        for i, a in enumerate(work_ids):
            for b in work_ids[i + 1 :]:
                if a in closure.get(b, set()) or b in closure.get(a, set()):
                    ordered = True
                else:
                    incomparable = True
        computed = "serial" if ordered and not incomparable else "parallel" if incomparable and not ordered else "hybrid"
        if topology in TOPOLOGIES and topology != computed:
            errors.append(
                f"topology {topology!r} does not match the work-session dependency graph (computed {computed!r}; "
                "serial=all work sessions ordered, parallel=no work dependencies, hybrid=both)"
            )

    for i, a in enumerate(clean_sessions):
        for b in clean_sessions[i + 1 :]:
            aid, bid = a["id"], b["id"]
            if aid in closure.get(bid, set()) or bid in closure.get(aid, set()):
                continue
            for a_scope in a.get("write_scope", []):
                for b_scope in b.get("write_scope", []):
                    if overlaps(a_scope, b_scope):
                        errors.append(
                            f"concurrent write scope overlap between {aid} ({a_scope}) and {bid} ({b_scope}); "
                            "add a dependency or split the scope"
                        )

    if isinstance(max_sessions, int) and max_sessions > 0 and max_sessions < len(clean_sessions):
        errors.append(f"budget.max_sessions ({max_sessions}) is less than the number of planned sessions ({len(clean_sessions)})")
    return plan, errors


def initial_state(run_dir: Path, plan: dict) -> dict:
    sessions = {
        s["id"]: {"status": "pending", "attempts": 0, "result": None}
        for s in plan["sessions"]
    }
    return {
        "schema": 1,
        "slug": run_dir.name,
        "created_at": now(),
        "updated_at": now(),
        "total_attempts": 0,
        "sessions": sessions,
        "history": [],
    }


def load_state(run_dir: Path, plan: dict, errors: list[str]) -> dict | None:
    path = run_dir / STATE_REL
    state, err = read_json(path)
    if err:
        errors.append(f"{STATE_REL}: {err}; run init first")
        return None
    assert state is not None
    sessions_state = state.get("sessions")
    if not isinstance(sessions_state, dict):
        errors.append(f"{STATE_REL}: sessions must be an object")
        return None
    plan_ids = {s["id"] for s in plan["sessions"]}
    if set(sessions_state) != plan_ids:
        errors.append(
            f"{STATE_REL}: session ids do not match plan (state={sorted(sessions_state)}, plan={sorted(plan_ids)})"
        )
    return state


def ready_sessions(plan: dict, state: dict) -> list[dict]:
    sessions_state = state.get("sessions") or {}
    ready: list[dict] = []
    for session in plan["sessions"]:
        sid = session["id"]
        current = sessions_state.get(sid) or {}
        status = current.get("status")
        attempts = current.get("attempts") or 0
        max_attempts = session["budget"]["max_attempts"]
        if status not in {"pending", "failed"}:
            continue
        if attempts >= max_attempts:
            continue
        deps = session.get("depends_on") or []
        if all((sessions_state.get(dep) or {}).get("status") == "done" for dep in deps):
            ready.append(session)
    return ready


def all_done(plan: dict, state: dict) -> bool:
    sessions_state = state.get("sessions") or {}
    return all((sessions_state.get(s["id"]) or {}).get("status") == "done" for s in plan["sessions"])


def launch_prompt(run_dir: Path, session: dict) -> str:
    try:
        run_display = str(run_dir.resolve().relative_to(B_ROOT))
    except ValueError:
        run_display = str(run_dir.resolve())
    brief = session.get("brief")
    lines = [
        f"# 外部会话启动语 · {session['id']}",
        "",
        f"在 Harness 中**新建一个顶层会话**（不要复用当前会话，也不要用会话内子代理），工作目录设为 `{B_ROOT}`。",
        f"运行目录：`{run_display}`",
        f"会话类型：`{session.get('kind')}`；依赖会话：{', '.join(session.get('depends_on') or []) or '无'}",
        f"第一步：读 `{run_display}/{brief}`，严格按任务书执行。",
        "只读任务书列出的输入，只写声明的写范围；不得再启动外部会话、子代理或嵌套编排。",
        f"完成后把结果写到 `{run_display}/orchestration/results/{session['id']}.json`（字段见 `{B_ROOT}/templates/SESSION_RESULT.json`），并在交付前运行其中的确定性检查。",
        "不要修改 BRIEF.md、EVAL.md、manifest.json、STATE.*、orchestration/plan.json 或 orchestration/state.json；需要跨范围处理时写进结果 JSON 的 issues。",
    ]
    return "\n".join(lines) + "\n"


def parse_result(run_dir: Path, session: dict, result_path: Path, expected_status: str, errors: list[str]) -> dict | None:
    sid = session["id"]
    if not result_path.is_file():
        errors.append(f"session {sid}: result file does not exist: {result_path}")
        return None
    result, err = read_json(result_path)
    if err:
        errors.append(f"session {sid}: result JSON error: {err}")
        return None
    assert result is not None
    if result.get("session") != sid:
        errors.append(f"session {sid}: result.session must be {sid!r}")
    if result.get("status") != expected_status:
        errors.append(f"session {sid}: result.status {result.get('status')!r} does not match recorded status {expected_status!r}")
    summary = result.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        errors.append(f"session {sid}: result.summary must be non-empty")
    outputs = result.get("outputs")
    if not isinstance(outputs, list) or not all(isinstance(item, str) and item.strip() for item in outputs):
        errors.append(f"session {sid}: result.outputs must be a list of paths")
        outputs = []
    checks = result.get("checks")
    if not isinstance(checks, list):
        errors.append(f"session {sid}: result.checks must be a list")
        checks = []
    issues = result.get("issues")
    if not isinstance(issues, list):
        errors.append(f"session {sid}: result.issues must be a list")
        issues = []
    if expected_status != "done":
        if not issues:
            errors.append(f"session {sid}: non-done result must explain issues")
        return result

    declared = set(session.get("outputs") or [])
    reported = {clean_rel(item) for item in outputs}
    reported.discard(None)
    missing_declared = sorted(declared - reported)
    if missing_declared:
        errors.append(f"session {sid}: result.outputs missing declared outputs: {', '.join(missing_declared)}")
    for rel in sorted(reported - declared):
        errors.append(f"session {sid}: result.outputs contains undeclared output: {rel}")
    for rel in session.get("outputs") or []:
        if rel not in reported:
            continue
        target = run_dir / rel
        if not target.is_file():
            errors.append(f"session {sid}: declared output does not exist: {rel}")
        elif target.stat().st_size == 0:
            errors.append(f"session {sid}: declared output is empty: {rel}")
        if is_protected(rel):
            errors.append(f"session {sid}: output may not touch protected path: {rel}")
        if not any(is_within(rel, scope) for scope in session.get("write_scope") or []):
            errors.append(f"session {sid}: output is outside write_scope: {rel}")
    if not checks:
        errors.append(f"session {sid}: done result must record at least one deterministic check")
    for index, check in enumerate(checks, start=1):
        if not isinstance(check, dict):
            errors.append(f"session {sid}: checks[{index}] must be an object")
            continue
        command = check.get("command")
        exit_code = check.get("exit_code")
        if not isinstance(command, str) or not command.strip():
            errors.append(f"session {sid}: checks[{index}].command must be non-empty")
        if not isinstance(exit_code, int) or isinstance(exit_code, bool):
            errors.append(f"session {sid}: checks[{index}].exit_code must be an integer")
        elif exit_code != 0:
            errors.append(f"session {sid}: checks[{index}] exited {exit_code}; done requires exit_code 0")
    return result


def validate_state(run_dir: Path, plan: dict, state: dict, complete: bool) -> list[str]:
    errors: list[str] = []
    sessions_state = state.get("sessions")
    if not isinstance(sessions_state, dict):
        return [f"{STATE_REL}: sessions must be an object"]
    plan_by_id = {s["id"]: s for s in plan["sessions"]}
    if set(sessions_state) != set(plan_by_id):
        errors.append(f"{STATE_REL}: session ids do not match plan")
        return errors
    for sid, current in sessions_state.items():
        if not isinstance(current, dict):
            errors.append(f"{STATE_REL}: state for {sid} must be an object")
            continue
        status = current.get("status")
        if status not in {"pending", "failed", "blocked", "done"}:
            errors.append(f"{STATE_REL}: invalid status for {sid}: {status!r}")
            continue
        attempts = current.get("attempts")
        if not isinstance(attempts, int) or attempts < 0:
            errors.append(f"{STATE_REL}: attempts for {sid} must be a non-negative integer")
            attempts = 0
        if status == "pending" and attempts != 0:
            errors.append(f"{STATE_REL}: {sid} is pending but has attempts={attempts}")
        if status != "pending":
            if attempts < 1:
                errors.append(f"{STATE_REL}: {sid} is {status} but has no recorded attempt")
            result_rel = current.get("result")
            if not isinstance(result_rel, str) or not result_rel:
                errors.append(f"{STATE_REL}: {sid} has no result path recorded")
            else:
                result_path = (run_dir / result_rel).resolve()
                try:
                    result_path.relative_to(run_dir.resolve())
                except ValueError:
                    errors.append(f"{STATE_REL}: {sid} result escapes run_dir: {result_rel}")
                else:
                    parse_result(
                        run_dir,
                        plan_by_id[sid],
                        result_path,
                        current.get("result_status", status),
                        errors,
                    )
        if complete and status != "done":
            errors.append(f"session {sid} is not done (status={status})")
    total_attempts = state.get("total_attempts")
    if not isinstance(total_attempts, int) or total_attempts < 0:
        errors.append(f"{STATE_REL}: total_attempts must be a non-negative integer")
    else:
        counted = sum(
            current.get("attempts", 0) for current in sessions_state.values() if isinstance(current, dict)
        )
        if total_attempts != counted:
            errors.append(f"{STATE_REL}: total_attempts ({total_attempts}) does not equal sum of session attempts ({counted})")
        max_sessions = plan.get("budget", {}).get("max_sessions")
        if isinstance(max_sessions, int) and total_attempts > max_sessions:
            errors.append(f"{STATE_REL}: total_attempts ({total_attempts}) exceeds budget.max_sessions ({max_sessions})")
    if complete and not all_done(plan, state):
        if not any("is not done" in item for item in errors):
            errors.append("not all sessions are done")
    return errors


def cmd_init(args: argparse.Namespace) -> int:
    run_dir = Path(args.run_dir).expanduser().resolve()
    errors: list[str] = []
    if not run_dir.is_dir():
        errors.append(f"run_dir is not a directory: {run_dir}")
        return emit(args, {"ok": False, "errors": errors}, f"FAIL: {errors[0]}")
    plan, plan_errors = validate_plan(run_dir)
    errors.extend(plan_errors)
    if plan is not None and errors:
        return emit(args, {"ok": False, "errors": errors}, "FAIL:\n" + "\n".join(f"  - {e}" for e in errors))
    state_path = run_dir / STATE_REL
    if state_path.exists() and not args.force:
        return emit(
            args,
            {"ok": False, "errors": ["orchestration state already exists; use --force to reset"]},
            "FAIL: orchestration state already exists; use --force to reset",
        )
    assert plan is not None
    state = initial_state(run_dir, plan)
    write_json(state_path, state)
    launch_dir = run_dir / LAUNCH_DIR
    launch_dir.mkdir(parents=True, exist_ok=True)
    return emit(
        args,
        {"ok": True, "run_dir": str(run_dir), "topology": plan.get("topology"), "sessions": len(plan["sessions"])},
        f"init ok: {run_dir} (sessions={len(plan['sessions'])}, topology={plan.get('topology')})",
    )


def cmd_next(args: argparse.Namespace) -> int:
    run_dir = Path(args.run_dir).expanduser().resolve()
    plan, errors = validate_plan(run_dir)
    if plan is None or errors:
        return emit(args, {"ok": False, "errors": errors}, "FAIL:\n" + "\n".join(f"  - {e}" for e in errors))
    assert plan is not None
    state = load_state(run_dir, plan, errors)
    if state is None or errors:
        return emit(args, {"ok": False, "errors": errors}, "FAIL:\n" + "\n".join(f"  - {e}" for e in errors))
    ready = ready_sessions(plan, state)
    launch_dir = run_dir / LAUNCH_DIR
    launch_dir.mkdir(parents=True, exist_ok=True)
    payload_ready = []
    for session in ready:
        prompt = launch_prompt(run_dir, session)
        launch_rel = f"{LAUNCH_DIR}/{session['id']}.md"
        (run_dir / launch_rel).write_text(prompt, encoding="utf-8")
        payload_ready.append(
            {
                "id": session["id"],
                "kind": session.get("kind"),
                "title": session.get("title"),
                "brief": session.get("brief"),
                "launch": launch_rel,
                "depends_on": session.get("depends_on") or [],
            }
        )
    complete = all_done(plan, state)
    if complete:
        human = f"all sessions done; run check --complete for final verification ({run_dir})"
    elif payload_ready:
        mode = "parallel: launch these ready sessions together" if plan.get("topology") == "parallel" else "launch ready sessions according to topology"
        human = f"ready sessions ({mode}):\n" + "\n".join(
            f"  - {item['id']} [{item['kind']}] {item['title']} -> {item['launch']}" for item in payload_ready
        )
    else:
        human = "no ready sessions: waiting for dependencies, or all remaining sessions are blocked"
    payload = {
        "ok": True,
        "run_dir": str(run_dir),
        "topology": plan.get("topology"),
        "complete": complete,
        "ready": payload_ready,
    }
    return emit(args, payload, human)


def cmd_record(args: argparse.Namespace) -> int:
    run_dir = Path(args.run_dir).expanduser().resolve()
    plan, errors = validate_plan(run_dir)
    if plan is None or errors:
        return emit(args, {"ok": False, "errors": errors}, "FAIL:\n" + "\n".join(f"  - {e}" for e in errors))
    assert plan is not None
    state = load_state(run_dir, plan, errors)
    if state is None or errors:
        return emit(args, {"ok": False, "errors": errors}, "FAIL:\n" + "\n".join(f"  - {e}" for e in errors))
    sid = args.session
    by_id = {s["id"]: s for s in plan["sessions"]}
    if sid not in by_id:
        return emit(args, {"ok": False, "errors": [f"unknown session: {sid}"]}, f"FAIL: unknown session: {sid}")
    session = by_id[sid]
    current = state["sessions"].get(sid) or {}
    if current.get("status") == "done":
        return emit(
            args,
            {"ok": False, "errors": [f"session {sid} is already done"]},
            f"FAIL: session {sid} is already done",
        )
    attempts_before = current.get("attempts") or 0
    max_attempts = session["budget"]["max_attempts"]
    if attempts_before >= max_attempts:
        return emit(
            args,
            {"ok": False, "errors": [f"session {sid} reached max_attempts={max_attempts}; mark it blocked or revise the plan"]},
            f"FAIL: session {sid} reached max_attempts={max_attempts}",
        )
    max_sessions = plan["budget"]["max_sessions"]
    total_attempts = state.get("total_attempts") or 0
    if total_attempts >= max_sessions:
        return emit(
            args,
            {"ok": False, "errors": [f"budget.max_sessions={max_sessions} exhausted"]},
            f"FAIL: budget.max_sessions={max_sessions} exhausted",
        )
    deps = session.get("depends_on") or []
    not_done = [dep for dep in deps if (state["sessions"].get(dep) or {}).get("status") != "done"]
    if not_done:
        return emit(
            args,
            {"ok": False, "errors": [f"session {sid} dependencies not done: {', '.join(not_done)}"]},
            f"FAIL: session {sid} dependencies not done: {', '.join(not_done)}",
        )
    result_rel_arg = args.result
    if result_rel_arg is None:
        result_rel = f"{RESULTS_DIR}/{sid}.json"
    else:
        result_rel = clean_rel(result_rel_arg) or ""
        if not result_rel:
            return emit(args, {"ok": False, "errors": ["--result must be a safe relative path"]}, "FAIL: unsafe --result path")
        if not result_rel.startswith("orchestration/"):
            return emit(
                args,
                {"ok": False, "errors": ["--result must live under orchestration/ (control artifacts, not deliverables)"]},
                "FAIL: --result must live under orchestration/",
            )
    result_path = (run_dir / result_rel).resolve()
    try:
        result_path.relative_to(run_dir.resolve())
    except ValueError:
        return emit(args, {"ok": False, "errors": ["result path escapes run_dir"]}, "FAIL: result path escapes run_dir")
    result, result_errors = None, []
    result = parse_result(run_dir, session, result_path, args.status, result_errors)
    errors.extend(result_errors)
    if errors:
        return emit(args, {"ok": False, "errors": errors}, "FAIL:\n" + "\n".join(f"  - {e}" for e in errors))
    attempts = attempts_before + 1
    status = args.status
    if status == "failed" and attempts >= max_attempts:
        status = "blocked"
    state["sessions"][sid] = {
        "status": status,
        "result_status": args.status,
        "attempts": attempts,
        "result": result_rel,
        "updated_at": now(),
    }
    state["total_attempts"] = total_attempts + 1
    state.setdefault("history", []).append(
        {
            "at": now(),
            "session": sid,
            "status": args.status,
            "recorded_status": status,
            "attempt": attempts,
            "result": result_rel,
        }
    )
    state["updated_at"] = now()
    write_json(run_dir / STATE_REL, state)
    return emit(
        args,
        {
            "ok": True,
            "session": sid,
            "status": status,
            "attempts": attempts,
            "total_attempts": state["total_attempts"],
        },
        f"recorded {sid}: status={status}, attempts={attempts}, total_attempts={state['total_attempts']}",
    )


def cmd_check(args: argparse.Namespace) -> int:
    run_dir = Path(args.run_dir).expanduser().resolve()
    errors: list[str] = []
    if not run_dir.is_dir():
        errors.append(f"run_dir is not a directory: {run_dir}")
        return emit(args, {"ok": False, "errors": errors, "complete": False}, f"FAIL: {errors[0]}")
    plan, plan_errors = validate_plan(run_dir)
    errors.extend(plan_errors)
    if plan is None:
        return emit(args, {"ok": False, "errors": errors, "complete": False}, "FAIL:\n" + "\n".join(f"  - {e}" for e in errors))
    state = load_state(run_dir, plan, errors)
    if state is not None:
        errors.extend(validate_state(run_dir, plan, state, args.complete))
    complete = bool(state and all_done(plan, state) and args.complete and not errors)
    payload = {
        "ok": not errors,
        "run_dir": str(run_dir),
        "topology": plan.get("topology"),
        "complete": complete,
        "sessions": [session["id"] for session in plan["sessions"]],
        "ready": [s["id"] for s in ready_sessions(plan, state)] if state else [],
        "errors": errors,
    }
    if errors:
        human = "FAIL:\n" + "\n".join(f"  - {e}" for e in errors)
    elif complete:
        human = f"PASS: all {len(plan['sessions'])} sessions done and verified"
    else:
        human = "PASS (structure valid; run with --complete after all sessions are done)"
    return emit(args, payload, human)


def cmd_status(args: argparse.Namespace) -> int:
    run_dir = Path(args.run_dir).expanduser().resolve()
    plan, errors = validate_plan(run_dir)
    if plan is None or errors:
        return emit(args, {"ok": False, "errors": errors}, "FAIL:\n" + "\n".join(f"  - {e}" for e in errors))
    assert plan is not None
    state = load_state(run_dir, plan, errors)
    if state is None or errors:
        return emit(args, {"ok": False, "errors": errors}, "FAIL:\n" + "\n".join(f"  - {e}" for e in errors))
    sessions_payload = []
    for session in plan["sessions"]:
        current = state["sessions"].get(session["id"]) or {}
        sessions_payload.append(
            {
                "id": session["id"],
                "kind": session.get("kind"),
                "status": current.get("status"),
                "attempts": current.get("attempts"),
                "depends_on": session.get("depends_on") or [],
            }
        )
    payload = {
        "ok": True,
        "run_dir": str(run_dir),
        "topology": plan.get("topology"),
        "total_attempts": state.get("total_attempts"),
        "max_sessions": plan.get("budget", {}).get("max_sessions"),
        "complete": all_done(plan, state),
        "sessions": sessions_payload,
        "ready": [s["id"] for s in ready_sessions(plan, state)],
    }
    human = "\n".join(
        f"{item['id']} [{item['kind']}] status={item['status']} attempts={item['attempts']} deps={','.join(item['depends_on']) or '-'}"
        for item in sessions_payload
    )
    human += f"\ntotal_attempts={state.get('total_attempts')}/{plan.get('budget', {}).get('max_sessions')} ready={payload['ready']}"
    return emit(args, payload, human)


def emit(args: argparse.Namespace, payload: dict, human: str) -> int:
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        if payload.get("ok"):
            print(human)
        else:
            print(human, file=sys.stderr)
    return 0 if payload.get("ok") else 1


def make_fixture(base: Path, name: str, topology: str = "parallel", overlap: bool = False, no_verify: bool = False) -> Path:
    run_dir = base / name
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "BRIEF.md").write_text("# BRIEF\n\n## 验收测试\n\n- T1: files exist\n- T2: files exist\n", encoding="utf-8")
    scopes = ["parts/shared/"] if overlap else None
    sessions = [
        {
            "id": "w1",
            "kind": "work",
            "title": "工作包 1",
            "depends_on": [],
            "brief": "orchestration/sessions/w1.md",
            "inputs": ["BRIEF.md"],
            "outputs": ["parts/w1/a.md"],
            "write_scope": [scopes[0] if scopes else "parts/w1/"],
            "acceptance": ["T1"],
            "budget": {"max_attempts": 2, "max_tokens": 1000, "max_tool_calls": 5, "max_seconds": 60},
        },
        {
            "id": "w2",
            "kind": "work",
            "title": "工作包 2",
            "depends_on": [],
            "brief": "orchestration/sessions/w2.md",
            "inputs": ["BRIEF.md"],
            "outputs": ["parts/w2/b.md"],
            "write_scope": [scopes[0] if scopes else "parts/w2/"],
            "acceptance": ["T2"],
            "budget": {"max_attempts": 2, "max_tokens": 1000, "max_tool_calls": 5, "max_seconds": 60},
        },
    ]
    if topology == "serial":
        sessions[1]["depends_on"] = ["w1"]
        sessions[1]["write_scope"] = ["parts/w2/"]
        sessions[1]["outputs"] = ["parts/w2/b.md"]
    if not no_verify:
        sessions.append(
            {
                "id": "v1",
                "kind": "verify",
                "title": "独立验收",
                "depends_on": ["w1", "w2"],
                "brief": "orchestration/sessions/v1.md",
                "inputs": ["BRIEF.md"],
                "outputs": ["verification/v1/report.md"],
                "write_scope": ["verification/v1/"],
                "acceptance": ["T1", "T2"],
                "budget": {"max_attempts": 2, "max_tokens": 1000, "max_tool_calls": 5, "max_seconds": 60},
            }
        )
    plan = {
        "schema": 1,
        "mode": "ORCH",
        "slug": name,
        "topology": topology,
        "reason": "test fixture",
        "budget": {"max_sessions": 8, "max_total_tokens": 100000, "max_total_seconds": 600},
        "sessions": sessions,
    }
    (run_dir / "orchestration/sessions").mkdir(parents=True, exist_ok=True)
    (run_dir / "orchestration/plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    brief_template = (
        "# 任务书 {sid}\n\n## 目标\n完成工作。\n\n## 输入\nBRIEF.md\n\n## 输出\n{out}\n\n"
        "## 写范围\n{scope}\n\n## 验收与证据\n运行检查并填结果。\n\n## 上下文与预算\n只读输入。\n\n## 停机\n预算用尽即停。\n"
    )
    for session in plan["sessions"]:
        (run_dir / session["brief"]).write_text(
            brief_template.format(sid=session["id"], out=session["outputs"][0], scope=session["write_scope"][0]),
            encoding="utf-8",
        )
    return run_dir


def write_result(run_dir: Path, sid: str, status: str = "done", missing_check: bool = False) -> None:
    plan = json.loads((run_dir / "orchestration/plan.json").read_text(encoding="utf-8"))
    session = next(s for s in plan["sessions"] if s["id"] == sid)
    outputs = []
    for rel in session["outputs"]:
        path = run_dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if status == "done":
            path.write_text(f"# {sid} output\n\nreal content for {rel}\n", encoding="utf-8")
            outputs.append(rel)
    result = {
        "session": sid,
        "status": status,
        "summary": f"{sid} finished",
        "outputs": outputs,
        "checks": [] if missing_check else [{"command": "python -c \"print('ok')\"", "exit_code": 0, "evidence": "ok"}],
        "issues": [] if status == "done" else ["fixture failure"],
        "next": "",
    }
    result_path = run_dir / f"orchestration/results/{sid}.json"
    result_path.parent.mkdir(parents=True, exist_ok=True)
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")


def cmd_selftest(args: argparse.Namespace) -> int:
    here = Path(__file__).resolve()
    cases: list[str] = []
    with tempfile.TemporaryDirectory(prefix="pf_orch_") as tmp:
        base = Path(tmp)

        def run(*cli: str, expect: int = 0) -> subprocess.CompletedProcess:
            proc = subprocess.run([sys.executable, str(here), *cli], capture_output=True, text=True, timeout=60)
            if proc.returncode != expect:
                raise AssertionError(
                    f"orchestrate {' '.join(cli)} expected {expect}, got {proc.returncode}\n"
                    f"stdout: {proc.stdout[:2500]}\nstderr: {proc.stderr[:1200]}"
                )
            return proc

        def complete_plan(name: str, **kwargs: object) -> tuple[Path, dict]:
            run_dir = make_fixture(base, name, **kwargs)
            init = run("init", str(run_dir), "--json")
            assert json.loads(init.stdout)["ok"]
            return run_dir, json.loads((run_dir / "orchestration/plan.json").read_text(encoding="utf-8"))

        # Valid parallel plan: both workers ready first, verify waits.
        rd, plan = complete_plan("parallel")
        payload = json.loads(run("next", str(rd), "--json").stdout)
        assert {item["id"] for item in payload["ready"]} == {"w1", "w2"}, payload
        for sid in ("w1", "w2"):
            write_result(rd, sid)
            run("record", str(rd), "--session", sid, "--status", "done", "--json")
        payload = json.loads(run("next", str(rd), "--json").stdout)
        assert {item["id"] for item in payload["ready"]} == {"v1"}, payload
        write_result(rd, "v1")
        run("record", str(rd), "--session", "v1", "--status", "done", "--json")
        done = json.loads(run("check", str(rd), "--complete", "--json").stdout)
        assert done["ok"] and done["complete"], done
        cases.append("parallel: ready set includes only independent workers, then verify; complete check passes")

        # Serial plan: w2 is not ready until w1 is done.
        rd = make_fixture(base, "serial", topology="serial")
        run("init", str(rd), "--json")
        payload = json.loads(run("next", str(rd), "--json").stdout)
        assert {item["id"] for item in payload["ready"]} == {"w1"}, payload
        write_result(rd, "w1")
        run("record", str(rd), "--session", "w1", "--status", "done", "--json")
        payload = json.loads(run("next", str(rd), "--json").stdout)
        assert {item["id"] for item in payload["ready"]} == {"w2"}, payload
        cases.append("serial: downstream session becomes ready only after its dependency is done")

        # Overlapping parallel writers are rejected.
        rd = make_fixture(base, "overlap", overlap=True)
        failed = run("init", str(rd), "--json", expect=1)
        assert "overlap" in (failed.stdout + failed.stderr), failed.stdout + failed.stderr
        cases.append("parallel overlapping write scopes rejected")

        # Missing verify session is rejected.
        rd = make_fixture(base, "no_verify", no_verify=True)
        failed = run("check", str(rd), "--json", expect=1)
        assert "verify" in (failed.stdout + failed.stderr), failed.stdout + failed.stderr
        cases.append("plan without a verify session rejected")

        # A done result without a recorded check is rejected.
        rd = make_fixture(base, "no_check")
        run("init", str(rd), "--json")
        write_result(rd, "w1", missing_check=True)
        failed = run("record", str(rd), "--session", "w1", "--status", "done", "--json", expect=1)
        assert "check" in (failed.stdout + failed.stderr), failed.stdout + failed.stderr
        cases.append("done result without deterministic check rejected")

        # Failed session can be retried with a new attempt; after max_attempts it blocks.
        rd = make_fixture(base, "retry")
        run("init", str(rd), "--json")
        write_result(rd, "w1", status="failed")
        payload = json.loads(run("record", str(rd), "--session", "w1", "--status", "failed", "--json").stdout)
        assert payload["status"] == "failed" and payload["attempts"] == 1, payload
        payload = json.loads(run("next", str(rd), "--json").stdout)
        assert "w1" in {item["id"] for item in payload["ready"]}, payload
        write_result(rd, "w1", status="failed")
        payload = json.loads(run("record", str(rd), "--session", "w1", "--status", "failed", "--json").stdout)
        assert payload["status"] == "blocked", payload
        payload = json.loads(run("next", str(rd), "--json").stdout)
        assert "w1" not in {item["id"] for item in payload["ready"]}, payload
        cases.append("failed session retries until max_attempts, then blocks")

        # Complete check rejects pending sessions.
        rd = make_fixture(base, "incomplete")
        run("init", str(rd), "--json")
        failed = run("check", str(rd), "--complete", "--json", expect=1)
        assert "not done" in (failed.stdout + failed.stderr), failed.stdout + failed.stderr
        cases.append("--complete rejects pending sessions")

    print(json.dumps({"ok": True, "cases": cases, "count": len(cases)}, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="emit JSON instead of human-readable text")
    parser = argparse.ArgumentParser(
        description="External multi-session orchestration controller for ORCH runs.",
        epilog="See modules/15-orchestrate.md for the protocol and templates/ for plan/session/result shapes.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init", parents=[common], help="validate plan and briefs; create orchestration state")
    p.add_argument("run_dir", help="run directory, e.g. foundry-run/<slug>")
    p.add_argument("--force", action="store_true", help="reset orchestration state if it already exists")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("next", parents=[common], help="show ready sessions and write launch prompts")
    p.add_argument("run_dir")
    p.set_defaults(func=cmd_next)

    p = sub.add_parser("record", parents=[common], help="record one session attempt/result and update state")
    p.add_argument("run_dir")
    p.add_argument("--session", required=True, help="session id from plan.json")
    p.add_argument("--status", required=True, choices=["done", "failed", "blocked"])
    p.add_argument("--result", help="result JSON path relative to run_dir (default: orchestration/results/<id>.json)")
    p.set_defaults(func=cmd_record)

    p = sub.add_parser("check", parents=[common], help="validate plan, briefs, state and (with --complete) all results")
    p.add_argument("run_dir")
    p.add_argument("--complete", action="store_true", help="require every session done with validated results")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("status", parents=[common], help="show session status, attempts and ready sessions")
    p.add_argument("run_dir")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("selftest", help="run positive and negative fixtures in a temp directory")
    p.set_defaults(func=cmd_selftest, json=False)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except AssertionError as exc:
        print(json.dumps({"ok": False, "selftest_error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
