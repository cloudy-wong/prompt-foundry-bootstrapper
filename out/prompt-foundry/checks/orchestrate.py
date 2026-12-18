#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""External multi-session orchestration controller for ORCH and MESH runs.

Usage:
    python checks/orchestrate.py [--root SYSTEM_ROOT] registry [--json]
    python checks/orchestrate.py init <run_dir> [--force] [--json]
    python checks/orchestrate.py next <run_dir> [--json]
    python checks/orchestrate.py record <run_dir> --session ID --status done|failed|blocked [--result orchestrations/results/ID.json] [--json]
    python checks/orchestrate.py sync <run_dir> [--json]
    python checks/orchestrate.py run <run_dir> [--provider auto|default|opencode-go] [--profile headless] [--max-rounds N] [--json]
    python checks/orchestrate.py check <run_dir> [--complete] [--json]
    python checks/orchestrate.py status <run_dir> [--json]
    python checks/orchestrate.py scaffold <target_root> --name NAME [--entry AGENTS.md] [--index INDEX.md] [--wire] [--force] [--json]
    python checks/orchestrate.py selftest

ORCH and MESH are execution modes orthogonal to the route (LITE/BUILD/FOUNDRY/META).
ORCH splits a large task into independent work packages (>=2 work sessions plus
an independent verify session). MESH is the session mesh: the main system and
each subsystem/module/content session are SEPARATE top-level sessions, organized
by subsystem, module, content or stage. Both use the same plan -> brief -> launch
-> result lifecycle in orchestration/. A subsystem session reads its entry from
system/registry.json; the main session only reads handoff artifacts. Fixed
procedures are referenced as skills/<id>/SKILL.md from the brief, not copied.

This script is stdlib-only. `run` launches ready sessions through
checks/dsh_session.py as REAL new DSH top-level sessions (dsh --profile headless
--json, no --session-id), records the returned session id, verifies the
persisted header has delegationDepth=0, rejects banned nested-agent tool calls
and enforces each session's token/tool/time budget. Plans declare
`launch: auto` (default) or `launch: manual`; auto plans require verified launch
evidence before a session may be recorded done or pass `check --complete`.
Manual mode (`next` + user-opened top-level session) remains an explicit
fallback and is reported as unverified; in manual mode token/tool/time usage
is unmeasured and must be reported as such.

`scaffold` copies this controller, mesh/PROTOCOL.md, the session templates and
the session-mesh skill into another system root so that its own artifacts can
inherit the same orchestration; `registry` validates the system registry/skills.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

B_ROOT = Path(__file__).resolve().parent.parent
ROOT = B_ROOT
PLAN_REL = "orchestration/plan.json"
STATE_REL = "orchestration/state.json"
RESULTS_DIR = "orchestration/results"
LAUNCH_DIR = "orchestration/launch"
RUNS_DIR = "orchestration/runs"
KINDS = {"work", "integrate", "verify", "subsystem", "module", "content"}
WORK_KINDS = {"work", "subsystem", "module", "content"}
MODES = {"ORCH", "MESH"}
LAUNCH_MODES = {"auto", "manual"}
REGISTRY_REL = "system/registry.json"
ROOT_PROTECTED = {"system/registry.json"}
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
MESH_BRIEF_REQUIRED = (
    ("入口", r"入口|\bentry\b"),
    ("技能", r"技能|\bskills?\b"),
)
POLICY_DEFAULT = {
    "session_isolation": "top-level-session",
    "handoff": "file-only",
    "organize_by": ["subsystem", "module", "content", "stage"],
    "split_when": [
        "context reaches 60 percent",
        "one context compaction already happened",
        "more than two long phases in one session",
        "independent write scopes",
        "another subsystem is needed",
    ],
    "skills_for_fixed_parts": True,
    "nested_subagents": False,
}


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


def path_overlaps(a: Path, b: Path) -> bool:
    """True when one absolute path equals or contains the other."""
    return path_within(a, b) or path_within(b, a)


def path_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except (OSError, ValueError):
        return False


def session_path_base(session: dict) -> str:
    return "root" if session.get("path_base") == "root" else "run"


def session_base(run_dir: Path, session: dict) -> Path:
    return ROOT if session_path_base(session) == "root" else run_dir


def session_abs(run_dir: Path, session: dict, rel: str) -> Path:
    return session_base(run_dir, session) / rel


def is_protected_abs(run_dir: Path, path: Path) -> bool:
    """Control artifacts may not be written by any session."""
    rd = run_dir.resolve()
    target = path.resolve()
    for rel in ROOT_PROTECTED:
        protected = (ROOT / rel).resolve()
        if target == protected or path_within(protected, target):
            return True
    if target == rd or path_within(rd, target):
        return True
    for rel in PROTECTED_FILES:
        protected = (rd / rel).resolve()
        if target == protected or path_within(protected, target):
            return True
    orchestration = (rd / "orchestration").resolve()
    if target == orchestration or path_within(orchestration, target):
        return True
    return False


def validate_skill_file(path: Path) -> list[str]:
    errors: list[str] = []
    if not path.is_file():
        return [f"skill file does not exist: {path}"]
    text = read_text(path)
    if not text.startswith("---"):
        errors.append(f"skill {path} must start with YAML frontmatter")
        return errors
    parts = text.split("---", 2)
    if len(parts) < 3:
        errors.append(f"skill {path} has unterminated YAML frontmatter")
        return errors
    front = parts[1]
    if not re.search(r"(?m)^name\s*:\s*\S+", front):
        errors.append(f"skill {path} frontmatter needs a name")
    if not re.search(r"(?m)^description\s*:\s*\S+", front):
        errors.append(f"skill {path} frontmatter needs a description")
    return errors


def validate_registry_at(root: Path) -> tuple[dict | None, list[str]]:
    """Validate system/registry.json, subsystem entries/indexes and skills."""
    errors: list[str] = []
    path = root / REGISTRY_REL
    registry, err = read_json(path)
    if err:
        return None, [f"{REGISTRY_REL}: {err}"]
    assert registry is not None
    if registry.get("schema") != 1:
        errors.append(f"{REGISTRY_REL}: schema must be 1")
    if not isinstance(registry.get("name"), str) or not registry["name"].strip():
        errors.append(f"{REGISTRY_REL}: name must be non-empty")
    main = registry.get("main")
    if not isinstance(main, dict):
        errors.append(f"{REGISTRY_REL}: main must be an object")
    else:
        if not isinstance(main.get("id"), str) or not main["id"].strip():
            errors.append(f"{REGISTRY_REL}: main.id must be non-empty")
        for field in ("entry", "index"):
            rel = clean_rel(main.get(field))
            if rel is None:
                errors.append(f"{REGISTRY_REL}: main.{field} must be a safe relative path")
            elif not path_within(root / rel, root):
                errors.append(f"{REGISTRY_REL}: main.{field} escapes the system root: {rel}")
            elif not (root / rel).is_file():
                errors.append(f"{REGISTRY_REL}: main.{field} does not exist: {rel}")
    subsystems = registry.get("subsystems", [])
    if not isinstance(subsystems, list):
        errors.append(f"{REGISTRY_REL}: subsystems must be a list")
        subsystems = []
    seen_subsystems: set[str] = set()
    for index, raw in enumerate(subsystems, start=1):
        if not isinstance(raw, dict):
            errors.append(f"{REGISTRY_REL}: subsystems[{index}] must be an object")
            continue
        sid = raw.get("id")
        if not isinstance(sid, str) or not sid.strip():
            errors.append(f"{REGISTRY_REL}: subsystems[{index}].id must be non-empty")
            continue
        if sid in seen_subsystems:
            errors.append(f"{REGISTRY_REL}: duplicate subsystem id: {sid}")
            continue
        seen_subsystems.add(sid)
        for field in ("entry", "index"):
            rel = clean_rel(raw.get(field))
            if rel is None:
                errors.append(f"{REGISTRY_REL}: subsystem {sid}.{field} must be a safe relative path")
            elif not path_within(root / rel, root):
                errors.append(f"{REGISTRY_REL}: subsystem {sid}.{field} escapes the system root: {rel}")
            elif not (root / rel).is_file():
                errors.append(f"{REGISTRY_REL}: subsystem {sid}.{field} does not exist: {rel}")
        trigger = raw.get("trigger")
        if trigger is not None and (not isinstance(trigger, str) or not trigger.strip()):
            errors.append(f"{REGISTRY_REL}: subsystem {sid}.trigger must be non-empty when present")
    skills = registry.get("skills", [])
    if not isinstance(skills, list):
        errors.append(f"{REGISTRY_REL}: skills must be a list")
        skills = []
    seen_skills: set[str] = set()
    for index, raw in enumerate(skills, start=1):
        if not isinstance(raw, dict):
            errors.append(f"{REGISTRY_REL}: skills[{index}] must be an object")
            continue
        sid = raw.get("id")
        if not isinstance(sid, str) or not sid.strip():
            errors.append(f"{REGISTRY_REL}: skills[{index}].id must be non-empty")
            continue
        if sid in seen_skills:
            errors.append(f"{REGISTRY_REL}: duplicate skill id: {sid}")
            continue
        seen_skills.add(sid)
        rel = clean_rel(raw.get("path"))
        if rel is None:
            errors.append(f"{REGISTRY_REL}: skill {sid}.path must be a safe relative path")
            continue
        if not path_within(root / rel, root):
            errors.append(f"{REGISTRY_REL}: skill {sid}.path escapes the system root: {rel}")
            continue
        errors.extend(validate_skill_file(root / rel))
    return registry, errors


def positive_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def normalize_session_paths(session: dict) -> tuple[dict | None, list[str]]:
    """Validate path-like fields of one plan session; return (cleaned, errors)."""
    errors: list[str] = []
    cleaned = dict(session)
    path_base = session.get("path_base", "run")
    if path_base not in {"run", "root"}:
        errors.append(f"session {session.get('id')!r}: path_base must be 'run' or 'root'")
        path_base = "run"
    cleaned["path_base"] = path_base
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


def validate_brief(
    run_dir: Path,
    session_id: str,
    brief_rel: str,
    errors: list[str],
    mesh: bool = False,
    entry: str | None = None,
    skills: list[str] | None = None,
) -> None:
    path = run_dir / brief_rel
    if not path_within(path, run_dir):
        errors.append(f"session {session_id}: brief escapes run_dir: {brief_rel}")
        return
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
    if mesh:
        for label, pattern in MESH_BRIEF_REQUIRED:
            if not re.search(pattern, text, flags=re.IGNORECASE):
                errors.append(f"session {session_id}: MESH brief missing required field/section: {label}")
        if entry and entry not in text:
            errors.append(f"session {session_id}: MESH brief must name its entry path: {entry}")
        for skill in skills or []:
            if skill not in text:
                errors.append(f"session {session_id}: MESH brief must name its skill path: {skill}")


def validate_plan(run_dir: Path) -> tuple[dict | None, list[str]]:
    errors: list[str] = []
    plan_path = run_dir / PLAN_REL
    plan, err = read_json(plan_path)
    if err:
        return None, [f"{PLAN_REL}: {err}"]
    assert plan is not None
    if plan.get("schema") != 1:
        errors.append(f"{PLAN_REL}: schema must be 1")
    mode = plan.get("mode")
    if mode not in MODES:
        errors.append(f"{PLAN_REL}: mode must be one of {sorted(MODES)}")
    launch_mode = plan.get("launch", "auto")
    if launch_mode not in LAUNCH_MODES:
        errors.append(f"{PLAN_REL}: launch must be one of {sorted(LAUNCH_MODES)} (auto default; manual is an explicit unverified fallback)")
    state_path = run_dir / "STATE.json"
    if state_path.is_file():
        try:
            run_state = json.loads(read_text(state_path))
        except (OSError, json.JSONDecodeError):
            run_state = None
        if isinstance(run_state, dict):
            run_mode = run_state.get("execution_mode")
            if isinstance(run_mode, str) and run_mode.strip().upper() in MODES:
                if run_mode.strip().upper() != mode:
                    errors.append(
                        f"{PLAN_REL}: mode {mode!r} does not match the controller run execution_mode {run_mode!r}"
                    )
    if isinstance(plan.get("slug"), str) and plan["slug"] and plan["slug"] != run_dir.name:
        errors.append(f"{PLAN_REL}: slug {plan['slug']!r} does not match run directory name {run_dir.name!r}")
    if not isinstance(plan.get("reason"), str) or not plan["reason"].strip():
        errors.append(f"{PLAN_REL}: reason must explain why external orchestration is used")
    topology = plan.get("topology")
    if mode == "ORCH" and topology not in TOPOLOGIES:
        errors.append(f"{PLAN_REL}: topology must be one of {sorted(TOPOLOGIES)}")
    if mode == "MESH" and topology is not None and topology not in TOPOLOGIES:
        errors.append(f"{PLAN_REL}: topology must be one of {sorted(TOPOLOGIES)} when present")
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
    minimum_sessions = 2 if mode == "ORCH" else 1
    sessions = plan.get("sessions")
    if not isinstance(sessions, list) or len(sessions) < minimum_sessions:
        errors.append(f"{PLAN_REL}: sessions must be a list with at least {minimum_sessions} entries for {mode}")
        return plan, errors

    registry: dict | None = None
    needs_registry = mode == "MESH" or any(
        isinstance(item, dict) and item.get("kind") in {"subsystem", "module", "content"}
        for item in sessions
    )
    if needs_registry:
        registry, registry_errors = validate_registry_at(ROOT)
        errors.extend(registry_errors)
    if mode == "MESH":
        main = plan.get("main")
        if not isinstance(main, dict):
            errors.append(f"{PLAN_REL}: MESH plan requires a main object matching {REGISTRY_REL}")
        else:
            if not isinstance(main.get("id"), str) or not main["id"].strip():
                errors.append(f"{PLAN_REL}: main.id must be non-empty")
            if registry and isinstance(registry.get("main"), dict):
                for field in ("entry", "index"):
                    if clean_rel(main.get(field)) != clean_rel(registry["main"].get(field)):
                        errors.append(
                            f"{PLAN_REL}: main.{field} must match {REGISTRY_REL} main.{field} ({registry['main'].get(field)})"
                        )

    clean_sessions: list[dict] = []
    ids: list[str] = []
    registry_subsystems = {
        item["id"]: item
        for item in (registry or {}).get("subsystems", [])
        if isinstance(item, dict) and isinstance(item.get("id"), str)
    }
    registry_skills = {
        clean_rel(item.get("path"))
        for item in (registry or {}).get("skills", [])
        if isinstance(item, dict) and clean_rel(item.get("path"))
    }
    plan_main_id = plan.get("main", {}).get("id") if isinstance(plan.get("main"), dict) else None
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
        if mode == "MESH" and sid == plan_main_id:
            errors.append(f"session {sid}: session id collides with main.id; the main session is not a delegated session")
        if raw.get("kind") not in KINDS:
            errors.append(f"session {sid}: kind must be one of {sorted(KINDS)}")
        if not isinstance(raw.get("title"), str) or not raw["title"].strip():
            errors.append(f"session {sid}: title must be non-empty")
        session, path_errors = normalize_session_paths(raw)
        errors.extend(path_errors)
        assert session is not None
        base = session_base(run_dir, session).resolve()
        for field in ("inputs", "outputs", "write_scope"):
            for item in session.get(field, []):
                target = session_abs(run_dir, session, item)
                if not path_within(target, base):
                    errors.append(
                        f"session {sid}: {field} path {item!r} escapes its base directory (symlink or root escape)"
                    )
        kind = raw.get("kind")
        if kind in {"subsystem", "module", "content"}:
            system = raw.get("system")
            entry = clean_rel(raw.get("entry"))
            if kind == "subsystem":
                if not isinstance(system, str) or system not in registry_subsystems:
                    errors.append(
                        f"session {sid}: subsystem session requires system = a declared {REGISTRY_REL} subsystem id"
                    )
                if entry is None:
                    errors.append(f"session {sid}: subsystem session requires a safe entry path")
                elif not path_within(ROOT / entry, ROOT):
                    errors.append(f"session {sid}: entry escapes the system root: {entry}")
                elif not (ROOT / entry).is_file():
                    errors.append(f"session {sid}: entry does not exist: {entry}")
                elif isinstance(system, str) and system in registry_subsystems:
                    expected = clean_rel(registry_subsystems[system].get("entry"))
                    if expected != entry:
                        errors.append(
                            f"session {sid}: entry {entry!r} does not match registered subsystem {system!r} entry {expected!r}"
                        )
            else:
                if entry is None:
                    errors.append(f"session {sid}: {kind} session requires a safe entry path")
                elif not path_within(ROOT / entry, ROOT):
                    errors.append(f"session {sid}: entry escapes the system root: {entry}")
                elif not (ROOT / entry).is_file():
                    errors.append(f"session {sid}: entry does not exist: {entry}")
                if system is not None and system != "main" and system not in registry_subsystems:
                    errors.append(f"session {sid}: system {system!r} is not 'main' or a declared subsystem")
            raw_skills = raw.get("skills")
            if raw_skills is not None:
                if not isinstance(raw_skills, list) or not all(
                    isinstance(item, str) and item.strip() for item in raw_skills
                ):
                    errors.append(f"session {sid}: skills must be a list of skill paths")
                else:
                    for skill in raw_skills:
                        skill_rel = clean_rel(skill)
                        if skill_rel is None:
                            errors.append(f"session {sid}: unsafe skill path {skill!r}")
                            continue
                        if registry is not None and skill_rel not in registry_skills:
                            errors.append(
                                f"session {sid}: skill {skill_rel} is not registered in {REGISTRY_REL} skills"
                            )
                        if not path_within(ROOT / skill_rel, ROOT):
                            errors.append(f"session {sid}: skill escapes the system root: {skill_rel}")
                            continue
                        errors.extend(validate_skill_file(ROOT / skill_rel))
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
            if is_protected_abs(run_dir, session_abs(run_dir, session, scope)):
                errors.append(f"session {sid}: write_scope may not touch protected path {scope}")
        for output in session.get("outputs", []):
            if is_protected_abs(run_dir, session_abs(run_dir, session, output)):
                errors.append(f"session {sid}: outputs may not touch protected path {output}")
            if not any(is_within(output, scope) for scope in session.get("write_scope", [])):
                errors.append(f"session {sid}: output {output} is outside declared write_scope")
        for item in session.get("inputs", []):
            orchestration_dir = (run_dir / "orchestration").resolve()
            if path_within(session_abs(run_dir, session, item), orchestration_dir):
                # Reading the plan/state is not a work input; avoid feedback loops.
                errors.append(f"session {sid}: inputs may not include orchestration control file {item}")
        if session.get("brief"):
            mesh_session = mode == "MESH" or kind in {"subsystem", "module", "content"}
            validate_brief(
                run_dir,
                sid,
                session["brief"],
                errors,
                mesh=mesh_session,
                entry=clean_rel(raw.get("entry")),
                skills=[clean_rel(item) or item for item in raw.get("skills") or []]
                if isinstance(raw.get("skills"), list)
                else [],
            )
        clean_sessions.append(session)

    if len(clean_sessions) != len(sessions):
        return plan, errors
    plan["sessions"] = clean_sessions

    closure = dependency_closure(clean_sessions, errors)
    by_id = {s["id"]: s for s in clean_sessions}
    work_ids = [s["id"] for s in clean_sessions if s.get("kind") in WORK_KINDS]
    verify_ids = [s["id"] for s in clean_sessions if s.get("kind") == "verify"]

    if mode == "ORCH":
        if len(work_ids) < 2:
            errors.append(
                "ORCH plan requires at least 2 kind=work sessions (parallel/serial work packages)"
            )
        if not verify_ids:
            errors.append("ORCH plan requires at least 1 kind=verify session with a fresh context")
    elif not work_ids:
        errors.append("MESH plan requires at least 1 subsystem/module/content/work session")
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
                    a_abs = session_abs(run_dir, by_id[vid], a)
                    for b in other.get("write_scope", []):
                        if path_overlaps(a_abs, session_abs(run_dir, other, b)):
                            errors.append(
                                f"verify session {vid}: write_scope {a} overlaps non-verify session {other['id']} scope {b}"
                            )

    if mode == "ORCH" and len(work_ids) >= 2:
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
                a_abs = session_abs(run_dir, a, a_scope)
                for b_scope in b.get("write_scope", []):
                    if path_overlaps(a_abs, session_abs(run_dir, b, b_scope)):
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
        "mode": plan.get("mode"),
        "launch": plan.get("launch", "auto"),
        "created_at": now(),
        "updated_at": now(),
        "total_attempts": 0,
        "sessions": sessions,
        "history": [],
    }


def load_state(
    run_dir: Path, plan: dict, errors: list[str], allow_plan_superset: bool = False
) -> dict | None:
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
    if state.get("mode") and state["mode"] != plan.get("mode"):
        errors.append(
            f"{STATE_REL}: mode {state['mode']!r} does not match plan mode {plan.get('mode')!r}; "
            "do not switch ORCH/MESH by editing plan.json after init"
        )
    if state.get("launch") and state["launch"] != plan.get("launch", "auto"):
        errors.append(
            f"{STATE_REL}: launch {state['launch']!r} does not match plan launch {plan.get('launch', 'auto')!r}; "
            "do not switch auto/manual by editing plan.json after init"
        )
    plan_ids = {s["id"] for s in plan["sessions"]}
    state_ids = set(sessions_state)
    ids_match = state_ids <= plan_ids if allow_plan_superset else state_ids == plan_ids
    if not ids_match:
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


def launch_prompt(run_dir: Path, session: dict, auto: bool = False) -> str:
    try:
        run_display = str(run_dir.resolve().relative_to(ROOT))
    except ValueError:
        run_display = str(run_dir.resolve())
    brief = session.get("brief")
    if session_path_base(session) == "root":
        base_note = "（本会话 path_base=root：输入/输出/写范围相对系统根）"
    else:
        base_note = "（本会话 path_base=run：输入/输出/写范围相对运行目录）"
    entry = session.get("entry")
    skills = session.get("skills") or []
    if auto:
        opening = [
            f"# DSH 外部 worker 会话 · {session['id']}",
            "",
            f"你是本次 DSH 顶层会话的 worker，不是主系统或主会话。工作目录：`{ROOT}`。",
        ]
        closing = (
            "本会话由 DSH 新建为顶层会话并记录 session id；不要启动新的 DSH 会话，"
            "不要使用 subagent、subagent_fork、workflow、ralph、connector_subagent 等嵌套 agent 工具（工具层已禁用，调用会被判失败）。"
        )
    else:
        opening = [
            f"# 外部会话启动语 · {session['id']}",
            "",
            f"在 Harness 中**新建一个顶层会话**（不要复用当前会话，也不要用会话内子代理），工作目录设为 `{ROOT}`。",
        ]
        closing = "不得再启动外部会话、子代理或嵌套编排；主会话应改用 DSH 自动启动或检查启动证据。"
    lines = [
        *opening,
        f"运行目录：`{run_display}`；主系统与每个子系统是不同的顶层会话。",
        f"会话类型：`{session.get('kind')}`；依赖会话：{', '.join(session.get('depends_on') or []) or '无'}",
        f"入口：`{entry}`" if entry else "入口：见任务书与系统注册表",
        "若入口是子系统/模块入口，先读入口及其 INDEX 并按它的规则执行；工作区主系统的 AGENTS 不适用于本 worker，本任务书是唯一权威。" if entry else "以任务书为唯一权威，不加载工作区主系统的 AGENTS。",
        f"技能（按需加载，不要预读全部）：{', '.join(f'`{item}`' for item in skills)}" if skills else "技能：无",
        f"第一步：读 `{run_display}/{brief}`，严格按任务书执行。",
        f"路径基准{base_note}；结果 JSON 的 outputs 必须照抄 plan.json 的 outputs 字符串，不要改写成绝对路径。",
        f"只读任务书列出的输入，只写声明的写范围；{closing}",
        f"完成后把结果写到 `{run_display}/orchestration/results/{session['id']}.json`（字段见 `{ROOT}/templates/SESSION_RESULT.json`），并在交付前运行其中的确定性检查（真实命令与退出码写入 checks）。",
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
        target = session_abs(run_dir, session, rel)
        if not path_within(target, session_base(run_dir, session)):
            errors.append(f"session {sid}: declared output escapes its base directory: {rel}")
        elif not target.is_file():
            errors.append(f"session {sid}: declared output does not exist: {rel}")
        elif target.stat().st_size == 0:
            errors.append(f"session {sid}: declared output is empty: {rel}")
        if is_protected_abs(run_dir, target):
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
            evidence_rel = current.get("launch_evidence")
            if evidence_rel is not None:
                safe_evidence = clean_rel(evidence_rel) if isinstance(evidence_rel, str) else None
                if safe_evidence is None or not safe_evidence.startswith(RUNS_DIR + "/"):
                    errors.append(f"{STATE_REL}: {sid} launch_evidence must be a safe path under {RUNS_DIR}/")
                else:
                    evidence_path = (run_dir / safe_evidence).resolve()
                    try:
                        evidence_path.relative_to(run_dir.resolve())
                    except ValueError:
                        errors.append(f"{STATE_REL}: {sid} launch_evidence escapes run_dir: {evidence_rel}")
                    else:
                        if not evidence_path.is_file():
                            errors.append(f"{STATE_REL}: {sid} launch_evidence does not exist: {safe_evidence}")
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
        {
            "ok": True,
            "run_dir": str(run_dir),
            "mode": plan.get("mode"),
            "topology": plan.get("topology"),
            "sessions": len(plan["sessions"]),
        },
        f"init ok: {run_dir} (mode={plan.get('mode')}, sessions={len(plan['sessions'])}, topology={plan.get('topology')})",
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
        prompt = launch_prompt(run_dir, session, auto=(plan.get("launch", "auto") == "auto"))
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
        "mode": plan.get("mode"),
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
    launch_mode = plan.get("launch", "auto")
    evidence_rel: str | None = None
    evidence_data: dict | None = None
    evidence_arg = getattr(args, "launch_evidence", None)
    if evidence_arg:
        evidence_rel = clean_rel(evidence_arg) or ""
        if not evidence_rel:
            errors.append("--launch-evidence must be a safe relative path")
        elif not evidence_rel.startswith(RUNS_DIR + "/"):
            errors.append(f"--launch-evidence must live under {RUNS_DIR}/")
        else:
            evidence_path = (run_dir / evidence_rel).resolve()
            try:
                evidence_path.relative_to(run_dir.resolve())
            except ValueError:
                errors.append("launch evidence path escapes run_dir")
            else:
                if not evidence_path.is_file():
                    errors.append(f"launch evidence does not exist: {evidence_rel}")
                else:
                    evidence_data, evidence_err = read_json(evidence_path)
                    if evidence_err:
                        errors.append(f"launch evidence JSON error: {evidence_err}")
                    elif evidence_data is not None:
                        if evidence_data.get("label") != sid:
                            errors.append(
                                f"launch evidence label {evidence_data.get('label')!r} does not match session {sid!r}"
                            )
                        if evidence_data.get("attempt") != attempts_before + 1:
                            errors.append(
                                f"launch evidence attempt {evidence_data.get('attempt')!r} does not match this attempt {attempts_before + 1}"
                            )
                        if args.status == "done" and evidence_data.get("launch_verified") is not True:
                            errors.append(
                                f"session {sid}: cannot record done without verified top-level launch evidence"
                            )
    elif launch_mode == "auto":
        default_evidence = f"{RUNS_DIR}/{sid}.json"
        if (run_dir / default_evidence).is_file():
            evidence_rel = default_evidence
            evidence_data, evidence_err = read_json(run_dir / default_evidence)
            if evidence_err:
                errors.append(f"launch evidence JSON error: {evidence_err}")
            elif evidence_data is not None:
                if evidence_data.get("label") != sid:
                    errors.append(
                        f"launch evidence label {evidence_data.get('label')!r} does not match session {sid!r}"
                    )
                if evidence_data.get("attempt") != attempts_before + 1:
                    errors.append(
                        f"launch evidence attempt {evidence_data.get('attempt')!r} does not match this attempt {attempts_before + 1}"
                    )
                if args.status == "done" and evidence_data.get("launch_verified") is not True:
                    errors.append(
                        f"session {sid}: cannot record done without verified top-level launch evidence"
                    )
        else:
            errors.append(
                f"session {sid}: plan launch=auto requires launch evidence at {default_evidence}; "
                "use `orchestrate.py run` or explicitly switch the plan to launch=manual"
            )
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
        "launch_evidence": evidence_rel,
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
            "launch_evidence": evidence_rel,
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


def _write_launcher_failure_result(run_dir: Path, sid: str, issues: list[str]) -> str:
    result_rel = f"{RESULTS_DIR}/{sid}.launcher.json"
    result = {
        "session": sid,
        "status": "failed",
        "summary": "launcher recorded a failed attempt; the worker did not produce a valid result",
        "outputs": [],
        "checks": [],
        "issues": issues or ["launch attempt failed"],
        "next": "inspect orchestration/runs/ and retry with a new top-level session within max_attempts",
    }
    write_json(run_dir / result_rel, result)
    return result_rel


def _evidence_usage(run_dir: Path, state: dict) -> tuple[int, float]:
    """Sum tokens and seconds recorded in the current launch evidence files."""
    tokens = 0
    seconds = 0.0
    for current in (state.get("sessions") or {}).values():
        if not isinstance(current, dict):
            continue
        evidence_rel = current.get("launch_evidence")
        if not isinstance(evidence_rel, str) or not evidence_rel:
            continue
        path = run_dir / evidence_rel
        try:
            data = json.loads(read_text(path))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict):
            continue
        usage = data.get("tokens") if isinstance(data.get("tokens"), dict) else {}
        total = usage.get("total")
        if not isinstance(total, int):
            total = sum(value for value in (usage.get("input"), usage.get("output")) if isinstance(value, int))
        tokens += total if isinstance(total, int) else 0
        duration = data.get("duration_seconds")
        if isinstance(duration, (int, float)):
            seconds += float(duration)
    return tokens, seconds


def cmd_run(args: argparse.Namespace) -> int:
    """Launch ready sessions through DSH as real top-level sessions, record and verify them."""
    run_dir = Path(args.run_dir).expanduser().resolve()
    runner = Path(__file__).with_name("dsh_session.py")
    if not runner.is_file():
        return emit(args, {"ok": False, "errors": [f"checks/dsh_session.py is missing at {runner}"]}, "FAIL: checks/dsh_session.py is missing")
    if args.max_rounds < 1:
        return emit(args, {"ok": False, "errors": ["--max-rounds must be a positive integer"]}, "FAIL: --max-rounds must be positive")
    events: list[str] = []
    rounds_run = 0
    for round_no in range(1, args.max_rounds + 1):
        rounds_run = round_no
        errors: list[str] = []
        plan, plan_errors = validate_plan(run_dir)
        errors.extend(plan_errors)
        if plan is None or errors:
            return emit(args, {"ok": False, "errors": errors}, "FAIL:\n" + "\n".join(f"  - {e}" for e in errors))
        assert plan is not None
        state = load_state(run_dir, plan, errors)
        if state is None or errors:
            return emit(args, {"ok": False, "errors": errors}, "FAIL:\n" + "\n".join(f"  - {e}" for e in errors))
        if plan.get("launch", "auto") != "auto":
            return emit(
                args,
                {"ok": False, "errors": ["plan.launch is manual; use `next` + a user-opened top-level session + `record`, or change launch=auto deliberately"]},
                "FAIL: plan.launch is manual; `run` only drives launch=auto plans",
            )
        ready = ready_sessions(plan, state)
        if not ready:
            if all_done(plan, state):
                break
            # No ready work can complete: pending sessions are waiting on blocked/failed deps or hit max_attempts.
            events.append(f"round {round_no}: no ready sessions; remaining sessions are blocked/waiting")
            break
        remaining = int(plan["budget"].get("max_sessions", 0)) - int(state.get("total_attempts") or 0)
        if remaining <= 0:
            events.append(f"round {round_no}: run attempt budget exhausted (max_sessions={plan['budget'].get('max_sessions')})")
            break
        if len(ready) > remaining:
            ready = ready[:remaining]
        used_tokens, used_seconds = _evidence_usage(run_dir, state)
        budget = plan.get("budget", {}) if isinstance(plan.get("budget"), dict) else {}
        if isinstance(budget.get("max_total_tokens"), int) and used_tokens >= budget["max_total_tokens"]:
            events.append(f"round {round_no}: run token budget exhausted ({used_tokens} >= {budget['max_total_tokens']})")
            break
        if isinstance(budget.get("max_total_seconds"), int) and used_seconds >= budget["max_total_seconds"]:
            events.append(f"round {round_no}: run time budget exhausted ({used_seconds:.1f}s >= {budget['max_total_seconds']}s)")
            break
        launches: list[dict] = []
        for session in ready:
            sid = session["id"]
            prompt = launch_prompt(run_dir, session, auto=True)
            launch_rel = f"{LAUNCH_DIR}/{sid}.md"
            (run_dir / launch_rel).parent.mkdir(parents=True, exist_ok=True)
            (run_dir / launch_rel).write_text(prompt, encoding="utf-8")
            evidence_rel = f"{RUNS_DIR}/{sid}.json"
            (run_dir / evidence_rel).unlink(missing_ok=True)
            (run_dir / f"{RESULTS_DIR}/{sid}.json").unlink(missing_ok=True)
            (run_dir / f"{RESULTS_DIR}/{sid}.launcher.json").unlink(missing_ok=True)
            attempt = (state["sessions"].get(sid) or {}).get("attempts", 0) + 1
            budget = session.get("budget", {})
            command = [
                sys.executable,
                str(runner),
                "launch",
                "--prompt-file",
                str(run_dir / launch_rel),
                "--cwd",
                str(ROOT),
                "--evidence",
                str(run_dir / evidence_rel),
                "--label",
                sid,
                "--attempt",
                str(attempt),
                "--profile",
                args.profile,
                "--provider",
                args.provider,
                "--max-tokens",
                str(budget.get("max_tokens")),
                "--max-tool-calls",
                str(budget.get("max_tool_calls")),
                "--max-seconds",
                str(budget.get("max_seconds")),
                "--json",
            ]
            launches.append(
                {"session": session, "evidence_rel": evidence_rel, "command": command, "budget": budget, "attempt": attempt}
            )
        # Launch all ready sessions concurrently. Dependencies already gate the ready set;
        # validation guarantees concurrent write scopes do not overlap.
        def _launch(item: dict) -> dict:
            timeout = int(item["budget"].get("max_seconds", 60)) + 180
            try:
                proc = subprocess.run(
                    item["command"],
                    cwd=str(ROOT),
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                )
                return {
                    "session": item["session"],
                    "evidence_rel": item["evidence_rel"],
                    "attempt": item.get("attempt", 1),
                    "exit_code": proc.returncode,
                    "stdout_tail": (proc.stdout or "")[-500:],
                    "stderr_tail": (proc.stderr or "")[-500:],
                }
            except (OSError, subprocess.TimeoutExpired) as exc:
                return {
                    "session": item["session"],
                    "evidence_rel": item["evidence_rel"],
                    "attempt": item.get("attempt", 1),
                    "exit_code": None,
                    "stdout_tail": "",
                    "stderr_tail": str(exc),
                }

        with concurrent.futures.ThreadPoolExecutor(max_workers=len(launches)) as pool:
            futures = [pool.submit(_launch, item) for item in launches]
            launch_payloads = [future.result() for future in futures]
        recorded = False
        for item in launch_payloads:
            session = item["session"]
            sid = session["id"]
            evidence_rel = item["evidence_rel"]
            evidence_path = run_dir / evidence_rel
            if not evidence_path.is_file():
                write_json(
                    evidence_path,
                    {
                        "schema": 1,
                        "label": sid,
                        "attempt": item.get("attempt", 1),
                        "cwd": str(ROOT),
                        "session_id": None,
                        "raw_log": None,
                        "launch_verified": False,
                        "violations": ["launch runner produced no evidence file" + (f": {item.get('stderr_tail')}" if item.get("stderr_tail") else "")],
                        "header": {"found": False, "verified": False, "errors": ["launch did not start"]},
                    },
                )
            evidence, evidence_err = (read_json(evidence_path) if evidence_path.is_file() else (None, "evidence file missing"))
            runner_ok = bool(isinstance(evidence, dict) and evidence.get("launch_verified") is True)
            result_rel = f"{RESULTS_DIR}/{sid}.json"
            result_path = run_dir / result_rel
            worker_status = None
            worker_result_error: str | None = None
            if runner_ok and result_path.is_file():
                worker_result, worker_result_error = read_json(result_path)
                if worker_result is not None:
                    raw_status = worker_result.get("status")
                    worker_status = raw_status if raw_status in {"done", "failed", "blocked"} else "failed"
            if not runner_ok:
                reasons: list[str] = []
                if isinstance(evidence, dict):
                    for violation in evidence.get("violations") or []:
                        reasons.append(str(violation))
                    if not reasons and evidence.get("launch_error"):
                        reasons.append(str(evidence["launch_error"]))
                if not reasons:
                    reasons.append(str(evidence_err or item.get("stderr_tail") or "launch not verified"))
                issues = ["launch not verified: " + "; ".join(reasons[:6])]
                failure_rel = _write_launcher_failure_result(run_dir, sid, issues)
                record_status, record_rel = "failed", failure_rel
                events.append(f"{sid}: launch failed ({'; '.join(reasons[:2])}); recorded failed")
            elif worker_status is None:
                issues = [
                    "worker finished but wrote no valid result JSON"
                    + (f": {worker_result_error}" if worker_result_error else "")
                ]
                failure_rel = _write_launcher_failure_result(run_dir, sid, issues)
                record_status, record_rel = "failed", failure_rel
                events.append(f"{sid}: worker result missing/invalid; recorded failed")
            else:
                record_status, record_rel = worker_status, result_rel
                events.append(f"{sid}: DSH session {evidence.get('session_id')} verified; worker status={worker_status}")
            record_command = [
                sys.executable,
                str(Path(__file__).resolve()),
                "--root",
                str(ROOT),
                "record",
                str(run_dir),
                "--session",
                sid,
                "--status",
                record_status,
                "--result",
                record_rel,
                "--launch-evidence",
                evidence_rel,
            ]
            record_proc = subprocess.run(record_command, capture_output=True, text=True, timeout=120)
            if record_proc.returncode != 0:
                # A worker's "done" result can still violate the plan contract (missing
                # declared output, missing check, etc.). Record an honest failed attempt
                # with the launcher failure result so the run can retry instead of looping
                # on the same invalid result forever.
                issues = ["result rejected by controller: " + ((record_proc.stdout or record_proc.stderr or "").strip()[-500:])]
                failure_rel = _write_launcher_failure_result(run_dir, sid, issues)
                retry_command = [
                    sys.executable,
                    str(Path(__file__).resolve()),
                    "--root",
                    str(ROOT),
                    "record",
                    str(run_dir),
                    "--session",
                    sid,
                    "--status",
                    "failed",
                    "--result",
                    failure_rel,
                    "--launch-evidence",
                    evidence_rel,
                ]
                retry_proc = subprocess.run(retry_command, capture_output=True, text=True, timeout=120)
                if retry_proc.returncode == 0:
                    recorded = True
                    events.append(f"{sid}: result rejected; recorded failed attempt for retry")
                else:
                    events.append(f"{sid}: record failed: {((retry_proc.stdout or retry_proc.stderr or '').strip()[-300:])}")
            else:
                recorded = True
        if not recorded:
            events.append(f"round {round_no}: no session recorded; stopping to avoid an unbounded loop")
            break
    after_errors: list[str] = []
    plan, plan_errors = validate_plan(run_dir)
    after_errors.extend(plan_errors)
    check_payload: dict = {}
    if plan is not None and not after_errors:
        check_proc = subprocess.run(
            [
                sys.executable,
                str(Path(__file__).resolve()),
                "--root",
                str(ROOT),
                "check",
                str(run_dir),
                "--complete",
                "--json",
            ],
            capture_output=True,
            text=True,
            timeout=180,
        )
        try:
            check_payload = json.loads(check_proc.stdout)
        except (json.JSONDecodeError, TypeError):
            check_payload = {
                "ok": False,
                "errors": [((check_proc.stdout or check_proc.stderr or "").strip()[-500:])],
            }
        if check_proc.returncode != 0 and check_payload.get("ok") is not False:
            check_payload["ok"] = False
            check_payload.setdefault("errors", []).append(f"check exited {check_proc.returncode}")
    payload = {
        "ok": bool(check_payload.get("ok")),
        "run_dir": str(run_dir),
        "mode": plan.get("mode") if plan else None,
        "launch": "auto",
        "rounds": rounds_run,
        "events": events,
        "check": check_payload,
        "errors": after_errors + (check_payload.get("errors") or []),
    }
    if payload["ok"]:
        human = f"run complete: {len(check_payload.get('sessions') or [])} session(s) done and verified\n" + "\n".join(
            f"  - {entry}" for entry in events
        )
    else:
        human = "run incomplete:\n" + "\n".join(f"  - {entry}" for entry in events)
    return emit(args, payload, human)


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
    launch_mode = plan.get("launch", "auto")
    launch_verified_sessions: list[str] = []
    plan_by_id = {session["id"]: session for session in plan["sessions"]}
    total_tokens = 0
    total_seconds = 0.0
    if state is not None and args.complete and launch_mode == "auto":
        verifier = Path(__file__).with_name("dsh_session.py")
        for sid, current in state["sessions"].items():
            if not isinstance(current, dict) or current.get("status") != "done":
                continue
            evidence_rel = current.get("launch_evidence")
            if not isinstance(evidence_rel, str) or not evidence_rel:
                errors.append(
                    f"session {sid}: plan launch=auto requires launch evidence; "
                    "record it with `orchestrate.py run` or switch the plan to launch=manual explicitly"
                )
                continue
            evidence_path = (run_dir / evidence_rel).resolve()
            try:
                evidence_data = json.loads(read_text(evidence_path))
            except (OSError, json.JSONDecodeError):
                evidence_data = None
            if isinstance(evidence_data, dict):
                usage = evidence_data.get("tokens") if isinstance(evidence_data.get("tokens"), dict) else {}
                total = usage.get("total")
                if not isinstance(total, int):
                    total = sum(
                        value for value in (usage.get("input"), usage.get("output")) if isinstance(value, int)
                    )
                total_tokens += total if isinstance(total, int) else 0
                duration = evidence_data.get("duration_seconds")
                if isinstance(duration, (int, float)):
                    total_seconds += float(duration)
            if not verifier.is_file():
                errors.append(f"checks/dsh_session.py is missing; cannot verify launch evidence for {sid}")
                continue
            session_budget = plan_by_id.get(sid, {}).get("budget", {})
            verify_command = [
                sys.executable,
                str(verifier),
                "verify",
                "--evidence",
                str(evidence_path),
                "--json",
                "--expect-label",
                sid,
                "--expect-attempt",
                str(current.get("attempts")),
                "--expect-max-tokens",
                str(session_budget.get("max_tokens")),
                "--expect-max-tool-calls",
                str(session_budget.get("max_tool_calls")),
                "--expect-max-seconds",
                str(session_budget.get("max_seconds")),
            ]
            try:
                check_proc = subprocess.run(
                    verify_command,
                    capture_output=True,
                    text=True,
                    timeout=120,
                )
            except (OSError, subprocess.TimeoutExpired) as exc:
                errors.append(f"session {sid}: could not verify launch evidence: {exc}")
                continue
            payload_launch = None
            try:
                payload_launch = json.loads(check_proc.stdout)
            except (json.JSONDecodeError, TypeError):
                payload_launch = None
            if check_proc.returncode == 0 and isinstance(payload_launch, dict) and payload_launch.get("ok"):
                launch_verified_sessions.append(sid)
            else:
                details = []
                if isinstance(payload_launch, dict):
                    details = [str(item) for item in payload_launch.get("errors") or []]
                if not details:
                    details = [((check_proc.stdout or "") + " " + (check_proc.stderr or "")).strip()[-300:]]
                for item in details:
                    errors.append(f"session {sid}: launch evidence verification failed: {item}")
    if state is not None and args.complete:
        budget = plan.get("budget", {}) if isinstance(plan.get("budget"), dict) else {}
        max_total_tokens = budget.get("max_total_tokens")
        if isinstance(max_total_tokens, int) and total_tokens > max_total_tokens:
            errors.append(f"run token budget exceeded: {total_tokens} > max_total_tokens={max_total_tokens}")
        max_total_seconds = budget.get("max_total_seconds")
        if isinstance(max_total_seconds, int) and total_seconds > max_total_seconds:
            errors.append(f"run time budget exceeded: {total_seconds:.1f}s > max_total_seconds={max_total_seconds}")
    complete = bool(state and all_done(plan, state) and args.complete and not errors)
    payload = {
        "ok": not errors,
        "run_dir": str(run_dir),
        "mode": plan.get("mode"),
        "topology": plan.get("topology"),
        "complete": complete,
        "launch": launch_mode,
        "launch_verified_sessions": launch_verified_sessions,
        "launch_verification": "verified" if launch_mode == "auto" and complete else "manual-unverified" if launch_mode == "manual" else "pending",
        "total_tokens": total_tokens,
        "total_seconds": round(total_seconds, 3),
        "sessions": [session["id"] for session in plan["sessions"]],
        "ready": [s["id"] for s in ready_sessions(plan, state)] if state else [],
        "errors": errors,
    }
    if errors:
        human = "FAIL:\n" + "\n".join(f"  - {e}" for e in errors)
    elif complete:
        human = f"PASS: all {len(plan['sessions'])} sessions done and verified"
        if launch_mode == "manual":
            human += " (launch=manual: session isolation is explicitly unverified)"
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
        "mode": plan.get("mode"),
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


def cmd_sync(args: argparse.Namespace) -> int:
    """Add newly appended plan sessions to state; never drop existing sessions."""
    run_dir = Path(args.run_dir).expanduser().resolve()
    errors: list[str] = []
    plan, plan_errors = validate_plan(run_dir)
    errors.extend(plan_errors)
    if plan is None or errors:
        return emit(args, {"ok": False, "errors": errors}, "FAIL:\n" + "\n".join(f"  - {e}" for e in errors))
    assert plan is not None
    state = load_state(run_dir, plan, errors, allow_plan_superset=True)
    if state is None or errors:
        return emit(args, {"ok": False, "errors": errors}, "FAIL:\n" + "\n".join(f"  - {e}" for e in errors))
    plan_ids = {session["id"] for session in plan["sessions"]}
    existing = set(state["sessions"])
    added = sorted(plan_ids - existing)
    for sid in added:
        state["sessions"][sid] = {"status": "pending", "attempts": 0, "result": None}
    errors.extend(validate_state(run_dir, plan, state, False))
    if errors:
        return emit(args, {"ok": False, "errors": errors}, "FAIL:\n" + "\n".join(f"  - {e}" for e in errors))
    state["updated_at"] = now()
    state.setdefault("history", []).append(
        {"at": now(), "event": "sync", "added_sessions": added, "session_count": len(plan_ids)}
    )
    write_json(run_dir / STATE_REL, state)
    return emit(
        args,
        {"ok": True, "run_dir": str(run_dir), "added_sessions": added, "sessions": len(plan_ids)},
        f"sync ok: added {len(added)} session(s)" + (f" ({', '.join(added)})" if added else ""),
    )


def cmd_registry(args: argparse.Namespace) -> int:
    registry, errors = validate_registry_at(ROOT)
    payload = {
        "ok": not errors,
        "root": str(ROOT),
        "registry": str(ROOT / REGISTRY_REL),
        "subsystems": [item.get("id") for item in (registry or {}).get("subsystems", []) if isinstance(item, dict)],
        "skills": [item.get("id") for item in (registry or {}).get("skills", []) if isinstance(item, dict)],
        "errors": errors,
    }
    if errors:
        human = "FAIL:\n" + "\n".join(f"  - {e}" for e in errors)
    else:
        human = f"PASS: registry ok ({len(payload['subsystems'])} subsystem(s), {len(payload['skills'])} skill(s))"
    return emit(args, payload, human)


SESSION_MESH_BLOCK = """
<!-- SESSION-MESH:BEGIN -->
## 会话网格（子系统分会话）

本系统遵循 `mesh/PROTOCOL.md`：主系统与每个子系统使用不同的顶层会话；会话按子系统、模块、内容或阶段组织，固定流程按需加载技能 `skills/session-mesh/SKILL.md`。
系统注册表：`system/registry.json`（`python checks/orchestrate.py registry`）；运行命令：`python checks/orchestrate.py init <run_dir>` → `run`（DSH 新顶层会话）或 `next`/`record` 手动 → `check --complete`；自动启动诊断：`python checks/dsh_session.py doctor`。
主会话只读子系统交接产物，不内联子系统步骤，不使用会话内子代理冒充外部会话；任务书与结果由 `checks/orchestrate.py` 校验。
<!-- SESSION-MESH:END -->
"""


def _wire_mesh_block(path: Path, block: str, errors: list[str]) -> None:
    text = read_text(path)
    if "<!-- SESSION-MESH:BEGIN -->" in text and "<!-- SESSION-MESH:END -->" in text:
        new_text = re.sub(
            r"(?s)<!-- SESSION-MESH:BEGIN -->.*?<!-- SESSION-MESH:END -->\s*",
            block.strip() + "\n",
            text,
            count=1,
        )
    else:
        new_text = text.rstrip() + "\n" + block.lstrip()
    try:
        path.write_text(new_text, encoding="utf-8")
    except OSError as exc:
        errors.append(f"could not wire {path}: {exc}")


def cmd_scaffold(args: argparse.Namespace) -> int:
    """Copy the portable session mesh into another system root."""
    target = Path(args.target_root).expanduser().resolve()
    errors: list[str] = []
    name = (args.name or "").strip()
    if not name:
        errors.append("--name must be non-empty")
    if not target.is_dir():
        errors.append(f"target is not a directory: {target}")
        return emit(args, {"ok": False, "errors": errors}, "FAIL:\n" + "\n".join(f"  - {e}" for e in errors))
    if target == ROOT.resolve():
        errors.append("target must be a different system root, not the source system")
    entry_rel = clean_rel(args.entry)
    index_rel = clean_rel(args.index)
    for label, rel in (("entry", entry_rel), ("index", index_rel)):
        if rel is None:
            errors.append(f"--{label} must be a safe relative path")
        elif not (target / rel).is_file():
            errors.append(f"target {label} file does not exist: {rel}")
    copies = [
        "mesh/PROTOCOL.md",
        "checks/orchestrate.py",
        "checks/dsh_session.py",
        "config/dsh/opencode-go.headless.patch.yml",
        "config/dsh/worker.overlay.yml",
        "templates/SESSION_PLAN.json",
        "templates/SESSION.md",
        "templates/SESSION_RESULT.json",
        "templates/SYSTEM_REGISTRY.json",
        "templates/SKILL.md",
        "templates/ORCH_PLAN.json",
        "skills/session-mesh/SKILL.md",
    ]
    for rel in copies:
        if not (ROOT / rel).is_file():
            errors.append(f"source file missing: {rel}")
    registry_target = target / REGISTRY_REL
    if registry_target.exists() and not args.force:
        errors.append(f"target already has {REGISTRY_REL}; use --force to overwrite")
    normalized_copies: list[tuple[str, Path]] = []
    for rel in copies:
        src = ROOT / rel
        dst = target / rel
        if dst.exists() and not args.force:
            try:
                same = dst.is_file() and read_text(dst) == read_text(src)
            except OSError:
                same = False
            if not same:
                errors.append(f"target file exists and differs: {rel}; use --force to overwrite")
                continue
        normalized_copies.append((rel, dst))
    if errors:
        return emit(args, {"ok": False, "errors": errors}, "FAIL:\n" + "\n".join(f"  - {e}" for e in errors))
    assert entry_rel is not None and index_rel is not None
    added: list[str] = []
    for rel, dst in normalized_copies:
        src = ROOT / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        added.append(rel)
    registry = {
        "schema": 1,
        "name": name,
        "main": {"id": "main", "entry": entry_rel, "index": index_rel},
        "subsystems": [],
        "skills": [{"id": "session-mesh", "path": "skills/session-mesh/SKILL.md"}],
        "policy": POLICY_DEFAULT,
    }
    write_json(registry_target, registry)
    added.append(REGISTRY_REL)
    if args.wire:
        _wire_mesh_block(target / entry_rel, SESSION_MESH_BLOCK, errors)
        _wire_mesh_block(target / index_rel, SESSION_MESH_BLOCK, errors)
        added.append(f"wire:{entry_rel},{index_rel}")
    _, registry_errors = validate_registry_at(target)
    errors.extend(registry_errors)
    payload = {
        "ok": not errors,
        "target": str(target),
        "added": added,
        "wired": bool(args.wire),
        "errors": errors,
    }
    if errors:
        human = "FAIL:\n" + "\n".join(f"  - {e}" for e in errors)
    else:
        human = f"scaffold ok: {target} ({len(added)} artifacts; registry valid)"
    return emit(args, payload, human)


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
        "launch": "manual",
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

        def run(
            *cli: str, expect: int = 0, root: Path | None = None, env: dict | None = None
        ) -> subprocess.CompletedProcess:
            command = [sys.executable, str(here)]
            if root is not None:
                command += ["--root", str(root)]
            command += list(cli)
            proc = subprocess.run(command, capture_output=True, text=True, timeout=60, env=env)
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

        def make_mesh_root(name: str) -> Path:
            root = base / name
            (root / "system").mkdir(parents=True)
            (root / "sub" / "output").mkdir(parents=True)
            (root / "skills" / "session-mesh").mkdir(parents=True)
            (root / "AGENTS.md").write_text("# main\n\nSession mesh fixture.\n", encoding="utf-8")
            (root / "INDEX.md").write_text("# index\n\nSession mesh fixture.\n", encoding="utf-8")
            (root / "sub" / "AGENTS.md").write_text("# sub\n\nSubsystem fixture.\n", encoding="utf-8")
            (root / "sub" / "INDEX.md").write_text("# sub index\n", encoding="utf-8")
            (root / "skills" / "session-mesh" / "SKILL.md").write_text(
                "---\nname: session-mesh\ndescription: fixture skill for session mesh selftest\n---\n\n# fixture skill\n",
                encoding="utf-8",
            )
            (root / REGISTRY_REL).write_text(
                json.dumps(
                    {
                        "schema": 1,
                        "name": "mesh-fixture",
                        "main": {"id": "main", "entry": "AGENTS.md", "index": "INDEX.md"},
                        "subsystems": [
                            {
                                "id": "sub",
                                "entry": "sub/AGENTS.md",
                                "index": "sub/INDEX.md",
                                "trigger": "fixture trigger",
                            }
                        ],
                        "skills": [{"id": "session-mesh", "path": "skills/session-mesh/SKILL.md"}],
                        "policy": POLICY_DEFAULT,
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
            return root

        def mesh_brief(sid: str, entry: str, skills: str = "skills/session-mesh/SKILL.md") -> str:
            return (
                f"# 任务书 {sid}\n\n## 目标\n完成 {sid} 的有界工作。\n\n"
                f"## 入口与技能\n入口：{entry}\n技能：{skills}\n\n"
                "## 输入\nAGENTS.md\n\n## 输出\n见计划。\n\n## 写范围\n见计划。\n\n"
                "## 验收与证据\n运行确定性检查并记录命令与退出码。\n\n"
                "## 上下文与预算\n只读任务书列出的输入与技能；不启动嵌套会话或子代理。\n\n"
                "## 停机\n预算用尽或缺少输入即停，写清原因与下一步。\n"
            )

        def write_mesh_plan(root: Path, run_dir: Path, sessions: list[dict], launch: str = "manual") -> None:
            plan = {
                "schema": 1,
                "mode": "MESH",
                "launch": launch,
                "slug": run_dir.name,
                "main": {"id": "main", "entry": "AGENTS.md", "index": "INDEX.md"},
                "reason": "fixture: main system and subsystem run in separate sessions",
                "budget": {"max_sessions": 8, "max_total_tokens": 100000, "max_total_seconds": 600},
                "sessions": sessions,
            }
            (run_dir / "orchestration" / "sessions").mkdir(parents=True, exist_ok=True)
            (run_dir / PLAN_REL).write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")

        def mesh_session(
            sid: str,
            kind: str,
            *,
            system: str | None,
            entry: str,
            depends_on: list[str] | None = None,
            path_base: str | None = None,
            outputs: list[str],
            write_scope: list[str],
            skills: list[str] | None = None,
        ) -> dict:
            session = {
                "id": sid,
                "kind": kind,
                "title": f"fixture {sid}",
                "depends_on": depends_on or [],
                "brief": f"orchestration/sessions/{sid}.md",
                "inputs": ["AGENTS.md"],
                "outputs": outputs,
                "write_scope": write_scope,
                "acceptance": ["T1"],
                "budget": {
                    "max_attempts": 2,
                    "max_tokens": 1000,
                    "max_tool_calls": 5,
                    "max_seconds": 60,
                },
            }
            if system is not None:
                session["system"] = system
            if entry:
                session["entry"] = entry
            if path_base:
                session["path_base"] = path_base
            if skills:
                session["skills"] = skills
            return session

        def write_mesh_result(run_dir: Path, session: dict, root: Path) -> None:
            outputs = []
            for rel in session["outputs"]:
                target = (root / rel) if session.get("path_base") == "root" else (run_dir / rel)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(f"# {session['id']} output\n\nfixture content\n", encoding="utf-8")
                outputs.append(rel)
            result = {
                "session": session["id"],
                "status": "done",
                "summary": f"{session['id']} done",
                "outputs": outputs,
                "checks": [{"command": "python -c \"print('ok')\"", "exit_code": 0, "evidence": "ok"}],
                "issues": [],
                "next": "",
            }
            path = run_dir / "orchestration" / "results" / f"{session['id']}.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

        fake_dsh = base / "fake_dsh_auto.py"
        fake_dsh.write_text(
            r'''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path

sys.stdin.read()
sid = "session-fake-auto1"
home = Path(os.environ["DSH_HOME"])
session_dir = home / "sessions" / "--fake--" / sid
session_dir.mkdir(parents=True, exist_ok=True)
header = {
    "type": "session", "version": 4, "id": sid, "createdAt": 0,
    "cwd": os.getcwd(), "isSeeded": False, "delegationDepth": 0,
}
(session_dir / "session.v4.jsonl").write_text(json.dumps(header) + "\n", encoding="utf-8")
run_dir = Path(os.environ["FAKE_PF_RUN_DIR"])
session_id = os.environ["FAKE_PF_SESSION"]
out_rel = os.environ.get("FAKE_PF_OUTPUT", "parts/auto-out.md")
out = run_dir / out_rel
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text("# auto output\n\nreal fixture content\n", encoding="utf-8")
result = {
    "session": session_id, "status": "done", "summary": "fake worker finished",
    "outputs": [out_rel],
    "checks": [{"command": "python -c \"print('ok')\"", "exit_code": 0, "evidence": "ok"}],
    "issues": [], "next": "",
}
res = run_dir / "orchestration" / "results" / f"{session_id}.json"
res.parent.mkdir(parents=True, exist_ok=True)
res.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
print(json.dumps({"type": "session", "sessionId": sid, "cwd": os.getcwd()}), flush=True)
print(json.dumps({"type": "status", "phase": "step_end", "turn": 1, "step": 1,
                  "usage": {"inputTokens": 10, "outputTokens": 5, "totalTokens": 15}}), flush=True)
print(json.dumps({"type": "final", "sessionId": sid,
                  "reason": {"kind": "completed"}, "text": "done"}), flush=True)
''',
            encoding="utf-8",
        )
        auto_home = base / "dsh-home"
        auto_home.mkdir()
        auto_env = dict(
            os.environ,
            DSH_HOME=str(auto_home),
            DSH_CLI=f"{sys.executable} {fake_dsh}",
            DSH_HEADLESS_PROVIDER="default",
        )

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

        # MESH: main system and subsystem sessions are separate; root-based
        # subsystem outputs and skills are validated; sync adds sessions later.
        root = make_mesh_root("meshroot")
        mesh_run = root / "foundry-run" / "mesh1"
        mesh_run.mkdir(parents=True)
        (mesh_run / "BRIEF.md").write_text("# BRIEF\n\n## 验收测试\n- T1: outputs exist\n", encoding="utf-8")
        s1 = mesh_session(
            "rw1",
            "subsystem",
            system="sub",
            entry="sub/AGENTS.md",
            path_base="root",
            outputs=["sub/output/result.md"],
            write_scope=["sub/output/"],
            skills=["skills/session-mesh/SKILL.md"],
        )
        write_mesh_plan(root, mesh_run, [s1])
        (mesh_run / s1["brief"]).write_text(mesh_brief("rw1", "sub/AGENTS.md"), encoding="utf-8")
        registry_payload = json.loads(run("registry", "--json", root=root).stdout)
        assert registry_payload["ok"] and "sub" in registry_payload["subsystems"], registry_payload
        init = run("init", str(mesh_run), "--json", root=root)
        assert json.loads(init.stdout)["ok"] and json.loads(init.stdout)["mode"] == "MESH"
        ready = json.loads(run("next", str(mesh_run), "--json", root=root).stdout)
        assert {item["id"] for item in ready["ready"]} == {"rw1"}, ready
        write_mesh_result(mesh_run, s1, root)
        run("record", str(mesh_run), "--session", "rw1", "--status", "done", "--json", root=root)
        before_sync = json.loads(run("check", str(mesh_run), "--complete", "--json", root=root).stdout)
        assert before_sync["ok"] and before_sync["complete"], before_sync
        cases.append("MESH: subsystem session in its own context with root-relative outputs and skill; complete passes")

        s2 = mesh_session(
            "m2",
            "content",
            system="main",
            entry="INDEX.md",
            depends_on=["rw1"],
            outputs=["parts/content.md"],
            write_scope=["parts/"],
            skills=["skills/session-mesh/SKILL.md"],
        )
        write_mesh_plan(root, mesh_run, [s1, s2])
        (mesh_run / s2["brief"]).write_text(mesh_brief("m2", "INDEX.md"), encoding="utf-8")
        synced = json.loads(run("sync", str(mesh_run), "--json", root=root).stdout)
        assert synced["ok"] and synced["added_sessions"] == ["m2"], synced
        ready = json.loads(run("next", str(mesh_run), "--json", root=root).stdout)
        assert {item["id"] for item in ready["ready"]} == {"m2"}, ready
        write_mesh_result(mesh_run, s2, root)
        run("record", str(mesh_run), "--session", "m2", "--status", "done", "--json", root=root)
        complete = json.loads(run("check", str(mesh_run), "--complete", "--json", root=root).stdout)
        assert complete["ok"] and complete["complete"], complete
        cases.append("MESH: sync adds a content session after init; dependency gate and complete check pass")

        # Removing a session from the plan after state exists is rejected.
        write_mesh_plan(root, mesh_run, [s1])
        failed = run("sync", str(mesh_run), "--json", root=root, expect=1)
        assert "session ids do not match plan" in (failed.stdout + failed.stderr), failed.stdout + failed.stderr
        cases.append("MESH: sync refuses to drop an existing session from state")

        # A subsystem entry must match the registry, and skills must be registered.
        root2 = make_mesh_root("meshroot2")
        bad_run = root2 / "foundry-run" / "bad1"
        bad_run.mkdir(parents=True)
        (bad_run / "BRIEF.md").write_text("# BRIEF\n\n## 验收测试\n- T1: outputs exist\n", encoding="utf-8")
        (root2 / "skills" / "unregistered").mkdir(parents=True)
        (root2 / "skills" / "unregistered" / "SKILL.md").write_text(
            "---\nname: unregistered\ndescription: fixture skill not in registry\n---\n\n# fixture\n",
            encoding="utf-8",
        )
        bad_entry = mesh_session(
            "rw1",
            "subsystem",
            system="sub",
            entry="sub/INDEX.md",
            path_base="root",
            outputs=["sub/output/result.md"],
            write_scope=["sub/output/"],
            skills=["skills/unregistered/SKILL.md"],
        )
        write_mesh_plan(root2, bad_run, [bad_entry])
        (bad_run / bad_entry["brief"]).write_text(
            mesh_brief("rw1", "sub/INDEX.md", "skills/unregistered/SKILL.md"), encoding="utf-8"
        )
        failed = run("init", str(bad_run), "--json", root=root2, expect=1)
        text = failed.stdout + failed.stderr
        assert "does not match registered subsystem" in text, text
        assert "not registered" in text, text
        cases.append("MESH: wrong subsystem entry and unregistered skill are rejected")

        # A MESH plan cannot reuse a session id for both main and a delegated session.
        bad_main = mesh_session(
            "main",
            "module",
            system="main",
            entry="INDEX.md",
            outputs=["parts/main.md"],
            write_scope=["parts/"],
        )
        root3 = make_mesh_root("meshroot3")
        main_run = root3 / "foundry-run" / "badmain"
        main_run.mkdir(parents=True)
        (main_run / "BRIEF.md").write_text("# BRIEF\n\n## 验收测试\n- T1: outputs exist\n", encoding="utf-8")
        write_mesh_plan(root3, main_run, [bad_main])
        (main_run / bad_main["brief"]).write_text(mesh_brief("main", "INDEX.md"), encoding="utf-8")
        failed = run("init", str(main_run), "--json", root=root3, expect=1)
        assert "main.id" in (failed.stdout + failed.stderr), failed.stdout + failed.stderr
        cases.append("MESH: delegated session cannot collide with the main session id")

        # Auto launch: orchestrate.py run starts a real (fake in this selftest)
        # DSH headless top-level session, records verified evidence, and completes.
        auto_root = make_mesh_root("meshroot-auto")
        auto_run = auto_root / "foundry-run" / "auto1"
        auto_run.mkdir(parents=True)
        (auto_run / "BRIEF.md").write_text("# BRIEF\n\n## 验收测试\n- T1: auto output exists\n", encoding="utf-8")
        auto_session = mesh_session(
            "m1",
            "module",
            system="main",
            entry="INDEX.md",
            outputs=["parts/auto-out.md"],
            write_scope=["parts/"],
        )
        write_mesh_plan(auto_root, auto_run, [auto_session], launch="auto")
        (auto_run / auto_session["brief"]).write_text(mesh_brief("m1", "INDEX.md"), encoding="utf-8")
        auto_env_case = dict(
            auto_env,
            FAKE_PF_RUN_DIR=str(auto_run),
            FAKE_PF_SESSION="m1",
            FAKE_PF_OUTPUT="parts/auto-out.md",
        )
        run("init", str(auto_run), "--json", root=auto_root, env=auto_env_case)
        auto_payload = json.loads(run("run", str(auto_run), "--json", root=auto_root, env=auto_env_case).stdout)
        assert auto_payload["ok"], auto_payload
        auto_state = json.loads((auto_run / "orchestration/state.json").read_text(encoding="utf-8"))
        assert auto_state["sessions"]["m1"]["status"] == "done", auto_state
        assert auto_state["sessions"]["m1"]["launch_evidence"] == "orchestration/runs/m1.json", auto_state
        auto_evidence = json.loads((auto_run / "orchestration/runs/m1.json").read_text(encoding="utf-8"))
        assert auto_evidence["launch_verified"] is True, auto_evidence
        assert auto_evidence["header"]["delegationDepth"] == 0, auto_evidence
        assert auto_evidence["session_id"] == "session-fake-auto1", auto_evidence
        auto_check = json.loads(
            run("check", str(auto_run), "--complete", "--json", root=auto_root, env=auto_env_case).stdout
        )
        assert auto_check["ok"] and auto_check["launch_verification"] == "verified", auto_check
        cases.append("run: launches a new DSH top-level session via headless JSON, records verified evidence, check passes")

        # An auto plan cannot be recorded done by hand without evidence.
        auto_bad = auto_root / "foundry-run" / "auto2"
        auto_bad.mkdir(parents=True)
        (auto_bad / "BRIEF.md").write_text("# BRIEF\n\n## 验收测试\n- T1: manual evidence missing\n", encoding="utf-8")
        auto_bad_session = mesh_session(
            "m2",
            "content",
            system="main",
            entry="INDEX.md",
            outputs=["parts/manual-out.md"],
            write_scope=["parts/"],
        )
        write_mesh_plan(auto_root, auto_bad, [auto_bad_session], launch="auto")
        (auto_bad / auto_bad_session["brief"]).write_text(mesh_brief("m2", "INDEX.md"), encoding="utf-8")
        run("init", str(auto_bad), "--json", root=auto_root)
        write_mesh_result(auto_bad, auto_bad_session, auto_root)
        failed = run(
            "record",
            str(auto_bad),
            "--session",
            "m2",
            "--status",
            "done",
            "--json",
            root=auto_root,
            expect=1,
        )
        assert "launch evidence" in (failed.stdout + failed.stderr), failed.stdout + failed.stderr
        cases.append("launch=auto: recording done without verified launch evidence is rejected")

        # scaffold copies the same mesh into another system and its checks pass.
        target = base / "inherited-system"
        target.mkdir()
        (target / "AGENTS.md").write_text("# Inherited fixture\n\nEntry.\n", encoding="utf-8")
        (target / "INDEX.md").write_text("# Inherited fixture index\n", encoding="utf-8")
        scaffold = json.loads(run("scaffold", str(target), "--name", "inherited-fixture", "--wire", "--json").stdout)
        assert scaffold["ok"], scaffold
        assert (target / REGISTRY_REL).is_file() and (target / "mesh/PROTOCOL.md").is_file()
        assert (target / "checks/orchestrate.py").is_file()
        assert "SESSION-MESH:BEGIN" in (target / "AGENTS.md").read_text(encoding="utf-8")
        target_registry = subprocess.run(
            [sys.executable, str(target / "checks/orchestrate.py"), "registry", "--json"],
            cwd=str(target),
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert target_registry.returncode == 0, target_registry.stdout + target_registry.stderr
        assert json.loads(target_registry.stdout)["ok"]
        if os.environ.get("PF_ORCH_SELFTEST_CHILD") != "1":
            child_env = dict(os.environ, PF_ORCH_SELFTEST_CHILD="1")
            target_selftest = subprocess.run(
                [sys.executable, str(target / "checks/orchestrate.py"), "selftest"],
                cwd=str(target),
                capture_output=True,
                text=True,
                timeout=120,
                env=child_env,
            )
            assert target_selftest.returncode == 0, target_selftest.stdout + target_selftest.stderr
        (target / REGISTRY_REL).unlink()
        missing = subprocess.run(
            [sys.executable, str(target / "checks/orchestrate.py"), "registry", "--json"],
            cwd=str(target),
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert missing.returncode != 0 and "registry" in (missing.stdout + missing.stderr)
        cases.append("scaffold: copies protocol/controller/templates/skill; wired target registry + selftest pass; missing registry fails")

    print(json.dumps({"ok": True, "cases": cases, "count": len(cases)}, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="emit JSON instead of human-readable text")
    parser = argparse.ArgumentParser(
        description="External multi-session orchestration controller for ORCH and MESH runs.",
        epilog="See mesh/PROTOCOL.md, modules/12-subsystems.md and modules/15-orchestrate.md for protocol and templates.",
    )
    parser.add_argument(
        "--root",
        default=str(B_ROOT),
        help="system root containing system/registry.json and templates/ (default: this script's system root)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("registry", parents=[common], help="validate system/registry.json, subsystem entries and skills")
    p.set_defaults(func=cmd_registry)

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
    p.add_argument("--launch-evidence", help="launch evidence JSON under orchestration/runs/ (required for launch=auto done records)")
    p.set_defaults(func=cmd_record)

    p = sub.add_parser("check", parents=[common], help="validate plan, briefs, state and (with --complete) all results")
    p.add_argument("run_dir")
    p.add_argument("--complete", action="store_true", help="require every session done with validated results")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("status", parents=[common], help="show session status, attempts and ready sessions")
    p.add_argument("run_dir")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("sync", parents=[common], help="validate plan after adding sessions; add them to state (never drops sessions)")
    p.add_argument("run_dir")
    p.set_defaults(func=cmd_sync)

    p = sub.add_parser(
        "run",
        parents=[common],
        help="launch ready sessions as new DSH top-level sessions, record results/evidence, and loop until complete",
    )
    p.add_argument("run_dir")
    p.add_argument("--provider", default="auto", help="DSH provider: auto | default | opencode-go")
    p.add_argument("--profile", default="headless", help="DSH profile for worker sessions (default: headless)")
    p.add_argument("--max-rounds", type=int, default=50, help="safety cap on launch/record rounds")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("scaffold", parents=[common], help="copy the session mesh into another system root for inheritance")
    p.add_argument("target_root", help="root directory of the system that inherits the mesh")
    p.add_argument("--name", required=True, help="system name for the target registry")
    p.add_argument("--entry", default="AGENTS.md", help="target entry file (default: AGENTS.md)")
    p.add_argument("--index", default="INDEX.md", help="target index file (default: INDEX.md)")
    p.add_argument("--wire", action="store_true", help="append a marked session-mesh section to the target entry and index")
    p.add_argument("--force", action="store_true", help="overwrite differing target files")
    p.set_defaults(func=cmd_scaffold)

    p = sub.add_parser("selftest", help="run positive and negative fixtures in a temp directory")
    p.set_defaults(func=cmd_selftest, json=False)
    return parser


def main(argv: list[str] | None = None) -> int:
    global ROOT
    parser = build_parser()
    args = parser.parse_args(argv)
    ROOT = Path(args.root).expanduser().resolve()
    try:
        return args.func(args)
    except AssertionError as exc:
        print(json.dumps({"ok": False, "selftest_error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
