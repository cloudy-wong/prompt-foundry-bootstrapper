#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Launch and verify real DSH top-level worker sessions.

Usage:
    python checks/dsh_session.py doctor [--json]
    python checks/dsh_session.py launch --prompt-file FILE --cwd DIR \
        --evidence FILE --label ID [--attempt N] [--profile headless] \
        [--provider auto|default|opencode-go] [--max-tokens N] \
        [--max-tool-calls N] [--max-seconds N] [--json]
    python checks/dsh_session.py verify --evidence FILE [--allow-incomplete] [--json]
    python checks/dsh_session.py selftest

`launch` runs `dsh --profile headless --json` WITHOUT `--session-id`, so DSH
creates a new top-level Session (not a subagent). It streams the NDJSON run
projection, records the real session id, tool calls and token usage, enforces
the session budget, terminates on banned nested-agent tools, and then checks
the persisted Session header for `delegationDepth: 0` (no `origin: subagent`
and no `parentSession`). Result: an evidence JSON + raw NDJSON log.

Workers use the `config/dsh/worker.overlay.yml` patch: it disables workspace
AGENTS.md auto-instructions (the self-contained brief is the worker's
authority) and nested agent tool rows. A missing DSH CLI/credential is
reported honestly; the orchestration controller can then use its explicit
manual-unverified fallback.
"""
from __future__ import annotations

import argparse
import json
import os
import queue
import re
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BANNED_TOOLS = {
    "subagent",
    "subagent_fork",
    "workflow",
    "ralph",
    "connector_subagent",
    "send_message",
    "wait_agent",
    "interrupt_agent",
}
BANNED_TOOL_PREFIXES = ("team_task", "dsh_session")
NESTED_SESSION_RE = re.compile(
    r"(?is)(?:\bdsh\b|DSH_NODE_EXECUTABLE|ELECTRON_RUN_AS_NODE).{0,260}--profile|"
    r"--profile.{0,260}(?:\bdsh\b|DSH_NODE_EXECUTABLE)"
)
PROVIDER_ALIASES = {"default": "default", "deepseek": "default", "opencode-go": "opencode-go"}
EVIDENCE_SCHEMA = 1


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def dsh_home() -> Path:
    return Path(os.environ.get("DSH_HOME") or (Path.home() / ".dsh")).expanduser()


def read_json(path: Path) -> tuple[dict | None, str | None]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, f"missing file: {path}"
    except json.JSONDecodeError as exc:
        return None, f"invalid JSON in {path}: {exc}"
    if not isinstance(data, dict):
        return None, f"{path} must contain a JSON object"
    return data, None


def write_json_atomic(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def credential_ref_present(name: str) -> bool:
    """Read only the reference name/presence, never the credential value."""
    path = dsh_home() / ".credentials.yaml"
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    match = re.search(r"(?ms)^refs:\s*\n((?:[ \t]+.*(?:\n|$))*)", text)
    if not match:
        return False
    for line in match.group(1).splitlines():
        key, sep, rest = line.strip().partition(":")
        if sep and key == name and rest.strip():
            return True
    return False


def resolve_cli() -> tuple[dict | None, str | None]:
    """Resolve how to run the DSH CLI for a new one-shot top-level session."""
    env_cli = (os.environ.get("DSH_CLI") or "").strip()
    if env_cli:
        parts = shlex.split(env_cli)
        if not parts:
            return None, "DSH_CLI is empty"
        first = parts[0]
        if first.endswith((".js", ".mjs", ".cjs")):
            node = os.environ.get("DSH_NODE_EXECUTABLE") or shutil.which("node")
            if not node:
                return None, "DSH_CLI is a JS file but no node executable was found"
            env = {"ELECTRON_RUN_AS_NODE": "1"} if os.environ.get("DSH_NODE_EXECUTABLE") == node else {}
            return {"source": "env.DSH_CLI", "command": [node, *parts], "env": env}, None
        if first.endswith(".py"):
            return {"source": "env.DSH_CLI", "command": [sys.executable, *parts], "env": {}}, None
        return {"source": "env.DSH_CLI", "command": parts, "env": {}}, None
    which = shutil.which("dsh")
    if which:
        return {"source": "PATH:dsh", "command": [which], "env": {}}, None
    node = os.environ.get("DSH_NODE_EXECUTABLE")
    install = os.environ.get("DSH_INSTALL_DIR")
    if node and install:
        node_path = Path(node)
        install_path = Path(install)
        if node_path.exists() and (install_path.exists() or install.lower().endswith(".asar")):
            cli = install_path / "node_modules" / "@deepseek-ai" / "dsh" / "lib" / "bin.js"
            return {
                "source": "desktop-env",
                "command": [node, str(cli)],
                "env": {"ELECTRON_RUN_AS_NODE": "1"},
            }, None
    return None, (
        "DSH CLI not found: set DSH_CLI, put dsh on PATH, or run in DSH Desktop "
        "with DSH_NODE_EXECUTABLE/DSH_INSTALL_DIR set"
    )


def choose_provider(provider: str) -> tuple[str, Path | None, str | None]:
    """Pick the headless model provider and optional credential overlay."""
    requested = (provider or "auto").strip().lower()
    if requested not in {"auto", "default", "opencode-go"}:
        return requested, None, f"unsupported provider: {provider}"
    if requested == "auto":
        env_provider = (os.environ.get("DSH_HEADLESS_PROVIDER") or "").strip().lower()
        if env_provider in PROVIDER_ALIASES:
            requested = PROVIDER_ALIASES[env_provider]
        elif os.environ.get("DEEPSEEK_API_KEY"):
            requested = "default"
        elif credential_ref_present("OPENCODE_GO_API_KEY"):
            requested = "opencode-go"
        else:
            requested = "default"
    if requested == "opencode-go":
        patch = ROOT / "config" / "dsh" / "opencode-go.headless.patch.yml"
        if not patch.is_file():
            return requested, None, f"provider overlay missing: {patch}"
        return requested, patch, None
    return requested, None, None


def worker_overlay() -> tuple[Path | None, str | None]:
    overlay = ROOT / "config" / "dsh" / "worker.overlay.yml"
    if not overlay.is_file():
        return None, f"worker overlay missing: {overlay}"
    return overlay, None


def build_command(
    profile: str,
    provider: str,
    permission_mode: str,
    max_tokens: int | None,
    max_tool_calls: int | None,
    max_seconds: int | None,
) -> tuple[list[str] | None, dict, str | None, str | None]:
    cli, cli_error = resolve_cli()
    if cli is None:
        return None, {}, "", cli_error
    chosen_provider, provider_patch, provider_error = choose_provider(provider)
    if provider_error:
        return None, {}, chosen_provider, provider_error
    overlay, overlay_error = worker_overlay()
    if overlay_error:
        return None, {}, chosen_provider, overlay_error
    assert overlay is not None
    # Launcher flags (--profile/--patch) must precede app arguments (--json/...);
    # otherwise the headless app sees --patch and rejects it.
    command = [*cli["command"], "--profile", profile]
    if provider_patch is not None:
        command += ["--patch", str(provider_patch)]
    command += ["--patch", str(overlay), "--json", "--permission-mode", permission_mode, "--approval-policy", "never", "-"]
    return command, cli["env"], chosen_provider, None


def _decompress_zstd_bytes(data: bytes) -> bytes | None:
    try:
        from compression import zstd  # Python 3.14+

        return zstd.decompress(data)
    except Exception:
        pass
    try:
        import zstandard  # optional third-party

        return zstandard.ZstdDecompressor().decompress(data)
    except Exception:
        pass
    return None


def read_first_line(path: Path) -> str | None:
    """Read the first JSON line of a plain or zstd-compressed session log."""
    try:
        if not path.name.lower().endswith(".zstd"):
            with path.open("r", encoding="utf-8", errors="replace") as handle:
                return handle.readline().strip()
    except OSError:
        return None
    zstd_bin = shutil.which("zstd")
    if zstd_bin:
        try:
            proc = subprocess.Popen(
                [zstd_bin, "-dc", str(path)],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            assert proc.stdout is not None
            line = proc.stdout.readline().strip()
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
            if line:
                return line
        except OSError:
            pass
    try:
        data = path.read_bytes()
    except OSError:
        return None
    decompressed = _decompress_zstd_bytes(data)
    if decompressed is not None:
        return decompressed.decode("utf-8", errors="replace").splitlines()[0].strip()
    node = os.environ.get("DSH_NODE_EXECUTABLE") or shutil.which("node")
    if node:
        script = (
            "const z=require('node:zlib'),fs=require('node:fs');"
            "const b=z.zstdDecompressSync(fs.readFileSync(process.argv[1]));"
            "process.stdout.write(b.toString('utf8').split('\\n')[0]);"
        )
        env = dict(os.environ)
        if os.environ.get("DSH_NODE_EXECUTABLE") == node:
            env["ELECTRON_RUN_AS_NODE"] = "1"
        try:
            proc = subprocess.run(
                [node, "-e", script, str(path)],
                capture_output=True,
                text=True,
                timeout=30,
                env=env,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                return proc.stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            pass
    return None


def find_session_header(session_id: str, cwd: str) -> dict:
    """Locate and validate the persisted DSH Session header for top-level proof."""
    home = dsh_home()
    roots = [home / "sessions"]
    profiles = home / "profiles"
    if profiles.is_dir():
        for profile in profiles.iterdir():
            if (profile / "sessions").is_dir():
                roots.append(profile / "sessions")
    candidates: list[Path] = []
    for root in roots:
        if not root.is_dir():
            continue
        candidates.extend(root.glob(f"*/{session_id}/session.v*.jsonl*"))
        if not candidates:
            try:
                candidates.extend(root.rglob(f"{session_id}/session.v*.jsonl*"))
            except OSError:
                pass
    if not candidates:
        return {
            "found": False,
            "verified": False,
            "errors": [f"session log not found under {home} for {session_id}"],
        }
    path = candidates[0]
    line = read_first_line(path)
    if not line:
        return {
            "found": True,
            "verified": False,
            "path": str(path),
            "errors": ["session log has no readable header line"],
        }
    try:
        header = json.loads(line)
    except json.JSONDecodeError as exc:
        return {
            "found": True,
            "verified": False,
            "path": str(path),
            "errors": [f"invalid session header JSON: {exc}"],
        }
    errors: list[str] = []
    if header.get("type") != "session":
        errors.append("first log line is not a session header")
    if header.get("id") != session_id:
        errors.append(f"header id {header.get('id')!r} does not match session id")
    depth = header.get("delegationDepth")
    if depth != 0:
        errors.append(f"delegationDepth is {depth!r}, expected 0 for a top-level session")
    if header.get("origin") == "subagent":
        errors.append("session origin is subagent")
    if header.get("parentSession"):
        errors.append(f"session has parentSession {header.get('parentSession')!r}")
    try:
        same_cwd = Path(str(header.get("cwd", ""))).resolve() == Path(cwd).resolve()
    except OSError:
        same_cwd = False
    if not same_cwd:
        errors.append(f"session cwd {header.get('cwd')!r} does not match requested cwd {cwd!r}")
    return {
        "found": True,
        "verified": not errors,
        "path": str(path),
        "id": header.get("id"),
        "cwd": header.get("cwd"),
        "delegationDepth": depth,
        "origin": header.get("origin"),
        "parentSession": header.get("parentSession"),
        "agentPreset": header.get("agentPreset"),
        "errors": errors,
    }


def new_analysis() -> dict:
    return {
        "session_id": None,
        "final": None,
        "tool_calls": 0,
        "tools": {},
        "banned_tools": [],
        "nested": [],
        "tokens": {"input": 0, "output": 0, "total": 0},
        "invalid_lines": 0,
    }


def consume_event(event: dict, state: dict) -> None:
    kind = event.get("type")
    if kind == "session":
        sid = event.get("sessionId")
        if isinstance(sid, str) and sid:
            state["session_id"] = sid
        return
    if kind == "status" and event.get("phase") == "step_end":
        usage = event.get("usage")
        if isinstance(usage, dict):
            inp = usage.get("inputTokens") or 0
            out = usage.get("outputTokens") or 0
            total = usage.get("totalTokens")
            if not isinstance(inp, int):
                inp = 0
            if not isinstance(out, int):
                out = 0
            if not isinstance(total, int):
                total = inp + out
            state["tokens"]["input"] += inp
            state["tokens"]["output"] += out
            state["tokens"]["total"] += total
        return
    if kind == "tool_call":
        tool = event.get("tool")
        name = tool if isinstance(tool, str) else "(unknown)"
        state["tool_calls"] += 1
        state["tools"][name] = state["tools"].get(name, 0) + 1
        if name in BANNED_TOOLS or name.startswith(BANNED_TOOL_PREFIXES):
            state["banned_tools"].append(name)
        try:
            input_text = json.dumps(event.get("input"), ensure_ascii=False)
        except (TypeError, ValueError):
            input_text = str(event.get("input"))
        if NESTED_SESSION_RE.search(input_text):
            state["nested"].append(f"{name}: nested DSH session command")
        return
    if kind == "final":
        state["final"] = event


def analyze_raw_lines(lines) -> tuple[dict, list[str]]:
    state = new_analysis()
    errors: list[str] = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            state["invalid_lines"] += 1
            continue
        if isinstance(event, dict):
            consume_event(event, state)
    if state["invalid_lines"]:
        errors.append(f"raw log contains {state['invalid_lines']} invalid JSON line(s)")
    return state, errors


def budget_violations(state: dict, max_tokens: int | None, max_tool_calls: int | None) -> list[str]:
    violations: list[str] = []
    if max_tokens is not None and state["tokens"]["total"] > max_tokens:
        violations.append(f"token budget exceeded: {state['tokens']['total']} > {max_tokens}")
    if max_tool_calls is not None and state["tool_calls"] > max_tool_calls:
        violations.append(f"tool-call budget exceeded: {state['tool_calls']} > {max_tool_calls}")
    if state["banned_tools"]:
        violations.append("banned nested-agent tools: " + ", ".join(sorted(set(state["banned_tools"]))))
    if state["nested"]:
        violations.append("nested DSH session command detected: " + "; ".join(state["nested"][:3]))
    return violations


def _failure_evidence(
    label: str,
    attempt: int,
    cwd: str,
    provider: str,
    errors: list[str],
    prompt_file: str | None = None,
) -> dict:
    return {
        "schema": EVIDENCE_SCHEMA,
        "label": label,
        "attempt": attempt,
        "provider": provider,
        "cwd": str(Path(cwd).resolve()) if cwd else "",
        "prompt_file": prompt_file,
        "session_id": None,
        "raw_log": None,
        "command": [],
        "started_at": now_iso(),
        "ended_at": now_iso(),
        "duration_seconds": 0,
        "exit_code": None,
        "completed": False,
        "final": None,
        "tokens": {"input": 0, "output": 0, "total": 0},
        "tool_calls": 0,
        "tools": {},
        "banned_tools": [],
        "nested_commands": [],
        "budget": {},
        "violations": errors,
        "header": {"found": False, "verified": False, "errors": ["launch did not start"]},
        "launch_verified": False,
        "launch_error": "; ".join(errors),
    }


def _terminate(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                capture_output=True,
                timeout=10,
                check=False,
            )
        else:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except OSError:
        return
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        try:
            if os.name == "nt":
                proc.kill()
            else:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except OSError:
            pass


def cmd_launch(args: argparse.Namespace) -> int:
    evidence_path = Path(args.evidence).expanduser().resolve()
    cwd = str(Path(args.cwd).expanduser().resolve())
    prompt_path = Path(args.prompt_file).expanduser().resolve()
    label = args.label
    attempt = args.attempt
    max_tokens = args.max_tokens
    max_tool_calls = args.max_tool_calls
    max_seconds = args.max_seconds
    provider_arg = args.provider
    violations: list[str] = []

    def finish(summary: dict) -> int:
        summary.setdefault("schema", EVIDENCE_SCHEMA)
        summary.setdefault("label", label)
        summary.setdefault("attempt", attempt)
        summary.setdefault("provider", summary.get("provider", provider_arg))
        summary.setdefault("cwd", cwd)
        summary.setdefault("launch_verified", bool(summary.get("completed")) and not summary.get("violations") and summary.get("header", {}).get("verified") is True)
        write_json_atomic(evidence_path, summary)
        payload = {
            "ok": bool(summary.get("launch_verified")),
            "evidence": str(evidence_path),
            "session_id": summary.get("session_id"),
            "label": label,
            "attempt": attempt,
            "launch_verified": bool(summary.get("launch_verified")),
            "violations": summary.get("violations") or [],
            "header_verified": summary.get("header", {}).get("verified"),
            "tokens": summary.get("tokens"),
            "tool_calls": summary.get("tool_calls"),
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(
                f"{'PASS' if payload['ok'] else 'FAIL'}: label={label} attempt={attempt} "
                f"session={summary.get('session_id')} header_verified={payload['header_verified']} "
                f"tokens={summary.get('tokens')} tool_calls={summary.get('tool_calls')}"
            )
            for item in summary.get("violations") or []:
                print(f"  - {item}", file=sys.stderr)
        return 0 if payload["ok"] else 1

    if not prompt_path.is_file():
        return finish(_failure_evidence(label, attempt, cwd, provider_arg, [f"prompt file missing: {prompt_path}"], str(prompt_path)))
    if not Path(cwd).is_dir():
        return finish(_failure_evidence(label, attempt, cwd, provider_arg, [f"cwd is not a directory: {cwd}"], str(prompt_path)))
    prompt = prompt_path.read_text(encoding="utf-8", errors="replace")
    command, cli_env, chosen_provider, error = build_command(
        args.profile, args.provider, args.permission_mode, max_tokens, max_tool_calls, max_seconds
    )
    if error or command is None:
        return finish(_failure_evidence(label, attempt, cwd, chosen_provider or provider_arg, [error or "could not build DSH command"], str(prompt_path)))

    raw_path = evidence_path.with_suffix(".jsonl")
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    started_at = now_iso()
    started = time.monotonic()
    env = dict(os.environ)
    env.update(cli_env)
    try:
        proc = subprocess.Popen(
            command,
            cwd=cwd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env=env,
            start_new_session=(os.name != "nt"),
            creationflags=(subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0),
        )
    except OSError as exc:
        return finish(_failure_evidence(label, attempt, cwd, chosen_provider or provider_arg, [f"could not start DSH: {exc}"], str(prompt_path)))

    out_queue: "queue.Queue[object]" = queue.Queue()
    sentinel = object()
    stderr_chunks: list[str] = []

    def feed_stdin() -> None:
        try:
            assert proc.stdin is not None
            proc.stdin.write(prompt)
            proc.stdin.close()
        except (OSError, ValueError):
            pass

    def read_stdout() -> None:
        try:
            assert proc.stdout is not None
            for line in proc.stdout:
                out_queue.put(line)
        except (OSError, ValueError):
            pass
        finally:
            out_queue.put(sentinel)

    def read_stderr() -> None:
        try:
            assert proc.stderr is not None
            stderr_chunks.append(proc.stderr.read())
        except (OSError, ValueError):
            pass

    threading.Thread(target=feed_stdin, daemon=True).start()
    threading.Thread(target=read_stdout, daemon=True).start()
    threading.Thread(target=read_stderr, daemon=True).start()

    state = new_analysis()
    terminated = False
    try:
        raw_handle = raw_path.open("w", encoding="utf-8")
    except OSError as exc:
        _terminate(proc)
        return finish(_failure_evidence(label, attempt, cwd, chosen_provider or provider_arg, [f"could not open raw log: {exc}"], str(prompt_path)))

    stdout_done = False
    with raw_handle:
        while True:
            try:
                item = out_queue.get(timeout=0.2)
            except queue.Empty:
                item = None
            if item is sentinel:
                stdout_done = True
            elif isinstance(item, str):
                raw_handle.write(item)
                raw_handle.flush()
                try:
                    event = json.loads(item)
                except json.JSONDecodeError:
                    state["invalid_lines"] += 1
                    event = None
                if isinstance(event, dict):
                    consume_event(event, state)
            elapsed = time.monotonic() - started
            if max_seconds is not None and elapsed > max_seconds and not terminated:
                violations.append(f"time budget exceeded: {elapsed:.1f}s > {max_seconds}s")
                terminated = True
                _terminate(proc)
            if not terminated:
                live = budget_violations(state, max_tokens, max_tool_calls)
                if live:
                    violations.extend(live)
                    terminated = True
                    _terminate(proc)
            if stdout_done and proc.poll() is not None:
                break
            if terminated and proc.poll() is not None and stdout_done:
                break
            if proc.poll() is not None and stdout_done:
                break
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
    exit_code = proc.returncode
    stderr_text = "".join(stderr_chunks).strip()
    ended = time.monotonic()
    final_event = state["final"] if isinstance(state["final"], dict) else None
    final_reason = final_event.get("reason") if isinstance(final_event, dict) else None
    final_kind = final_reason.get("kind") if isinstance(final_reason, dict) else None
    completed = final_kind == "completed" and exit_code == 0
    if state["session_id"] is None:
        violations.append("DSH stream did not announce a session id")
    elif final_event and final_event.get("sessionId") and final_event.get("sessionId") != state["session_id"]:
        violations.append("final event sessionId does not match the announced session id")
    all_violations = list(dict.fromkeys(violations + budget_violations(state, max_tokens, max_tool_calls)))
    header = find_session_header(state["session_id"], cwd) if state["session_id"] else {"found": False, "verified": False, "errors": ["no session id"]}
    if not header.get("verified") and state["session_id"]:
        all_violations.append("top-level session not verified from persisted header")
    if final_event is None:
        all_violations.append("DSH stream ended without a final event")
    if final_kind != "completed" and final_event is not None:
        all_violations.append(f"DSH turn did not complete: {final_kind!r}")
    if exit_code not in (0,):
        all_violations.append(f"DSH process exited {exit_code}")
    summary = {
        "schema": EVIDENCE_SCHEMA,
        "label": label,
        "attempt": attempt,
        "provider": chosen_provider,
        "profile": args.profile,
        "cwd": cwd,
        "prompt_file": str(prompt_path),
        "command": command,
        "session_id": state["session_id"],
        "raw_log": raw_path.name,
        "started_at": started_at,
        "ended_at": now_iso(),
        "duration_seconds": round(ended - started, 3),
        "exit_code": exit_code,
        "completed": completed,
        "final": final_event,
        "tokens": state["tokens"],
        "tool_calls": state["tool_calls"],
        "tools": state["tools"],
        "banned_tools": sorted(set(state["banned_tools"])),
        "nested_commands": state["nested"],
        "budget": {
            "max_tokens": max_tokens,
            "max_tool_calls": max_tool_calls,
            "max_seconds": max_seconds,
        },
        "violations": list(dict.fromkeys(all_violations)),
        "header": header,
        "launch_verified": bool(completed and not all_violations and header.get("verified") is True),
        "stderr_tail": stderr_text[-1000:],
    }
    return finish(summary)


def cmd_verify(args: argparse.Namespace) -> int:
    evidence_path = Path(args.evidence).expanduser().resolve()
    payload: dict = {"ok": False, "evidence": str(evidence_path), "errors": []}
    evidence, err = read_json(evidence_path)
    if err or evidence is None:
        payload["errors"].append(err or "evidence is not an object")
        return _emit_verify(args, payload)
    errors: list[str] = []
    if evidence.get("schema") != EVIDENCE_SCHEMA:
        errors.append(f"evidence schema must be {EVIDENCE_SCHEMA}")
    session_id = evidence.get("session_id")
    if not isinstance(session_id, str) or not session_id.strip():
        errors.append("evidence has no session_id")
    label = evidence.get("label")
    if not isinstance(label, str) or not label.strip():
        errors.append("evidence has no label")
    expected_label = getattr(args, "expect_label", None)
    if expected_label and label != expected_label:
        errors.append(f"evidence label {label!r} does not match expected session {expected_label!r}")
    expected_attempt = getattr(args, "expect_attempt", None)
    if expected_attempt is not None and evidence.get("attempt") != expected_attempt:
        errors.append(f"evidence attempt {evidence.get('attempt')!r} does not match expected attempt {expected_attempt!r}")
    raw_name = evidence.get("raw_log")
    if not isinstance(raw_name, str) or not raw_name.strip() or Path(raw_name).name != raw_name:
        errors.append("evidence.raw_log must be a file name next to the evidence")
    raw_path = evidence_path.parent / raw_name if isinstance(raw_name, str) else None
    if raw_path is not None and not raw_path.is_file():
        errors.append(f"raw log is missing: {raw_path}")
    analysis = new_analysis()
    if raw_path is not None and raw_path.is_file():
        try:
            with raw_path.open("r", encoding="utf-8", errors="replace") as handle:
                analysis, raw_errors = analyze_raw_lines(handle)
            errors.extend(raw_errors)
        except OSError as exc:
            errors.append(f"cannot read raw log: {exc}")
    if analysis["session_id"] and session_id and analysis["session_id"] != session_id:
        errors.append("raw log session id does not match evidence.session_id")
    if analysis["session_id"] and session_id and raw_path is not None:
        header = find_session_header(analysis["session_id"], evidence.get("cwd") or "")
        payload["header"] = header
        if not header.get("verified"):
            errors.append("persisted session header does not prove a top-level session")
        if evidence.get("header", {}).get("verified") is not True or not evidence.get("header", {}).get("found"):
            errors.append("evidence did not record a verified top-level header")
    elif session_id:
        errors.append("raw log has no session event")
    if analysis["banned_tools"]:
        errors.append("raw log contains banned nested-agent tool calls: " + ", ".join(sorted(set(analysis["banned_tools"]))))
    if analysis["nested"]:
        errors.append("raw log contains nested DSH session commands: " + "; ".join(analysis["nested"][:3]))
    final = analysis["final"] if isinstance(analysis["final"], dict) else None
    final_reason = final.get("reason") if final else None
    final_kind = final_reason.get("kind") if isinstance(final_reason, dict) else None
    if final_kind != "completed":
        if args.allow_incomplete:
            pass
        else:
            errors.append(f"session turn is not completed: {final_kind!r}")
    budget = evidence.get("budget") if isinstance(evidence.get("budget"), dict) else {}
    max_tokens = budget.get("max_tokens") if isinstance(budget.get("max_tokens"), int) else None
    max_tool_calls = budget.get("max_tool_calls") if isinstance(budget.get("max_tool_calls"), int) else None
    max_seconds = budget.get("max_seconds") if isinstance(budget.get("max_seconds"), int) else None
    expect_tokens = getattr(args, "expect_max_tokens", None)
    expect_tools = getattr(args, "expect_max_tool_calls", None)
    expect_seconds = getattr(args, "expect_max_seconds", None)
    if expect_tokens is not None and max_tokens != expect_tokens:
        errors.append(f"evidence budget.max_tokens {max_tokens!r} does not match plan {expect_tokens!r}")
    if expect_tools is not None and max_tool_calls != expect_tools:
        errors.append(f"evidence budget.max_tool_calls {max_tool_calls!r} does not match plan {expect_tools!r}")
    if expect_seconds is not None and max_seconds != expect_seconds:
        errors.append(f"evidence budget.max_seconds {max_seconds!r} does not match plan {expect_seconds!r}")
    if max_seconds is not None and isinstance(evidence.get("duration_seconds"), (int, float)):
        if evidence["duration_seconds"] > max_seconds:
            violations_seconds = [f"time budget exceeded: {evidence['duration_seconds']}s > {max_seconds}s"]
        else:
            violations_seconds = []
    else:
        violations_seconds = []
    violations = budget_violations(analysis, max_tokens, max_tool_calls)
    violations += violations_seconds
    violations += [item for item in evidence.get("violations", []) if isinstance(item, str)]
    if analysis["final"] is None:
        violations.append("raw log has no final event")
    if violations:
        for item in dict.fromkeys(violations):
            errors.append(item)
    payload.update(
        {
            "session_id": session_id,
            "label": label,
            "completed": final_kind == "completed",
            "tool_calls": analysis["tool_calls"],
            "tokens": analysis["tokens"],
            "banned_tools": sorted(set(analysis["banned_tools"])),
            "raw_log": str(raw_path) if raw_path is not None else None,
            "top_level_verified": bool(payload.get("header", {}).get("verified")),
        }
    )
    if not analysis["session_id"]:
        errors.append("raw log has no session id")
    payload["errors"] = list(dict.fromkeys(errors))
    payload["ok"] = not payload["errors"]
    return _emit_verify(args, payload)


def _emit_verify(args: argparse.Namespace, payload: dict) -> int:
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    elif payload.get("ok"):
        print(
            f"PASS: launch evidence verified; session={payload.get('session_id')} "
            f"top_level={payload.get('top_level_verified')} tokens={payload.get('tokens')} "
            f"tool_calls={payload.get('tool_calls')}"
        )
    else:
        print("FAIL: launch evidence", file=sys.stderr)
        for item in payload.get("errors") or []:
            print(f"  - {item}", file=sys.stderr)
    return 0 if payload.get("ok") else 1


def cmd_doctor(args: argparse.Namespace) -> int:
    cli, cli_error = resolve_cli()
    provider, patch, provider_error = choose_provider(args.provider)
    overlay, overlay_error = worker_overlay()
    payload = {
        "ok": cli is not None and overlay is not None and provider_error is None and overlay_error is None,
        "dsh_home": str(dsh_home()),
        "zstd": bool(shutil.which("zstd")),
        "cli": cli,
        "cli_error": cli_error,
        "provider": provider,
        "provider_patch": str(patch) if patch else None,
        "provider_error": provider_error,
        "worker_overlay": str(overlay) if overlay else None,
        "worker_overlay_error": overlay_error,
        "credential_refs": {
            "OPENCODE_GO_API_KEY": credential_ref_present("OPENCODE_GO_API_KEY"),
            "DEEPSEEK_API_KEY": bool(os.environ.get("DEEPSEEK_API_KEY")),
        },
    }
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(
            f"{'PASS' if payload['ok'] else 'FAIL'}: dsh_cli={cli['source'] if cli else 'missing'} "
            f"provider={provider} worker_overlay={bool(overlay)} zstd={bool(shutil.which('zstd'))}"
        )
        for key in ("cli_error", "provider_error", "worker_overlay_error"):
            if payload.get(key):
                print(f"  - {payload[key]}", file=sys.stderr)
    return 0 if payload["ok"] else 1


FAKE_DSH = r'''#!/usr/bin/env python3
import json, os, sys, time, uuid
from pathlib import Path

mode = os.environ.get("FAKE_DSH_MODE", "ok")
# Consume the task; a real headless run reads stdin when "-" is used.
sys.stdin.read()
sid = os.environ.get("FAKE_DSH_SESSION_ID") or ("session-fake-" + uuid.uuid4().hex[:12])
home = Path(os.environ.get("DSH_HOME") or (Path.home() / ".dsh"))
session_dir = home / "sessions" / "--fake--" / sid
session_dir.mkdir(parents=True, exist_ok=True)
header = {
    "type": "session",
    "version": 4,
    "id": sid,
    "createdAt": int(time.time() * 1000),
    "cwd": os.getcwd(),
    "isSeeded": False,
    "delegationDepth": 1 if mode == "depth1" else 0,
}
if mode == "depth1":
    header["origin"] = "subagent"
    header["parentSession"] = "session-parent-fixture"
(session_dir / "session.v4.jsonl").write_text(json.dumps(header) + "\n", encoding="utf-8")
print(json.dumps({"type": "session", "sessionId": sid, "cwd": os.getcwd()}), flush=True)
if mode == "subagent":
    print(json.dumps({"type": "tool_call", "callId": "c1", "tool": "subagent", "input": {"task": "nested"}}), flush=True)
if mode == "nestedfan":
    print(json.dumps({"type": "tool_call", "callId": "c2", "tool": "bash", "input": {"command": "dsh --profile headless --json -"}}), flush=True)
usage = {"inputTokens": 10, "outputTokens": 5, "totalTokens": 15}
if mode == "tokens":
    usage = {"inputTokens": 500, "outputTokens": 500, "totalTokens": 1000}
print(json.dumps({"type": "status", "phase": "step_end", "turn": 1, "step": 1, "usage": usage}), flush=True)
if mode != "nofinal":
    print(json.dumps({"type": "final", "sessionId": sid, "reason": {"kind": "completed"}, "text": "OK"}), flush=True)
'''


def cmd_selftest(args: argparse.Namespace) -> int:
    base = Path(__file__).resolve()
    cases: list[str] = []
    import tempfile

    with tempfile.TemporaryDirectory(prefix="pf_dsh_session_") as tmp:
        temp = Path(tmp)
        home = temp / "dsh-home"
        home.mkdir()
        fake = temp / "fake_dsh.py"
        fake.write_text(FAKE_DSH, encoding="utf-8")
        cwd = temp / "workspace"
        cwd.mkdir()
        prompt = temp / "prompt.md"
        prompt.write_text("fixture prompt only\n", encoding="utf-8")
        base_env = dict(os.environ)
        base_env.update(
            {
                "DSH_HOME": str(home),
                "DSH_CLI": f"{sys.executable} {fake}",
                "DSH_HEADLESS_PROVIDER": "default",
            }
        )

        def run(cli: list[str], env: dict | None = None, expect: int | None = None) -> subprocess.CompletedProcess:
            proc = subprocess.run(
                [sys.executable, str(base), *cli],
                capture_output=True,
                text=True,
                timeout=60,
                env=env or base_env,
            )
            if expect is not None and proc.returncode != expect:
                raise AssertionError(
                    f"dsh_session {' '.join(cli)} expected {expect}, got {proc.returncode}\n"
                    f"stdout: {proc.stdout[:2000]}\nstderr: {proc.stderr[:1000]}"
                )
            return proc

        def launch_case(name: str, mode: str, max_tokens: int = 1000, max_tool_calls: int = 5) -> tuple[dict, int, Path]:
            evidence = temp / "evidence" / f"{name}.json"
            env = dict(base_env, FAKE_DSH_MODE=mode)
            payload = run(
                [
                    "launch",
                    "--prompt-file",
                    str(prompt),
                    "--cwd",
                    str(cwd),
                    "--evidence",
                    str(evidence),
                    "--label",
                    name,
                    "--attempt",
                    "1",
                    "--provider",
                    "default",
                    "--max-tokens",
                    str(max_tokens),
                    "--max-tool-calls",
                    str(max_tool_calls),
                    "--max-seconds",
                    "30",
                    "--json",
                ],
                env=env,
            )
            return json.loads(payload.stdout), payload.returncode, evidence

        payload, code, evidence = launch_case("ok", "ok")
        assert code == 0 and payload["ok"] and payload["launch_verified"], payload
        assert payload["session_id"] and payload["header_verified"] is True, payload
        evidence_data = json.loads(evidence.read_text(encoding="utf-8"))
        assert evidence_data["header"]["delegationDepth"] == 0, evidence_data["header"]
        assert evidence_data["tool_calls"] == 0 and evidence_data["tokens"]["total"] == 15, evidence_data
        verify = run(["verify", "--evidence", str(evidence), "--json"])
        assert verify.returncode == 0 and json.loads(verify.stdout)["ok"], verify.stdout + verify.stderr
        cases.append("launch starts a new top-level session, verifies delegationDepth=0, tokens/tool counts, and verify passes")

        payload, code, evidence = launch_case("subagent", "subagent")
        assert code == 1 and not payload["ok"], payload
        assert any("banned nested-agent tools" in item for item in payload["violations"]), payload
        assert run(["verify", "--evidence", str(evidence), "--json"]).returncode == 1
        cases.append("a worker calling a banned nested-agent tool is rejected")

        payload, code, evidence = launch_case("nestedfan", "nestedfan")
        assert code == 1 and any("nested DSH session command" in item for item in payload["violations"]), payload
        cases.append("a worker running another DSH session command is rejected")

        payload, code, evidence = launch_case("depth1", "depth1")
        assert code == 1 and not payload["ok"], payload
        assert payload["header_verified"] is False, payload
        assert run(["verify", "--evidence", str(evidence), "--json"]).returncode == 1
        cases.append("a session with delegationDepth=1 (subagent) fails top-level verification")

        payload, code, evidence = launch_case("nofinal", "nofinal")
        assert code == 1 and not payload["ok"], payload
        assert any("without a final event" in item for item in payload["violations"]), payload
        cases.append("a stream ending without a final event is rejected")

        payload, code, evidence = launch_case("tokens", "tokens", max_tokens=10)
        assert code == 1 and any("token budget exceeded" in item for item in payload["violations"]), payload
        cases.append("a worker exceeding the token budget is terminated and rejected")

        # Re-verification must fail if the persisted top-level proof disappears.
        evidence = temp / "evidence" / "ok.json"
        session_id = json.loads(evidence.read_text(encoding="utf-8"))["session_id"]
        for header_dir in home.glob(f"sessions/*/{session_id}"):
            if header_dir.is_dir():
                shutil.rmtree(header_dir)
        assert run(["verify", "--evidence", str(evidence), "--json"]).returncode == 1
        cases.append("verify fails when the persisted session header cannot be found")

    print(json.dumps({"ok": True, "cases": cases, "count": len(cases)}, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Launch/verify real DSH top-level worker sessions for ORCH/MESH orchestration.",
        epilog="See mesh/PROTOCOL.md and modules/12-subsystems.md for the session contract.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="emit JSON instead of human-readable text")

    p = sub.add_parser("doctor", parents=[common], help="show DSH CLI/provider/overlay resolution without starting a model")
    p.add_argument("--provider", default="auto", help="auto | default | opencode-go")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("launch", parents=[common], help="launch one new top-level DSH headless session and write evidence")
    p.add_argument("--prompt-file", required=True)
    p.add_argument("--cwd", required=True)
    p.add_argument("--evidence", required=True)
    p.add_argument("--label", required=True)
    p.add_argument("--attempt", type=int, default=1)
    p.add_argument("--profile", default="headless")
    p.add_argument("--permission-mode", default="workspace-write")
    p.add_argument("--provider", default="auto", help="auto | default | opencode-go")
    p.add_argument("--max-tokens", type=int, default=None)
    p.add_argument("--max-tool-calls", type=int, default=None)
    p.add_argument("--max-seconds", type=int, default=None)
    p.set_defaults(func=cmd_launch)

    p = sub.add_parser("verify", parents=[common], help="re-verify launch evidence, raw log and top-level session header")
    p.add_argument("--evidence", required=True)
    p.add_argument("--allow-incomplete", action="store_true", help="accept a final non-completed turn (for failed attempts)")
    p.add_argument("--expect-label", help="require evidence.label to equal this session id")
    p.add_argument("--expect-attempt", type=int, help="require evidence.attempt to equal this attempt number")
    p.add_argument("--expect-max-tokens", type=int, help="require evidence budget.max_tokens to match the plan")
    p.add_argument("--expect-max-tool-calls", type=int, help="require evidence budget.max_tool_calls to match the plan")
    p.add_argument("--expect-max-seconds", type=int, help="require evidence budget.max_seconds to match the plan")
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("selftest", help="run fake-DSH positive/negative fixtures in a temp directory")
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
