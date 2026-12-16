#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Deterministic checks for a Prompt Foundry run/package directory.

Usage:
    python checks/run_checks.py --help
    python checks/run_checks.py <run_dir>
    python checks/run_checks.py <run_dir> --run-task-checks

Checks (stdlib only):
  * BRIEF.md, EVAL.md, manifest.json exist;
  * manifest.json must declare route (LITE/BUILD/FOUNDRY/META);
  * when STATE.json exists (a controller-created run), its route and
    execution_mode must match manifest.route and manifest.execution_mode; a
    manifest cannot silently downgrade BUILD/FOUNDRY/META to LITE or ORCH to
    SOLO;
  * manifest files exist relative to <run_dir>;
  * every T-id in BRIEF.md appears in EVAL.md (exact id match: T1 != T10;
    ids inside URLs are ignored);
  * no placeholder text: standalone lines, placeholder-like inline tokens
    (line start or after a colon: TODO/TBD/FIXME/XXX/待补充), and unfilled
    {{...}} tokens. Files under a templates/ directory or named *.template* are
    exempt from the inline/token checks because those tokens are their intended
    template syntax; code files (.py) are only checked for standalone lines so
    that delivered checkers may mention these words in docstrings. Fenced code
    blocks and inline code spans are ignored, and obvious explanatory mentions
    (for example "例如：TODO 是占位标记") are not treated as placeholders;
  * when manifest.json declares route BUILD/FOUNDRY/META, it must declare at
    least one task-specific check in manifest.task_checks. Each entry needs
    name and command; optional script must exist and be non-empty; optional
    evidence (default: command) must appear in EVAL.md. This checker verifies
    declaration and recording only; it never executes those commands (run them
    yourself and record the real exit code in EVAL.md), unless --run-task-checks
    is explicitly passed. That flag runs the declared commands in <run_dir>
    with the shell and a per-command timeout; use it only for trusted packages;
  * when manifest.json declares route BUILD/FOUNDRY/META, STATE.md must exist
    and contain the runtime fields 目标 / 当前阶段 / 下一步 (or the equivalent
    English Goal/Current stage/Next step labels). STATE.md is the execution
    record, so a document-only package without it fails;
  * when manifest.json declares route META, at least one task_checks entry must
    declare an existing non-empty runnable 'script' (a code suffix such as
    .py/.sh/.mjs/.js/.ts, or an executable with a #! entry). Documentation
    files such as .md/.txt do not qualify: a prompt-system that only describes
    a directory layout is rejected;
  * when manifest.json declares execution_mode ORCH, orchestration/plan.json
    must exist and checks/orchestrate.py must confirm a complete, valid
    external-orchestration run: >=2 work sessions, >=1 independent verify
    session, valid dependency topology (serial/parallel/hybrid), non-overlapping
    concurrent write scopes, self-contained session briefs, every session done
    with a recorded result, existing outputs and passing checks. STATE.md must
    record the execution mode. execution_mode defaults to SOLO and accepts
    SOLO/ORCH only;
  * at least one listed deliverable file is non-empty.

Exit code 0 = all checks passed; 1 = one or more findings; 2 = usage error.
This checker validates structure/provenance, not the semantic quality of the work.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

PLACEHOLDER_LINE_RE = re.compile(
    r"(?m)^\s*(?:[-*+]\s+|\d+\.\s+)?(?:TODO|TBD|FIXME|XXX|待补充)\s*$"
)
# Only placeholder-like inline usage: at line start or right after a colon.
# Plain mentions such as "rejects TODO/TBD in prose" are not placeholders.
PLACEHOLDER_INLINE_RE = re.compile(
    r"(?m)(?:^|[:：])\s*(?:[-*+]\s+|\d+\.\s+)?(?:TODO|TBD|FIXME|XXX|待补充)(?![A-Za-z0-9_])"
)
TEMPLATE_TOKEN_RE = re.compile(r"\{\{[^{}\n]*\}\}")
# Match T-ids only as standalone tokens: "T1" must not be satisfied by "T10",
# and a Chinese character immediately before/after the id must not break it.
TID_RE = re.compile(r"(?<![A-Za-z0-9_])T\d+(?![A-Za-z0-9_])")
URL_RE = re.compile(r"https?://[^\s)>\]\"']+")
CODE_FENCE_RE = re.compile(r"(?ms)^[ \t]*```.*?^[ \t]*```[ \t]*$")
INLINE_CODE_RE = re.compile(r"`[^`\n]*`")
MENTION_BEFORE_RE = re.compile(
    r"例如|比如|举例|示例|提及|提到|所谓|参见|for\s+example|e\.g\.|mention",
    re.IGNORECASE,
)
MENTION_AFTER_RE = re.compile(
    r"^\s*(?:是|为|表示|代表|指|等|词|标记|标记词|placeholder)",
    re.IGNORECASE,
)
SKIP_DIRS = {".git", "__pycache__", ".venv", "node_modules"}
META_FILES = {"BRIEF.md", "EVAL.md", "manifest.json"}
TEMPLATE_DIR_NAMES = {"templates", "template"}
ROUTES = {"LITE", "BUILD", "FOUNDRY", "META"}
RUNNABLE_SCRIPT_SUFFIXES = {
    ".py", ".sh", ".bash", ".zsh", ".js", ".mjs", ".cjs", ".ts",
    ".rb", ".pl", ".php", ".ps1", ".cmd", ".bat",
}
EXECUTION_MODES = {"SOLO", "ORCH"}
STATE_FIELD_PATTERNS = (
    ("目标", re.compile(r"目标|\bgoal\b|\bobjective\b", re.IGNORECASE)),
    ("当前阶段", re.compile(r"当前阶段|\bcurrent stage\b", re.IGNORECASE)),
    ("下一步", re.compile(r"下一步|\bnext step\b|\bnext action\b", re.IGNORECASE)),
)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def mask_code(text: str) -> str:
    """Blank out fenced code blocks and inline code spans, keeping offsets/lines."""
    def blank(match: re.Match[str]) -> str:
        return "".join(ch if ch == "\n" else " " for ch in match.group(0))

    text = CODE_FENCE_RE.sub(blank, text)
    return INLINE_CODE_RE.sub(blank, text)


def is_mention(text: str, match: re.Match[str]) -> bool:
    """True when the token is an explanatory mention, not a placeholder."""
    line_start = text.rfind("\n", 0, match.start()) + 1
    line_end = text.find("\n", match.end())
    if line_end == -1:
        line_end = len(text)
    before = text[line_start:match.start()]
    after = text[match.end():line_end]
    return bool(MENTION_BEFORE_RE.search(before) or MENTION_AFTER_RE.search(after))


def collect_placeholders(root: Path) -> list[str]:
    hits: list[str] = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        if p.suffix.lower() not in {".md", ".txt", ".json", ".py", ".yml", ".yaml"}:
            continue
        rel = p.relative_to(root)
        is_template = (
            any(part.lower() in TEMPLATE_DIR_NAMES for part in rel.parts[:-1])
            or ".template" in p.name.lower()
        )
        try:
            text = read_text(p)
        except OSError:
            continue
        text = mask_code(text)
        matches: list[re.Match[str]] = list(PLACEHOLDER_LINE_RE.finditer(text))
        if not is_template and p.suffix.lower() != ".py":
            matches.extend(PLACEHOLDER_INLINE_RE.finditer(text))
            matches.extend(TEMPLATE_TOKEN_RE.finditer(text))
        seen_lines: set[int] = set()
        for m in sorted(matches, key=lambda x: x.start()):
            if is_mention(text, m):
                continue
            line = text.count("\n", 0, m.start()) + 1
            if line in seen_lines:
                continue
            seen_lines.add(line)
            hits.append(f"{rel}:{line}")
    return hits


def extract_tids(text: str) -> set[str]:
    """Return T-ids from prose, ignoring ids that are part of a URL."""
    return set(TID_RE.findall(URL_RE.sub(" ", text)))


def check_task_checks(root: Path, manifest: dict, eval_text: str | None) -> list[str]:
    """Validate declared task-specific checks (declaration and recording only)."""
    errors: list[str] = []
    route = manifest.get("route")
    checks = manifest.get("task_checks")
    if route is not None:
        if not isinstance(route, str) or route.strip().upper() not in ROUTES:
            errors.append(f"manifest.route must be one of LITE/BUILD/FOUNDRY/META: {route!r}")
        elif route.strip().upper() != "LITE" and (not isinstance(checks, list) or not checks):
            errors.append(
                f"manifest.task_checks must be a non-empty list for route {route.strip().upper()} "
                "(declare at least one task-specific check)"
            )
    if checks is None:
        return errors
    if not isinstance(checks, list):
        errors.append("manifest.task_checks must be a list")
        return errors
    for index, entry in enumerate(checks, start=1):
        label = f"task_checks[{index}]"
        if not isinstance(entry, dict):
            errors.append(f"{label} must be an object with name and command")
            continue
        name = entry.get("name")
        command = entry.get("command")
        if not isinstance(name, str) or not name.strip():
            errors.append(f"{label} needs a non-empty name")
        if not isinstance(command, str) or not command.strip():
            errors.append(f"{label} needs a non-empty command")
            continue
        script = entry.get("script")
        if script is not None:
            if not isinstance(script, str) or not script.strip():
                errors.append(f"{label}.script must be a non-empty path")
            else:
                script_path = (root / script).resolve()
                try:
                    script_path.relative_to(root.resolve())
                except ValueError:
                    errors.append(f"{label}.script escapes run_dir: {script}")
                else:
                    if not script_path.is_file():
                        errors.append(f"{label}.script does not exist: {script}")
                    elif script_path.stat().st_size == 0:
                        errors.append(f"{label}.script is empty: {script}")
        evidence = entry.get("evidence")
        if not isinstance(evidence, str) or not evidence.strip():
            evidence = command
        if eval_text is None:
            errors.append(f"{label} evidence cannot be verified: EVAL.md is missing")
        elif evidence not in eval_text:
            errors.append(f"{label} evidence not recorded in EVAL.md: {evidence[:80]}")
    return errors


def check_runtime_mechanics(root: Path, manifest: dict) -> list[str]:
    """Require the runtime record and a runnable mechanism for file packages."""
    errors: list[str] = []
    raw_route = manifest.get("route")
    route = raw_route.strip().upper() if isinstance(raw_route, str) else None
    if route not in {"BUILD", "FOUNDRY", "META"}:
        return errors

    state = root / "STATE.md"
    if not state.is_file():
        errors.append(
            f"STATE.md is required for route {route}: record 目标 / 当前阶段 / 下一步 "
            "(the runtime record is not optional documentation)"
        )
    else:
        text = read_text(state)
        missing = [label for label, pattern in STATE_FIELD_PATTERNS if not pattern.search(text)]
        if missing:
            errors.append("STATE.md is missing required runtime fields: " + ", ".join(missing))

    if route == "META":
        checks = manifest.get("task_checks")
        has_runnable_script = False
        if isinstance(checks, list):
            for entry in checks:
                if not isinstance(entry, dict):
                    continue
                script = entry.get("script")
                if not isinstance(script, str) or not script.strip():
                    continue
                script_path = (root / script).resolve()
                try:
                    script_path.relative_to(root.resolve())
                except ValueError:
                    continue
                if not (script_path.is_file() and script_path.stat().st_size > 0):
                    continue
                runnable = script_path.suffix.lower() in RUNNABLE_SCRIPT_SUFFIXES
                if not runnable:
                    try:
                        with script_path.open("rb") as handle:
                            runnable = handle.read(2) == b"#!"
                    except OSError:
                        runnable = False
                if runnable:
                    has_runnable_script = True
                    break
        if not has_runnable_script:
            errors.append(
                "META delivery requires at least one task_checks entry with an existing "
                "non-empty runnable 'script' (code suffix like .py/.sh/.mjs, or a #! executable); "
                "documentation files such as README.md do not qualify"
            )
    return errors


def check_runtime_consistency(root: Path, manifest: dict) -> list[str]:
    """When STATE.json is present, reject manifest route/mode downgrades."""
    state_file = root / "STATE.json"
    if not state_file.is_file():
        return []
    try:
        state = json.loads(read_text(state_file))
    except json.JSONDecodeError as exc:
        return [f"STATE.json is not valid JSON: {exc}"]
    if not isinstance(state, dict):
        return ["STATE.json must contain a JSON object"]
    errors: list[str] = []
    state_route = state.get("route")
    manifest_route = manifest.get("route")
    if isinstance(state_route, str) and state_route.strip() and isinstance(manifest_route, str) and manifest_route.strip():
        if state_route.strip().upper() != manifest_route.strip().upper():
            errors.append(
                f"STATE.json route {state_route!r} does not match manifest.route {manifest_route!r}"
            )
    state_mode = str(state.get("execution_mode") or "SOLO").strip().upper()
    raw_mode = manifest.get("execution_mode", "SOLO")
    manifest_mode = raw_mode.strip().upper() if isinstance(raw_mode, str) and raw_mode.strip() else "SOLO"
    if manifest_mode != state_mode:
        errors.append(
            f"STATE.json execution_mode {state_mode!r} does not match manifest.execution_mode {manifest_mode!r}"
        )
    return errors


def check_orchestration(root: Path, manifest: dict) -> tuple[list[str], dict]:
    """Validate ORCH execution mode via the sibling orchestrate.py controller."""
    errors: list[str] = []
    raw_mode = manifest.get("execution_mode", "SOLO")
    mode = raw_mode.strip().upper() if isinstance(raw_mode, str) else None
    if mode not in EXECUTION_MODES:
        return [f"manifest.execution_mode must be one of {sorted(EXECUTION_MODES)}: {raw_mode!r}"], {}
    info: dict = {"execution_mode": mode}
    if mode != "ORCH":
        return errors, info

    plan_rel = manifest.get("orchestration", "orchestration/plan.json")
    if not isinstance(plan_rel, str) or not plan_rel.strip():
        errors.append("manifest.orchestration must be a non-empty path when execution_mode is ORCH")
    else:
        normalized_plan_rel = plan_rel.strip().replace("\\", "/")
        if normalized_plan_rel.startswith("./"):
            normalized_plan_rel = normalized_plan_rel[2:]
        if normalized_plan_rel != "orchestration/plan.json":
            errors.append(
                "manifest.orchestration must be 'orchestration/plan.json' (the orchestrate.py controller uses this path)"
            )
        plan_path = (root / plan_rel).resolve()
        try:
            plan_path.relative_to(root.resolve())
        except ValueError:
            errors.append(f"manifest.orchestration escapes run_dir: {plan_rel}")
        else:
            if not plan_path.is_file():
                errors.append(f"ORCH delivery requires orchestration plan file: {plan_rel}")

    state = root / "STATE.md"
    if not state.is_file():
        errors.append("ORCH delivery requires STATE.md recording the execution mode")
    else:
        state_text = read_text(state)
        if not re.search(r"execution[_ ]mode|执行模式", state_text, flags=re.IGNORECASE):
            errors.append("STATE.md must record the execution mode (e.g. 执行模式：ORCH)")
        elif "ORCH" not in state_text.upper():
            errors.append("STATE.md must record execution mode ORCH")

    controller = Path(__file__).with_name("orchestrate.py")
    if not controller.is_file():
        errors.append(f"checks/orchestrate.py is required to validate ORCH runs but was not found at {controller}")
        return errors, info
    try:
        proc = subprocess.run(
            [sys.executable, str(controller), "check", str(root), "--complete", "--json"],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=120,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        errors.append(f"could not run orchestration check: {exc}")
        return errors, info
    payload = None
    try:
        payload = json.loads(proc.stdout)
    except (json.JSONDecodeError, TypeError):
        payload = None
    if isinstance(payload, dict):
        for item in payload.get("errors") or []:
            errors.append(f"orchestration: {item}")
        info["orchestration_sessions"] = len(payload.get("sessions") or [])
        info["orchestration_complete"] = bool(payload.get("complete"))
    else:
        tail = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()[-600:]
        errors.append("orchestration check did not return valid JSON" + (f": {tail}" if tail else ""))
    if proc.returncode != 0 and not errors:
        errors.append(f"orchestration check exited {proc.returncode}")
    if proc.returncode == 0 and isinstance(payload, dict) and payload.get("ok") is False and not errors:
        errors.append("orchestration check reported ok=false")
    if not (isinstance(payload, dict) and payload.get("complete")):
        if not errors:
            errors.append("orchestration is not complete; all sessions must be done and verified")
    return errors, info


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
    parser.add_argument(
        "--run-task-checks",
        action="store_true",
        help=(
            "execute manifest.task_checks commands in run_dir and fail on non-zero exit; "
            "default is to verify declarations/EVAL records only (do not use on untrusted packages)"
        ),
    )
    parser.add_argument(
        "--task-timeout",
        type=int,
        default=300,
        help="timeout in seconds per task check when --run-task-checks is used (default: 300)",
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

    raw_route = manifest.get("route")
    if not isinstance(raw_route, str) or not raw_route.strip():
        errors.append("manifest.route is required for delivery packages (LITE/BUILD/FOUNDRY/META)")

    # T-id coverage between BRIEF and EVAL.
    brief = root / "BRIEF.md"
    ev = root / "EVAL.md"
    eval_text = read_text(ev) if ev.is_file() else None
    tids: set[str] = set()
    if brief.is_file():
        tids = extract_tids(read_text(brief))
        if not tids:
            errors.append("BRIEF.md contains no T-id (expected at least T1)")
    else:
        errors.append("cannot read acceptance T-ids: BRIEF.md is missing")
    if eval_text is not None and tids:
        ev_tids = extract_tids(eval_text)
        missing = sorted(tids - ev_tids, key=lambda s: int(s[1:]))
        if missing:
            errors.append(f"EVAL.md does not mention acceptance ids: {', '.join(missing)}")
    elif eval_text is None:
        errors.append("cannot verify T-id results: EVAL.md is missing")

    # Task-specific check declarations (route/task_checks) and EVAL evidence.
    errors.extend(check_task_checks(root, manifest, eval_text))
    errors.extend(check_runtime_mechanics(root, manifest))
    errors.extend(check_runtime_consistency(root, manifest))
    orch_errors, orch_info = check_orchestration(root, manifest)
    errors.extend(orch_errors)
    stats.update(orch_info)
    checks = manifest.get("task_checks")
    stats["task_checks_declared"] = len(checks) if isinstance(checks, list) else 0
    warnings: list[str] = []

    # Placeholders.
    hits = collect_placeholders(root)
    if hits:
        errors.append("placeholder text found: " + ", ".join(hits[:20]))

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

    # Optional execution of declared task-specific checks.
    task_check_results: list[dict] = []
    if args.run_task_checks:
        checks = manifest.get("task_checks")
        if checks is None:
            if isinstance(manifest.get("route"), str) and manifest["route"].strip().upper() != "LITE":
                errors.append("--run-task-checks used but manifest.task_checks is missing")
        elif not isinstance(checks, list):
            errors.append("--run-task-checks used but manifest.task_checks is not a list")
        else:
            for index, entry in enumerate(checks, start=1):
                if not isinstance(entry, dict):
                    continue
                command = entry.get("command")
                if not isinstance(command, str) or not command.strip():
                    continue
                name = entry.get("name")
                label = name if isinstance(name, str) and name.strip() else f"task_checks[{index}]"
                try:
                    proc = subprocess.run(
                        command,
                        shell=True,
                        cwd=str(root),
                        capture_output=True,
                        text=True,
                        timeout=args.task_timeout,
                    )
                    code = proc.returncode
                    tail = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()[-400:]
                    task_check_results.append(
                        {"name": label, "command": command, "exit_code": code, "output_tail": tail}
                    )
                    if code != 0:
                        errors.append(f"task check failed (exit {code}): {label}: {command}")
                except subprocess.TimeoutExpired:
                    task_check_results.append(
                        {"name": label, "command": command, "exit_code": None, "output_tail": "timeout"}
                    )
                    errors.append(f"task check timed out after {args.task_timeout}s: {label}: {command}")
                except OSError as exc:
                    task_check_results.append(
                        {"name": label, "command": command, "exit_code": None, "output_tail": str(exc)}
                    )
                    errors.append(f"task check could not run: {label}: {exc}")

    result = {
        "ok": not errors,
        "run_dir": str(root),
        "errors": errors,
        "warnings": warnings,
        "next": (
            "Fix the listed items and rerun this checker. "
            "Missing/mismatched manifest entries: add the file or fix manifest.files. "
            "T-id errors: make each BRIEF T-id appear explicitly in EVAL.md (T1 is not satisfied by T10). "
            "Placeholder errors: replace TODO/TBD/FIXME/XXX/待补充 lines and unfilled {{...}} tokens with real content. "
            "Task-check errors: declare name/command (and an existing script) in manifest.task_checks, run the command, and record the command plus real exit code in EVAL.md; or run this checker with --run-task-checks on a trusted package. "
            "Route/runtime errors: declare manifest.route (LITE/BUILD/FOUNDRY/META); add STATE.md with 目标/当前阶段/下一步 (or Goal/Current stage/Next step) for non-LITE deliveries; META deliveries also need a task_checks entry whose script exists, is non-empty, and is a runnable code file (not .md/.txt). "
            "Orchestration errors: when manifest.execution_mode is ORCH, add orchestration/plan.json and session briefs/results, ensure STATE.md records the mode, finish every session, run `python checks/orchestrate.py check <run_dir> --complete` (>=2 work sessions, >=1 verify session, serial/parallel/hybrid topology, non-overlapping concurrent write scopes)."
        ) if errors else "",
        "task_check_results": task_check_results,
        "stats": stats,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
