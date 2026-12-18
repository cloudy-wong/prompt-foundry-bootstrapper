#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Recursive Evolver (RMP-RE) 子系统控制器。

把一个提示词/工作流当作可解析的槽位集合，在冻结的交付物判据下做
“单槽位补丁 → 机械门 → 评审记录 → 内容哈希评分 → 成本守卫 → 哈希链账本”
的受约束迭代。所有确定性判定（C0/C1、不变式、哈希、评分聚合、成本阈值、
归档校验）都在本脚本里完成；模型只提交契约、初稿、单槽位补丁和 C2/C3 评审。

用法（在 Prompt Foundry 根目录）：
  python recursive-evolver/checks/evolve_run.py --help
  python recursive-evolver/checks/evolve_run.py init --slug <slug>
  python recursive-evolver/checks/evolve_run.py spec import --file spec.json
  python recursive-evolver/checks/evolve_run.py spec audit
  python recursive-evolver/checks/evolve_run.py spec derive
  python recursive-evolver/checks/evolve_run.py spec freeze --confirm --evidence "<依据>"
  python recursive-evolver/checks/evolve_run.py baseline --file p0.json
  python recursive-evolver/checks/evolve_run.py p0-ack --evidence "<依据>"
  python recursive-evolver/checks/evolve_run.py record --json '<record>'
  python recursive-evolver/checks/evolve_run.py score --write
  python recursive-evolver/checks/evolve_run.py apply --slot NAME --file slot.json
  python recursive-evolver/checks/evolve_run.py check
  python recursive-evolver/checks/evolve_run.py diff
  python recursive-evolver/checks/evolve_run.py cost check
  python recursive-evolver/checks/evolve_run.py cost ack --evidence "<依据>"
  python recursive-evolver/checks/evolve_run.py verify
  python recursive-evolver/checks/evolve_run.py history
  python recursive-evolver/checks/evolve_run.py archive
  python recursive-evolver/checks/evolve_run.py selftest

默认工作区为 foundry-run/<slug>/evolution/；也可用 --workspace DIR 指定，
或用 --slug SLUG 选中对应工作区。

退出码：0 成功/通过；1 被机械门或校验拒绝；2 用法/输入错误；
        3 判据/P0 未确认、冻结锁漂移或未冻结；4 成本守卫暂停。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

PF_ROOT = Path(__file__).resolve().parents[2]
KIT_ROOT = Path(__file__).resolve().parents[1]
ACTIVE_FILE = KIT_ROOT / ".state" / "active.json"

LOCK_FILES = [
    "output-spec.json",
    "criteria.json",
    "schema.json",
    "invariants.json",
    "config.json",
    "cost-limits.json",
]

ROLES = ("text", "input_decl", "procedure", "output_decl", "rules")
ROLE_MEMBER = {
    "text": "text",
    "input_decl": "vars",
    "procedure": "steps",
    "output_decl": "schema",
    "rules": "rules",
}
DEFAULT_MULTI = {"text": True, "input_decl": False, "procedure": False, "output_decl": False, "rules": True}
DEFAULT_MIN = {"text": 1, "input_decl": 0, "procedure": 1, "output_decl": 1, "rules": 0}
BASE_AFFECTS = {
    "text": ["procedure", "output_decl"],
    "input_decl": ["procedure", "output_decl", "rules"],
    "procedure": ["output_decl", "rules"],
    "output_decl": ["rules"],
    "rules": [],
}

DEFAULT_SCHEMA = {
    "version": 1,
    "roles": {r: {"multi": DEFAULT_MULTI[r], "min": DEFAULT_MIN[r]} for r in ROLES},
    "slots": {
        "Task": "text",
        "Inputs": "input_decl",
        "Procedure": "procedure",
        "Output": "output_decl",
        "Checks": "rules",
    },
    "affects": {},
}

DEFAULT_INVARIANTS = {
    "version": 1,
    "invariants": [
        {"id": "i1", "name": "槽位集合与槽位表一致", "kind": "slot_set"},
        {"id": "i2", "name": "每个输出字段都有步骤产出", "kind": "output_covered"},
        {"id": "i3", "name": "不存在未声明的输入变量", "kind": "vars_defined"},
        {"id": "i4", "name": "提示词总长不超过上限", "kind": "max_chars", "value": 4000},
        {"id": "i5", "name": "不出现占位符", "kind": "no_placeholder", "pattern": "TODO|待补充|TBD|XXX"},
    ],
}

DEFAULT_LIMITS = {
    "prompt_chars": 8000,
    "prompt_growth": 0.5,
    "payload_ratio": 0.9,
    "p2": 0.8,
    "records_per_round": 30,
    "no_improve_streak": 2,
}

DEFAULT_CONFIG = {
    "version": 1,
    "budget": None,
    "calibration_period": 5,
    "global_period": 5,
    "tie_epsilon": 0.02,
    "locality_mu": 1,
    "min_coverage": 0.8,
    "max_rounds": 30,
}

TYPES = {"text", "string", "number", "integer", "boolean", "array", "object", "enum"}
CARRIERS = {"markdown", "json", "code", "table", "prose", "text"}
MEASURES = {"chars", "words", "lines", "sections"}
OPS = {"<=", ">=", "=="}
JUDGES = {"program", "model", "exec"}
TOKEN_RE = re.compile(r"\{([A-Za-z_][A-Za-z0-9_.\-]*)\}")
INVARIANT_KINDS = {"slot_set", "output_covered", "vars_defined", "max_chars", "no_placeholder"}
PASS_WORDS = {"pass", "ok", "true", "1", "yes"}
FAIL_WORDS = {"fail", "reject", "rejected", "false", "0", "no"}


class EvolveError(Exception):
    def __init__(self, message, code=1, payload=None):
        super().__init__(message)
        self.code = code
        self.payload = payload or {}


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def canon(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha16(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def obj_hash(obj):
    return sha16(canon(obj))


def file_hash(path):
    return sha16(Path(path).read_text(encoding="utf-8"))


def emit(obj):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    sys.stdout.write(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise EvolveError("缺少 %s" % Path(path).name, 2)
    except json.JSONDecodeError as exc:
        raise EvolveError("%s JSON 语法错误：%s" % (Path(path).name, exc), 1)


def read_json_optional(path):
    path = Path(path)
    if not path.exists():
        return None
    return read_json(path)


def write_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def read_jsonl(path, strict=True):
    path = Path(path)
    if not path.exists():
        return []
    rows = []
    for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            if strict:
                raise EvolveError("%s 第 %d 行不是合法 JSON：%s" % (path.name, lineno, exc), 1)
            continue
        if not isinstance(row, dict):
            if strict:
                raise EvolveError("%s 第 %d 行不是对象" % (path.name, lineno), 1)
            continue
        rows.append(row)
    return rows


def append_jsonl(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(obj, ensure_ascii=False, sort_keys=True) + "\n")


def flag_value(args, name, default=None):
    for i, a in enumerate(args):
        if a == name and i + 1 < len(args):
            return args[i + 1]
        if a.startswith(name + "="):
            return a.split("=", 1)[1]
    return default


def has_flag(args, name):
    return any(a == name or a.startswith(name + "=") for a in args)


def positional(args):
    return [a for a in args if not a.startswith("-")]


# ------------------------------------------------------------------ schema


def normalize_schema(raw):
    slots = raw.get("slots") or {}
    roles = {}
    for r in ROLES:
        cfg = (raw.get("roles") or {}).get(r) or {}
        roles[r] = {
            "multi": bool(cfg.get("multi", DEFAULT_MULTI[r])),
            "min": int(cfg.get("min", DEFAULT_MIN[r])),
            "members": ROLE_MEMBER[r],
        }
    return {
        "version": raw.get("version", 1),
        "roles": roles,
        "slots": dict(slots),
        "affects": dict(raw.get("affects") or {}),
    }


def schema_problems(sch):
    out = []
    slots = sch.get("slots") or {}
    if not slots:
        out.append({"code": "S.NO_SLOTS", "span": "slots", "msg": "槽位表为空"})
    for name, role in slots.items():
        if role not in sch["roles"]:
            out.append({"code": "S.ROLE_UNKNOWN", "span": "slots.%s" % name, "msg": "未知角色：%s" % role})
    counts = {}
    for _name, role in slots.items():
        counts[role] = counts.get(role, 0) + 1
    for role, cfg in sch["roles"].items():
        n = counts.get(role, 0)
        if n and not cfg["multi"] and n > 1:
            out.append({"code": "S.ROLE_MULTI", "span": "slots", "msg": "角色 %s 只允许一个槽位，实际 %d 个" % (role, n)})
        if n < cfg["min"]:
            out.append({"code": "S.ROLE_MIN", "span": "slots", "msg": "角色 %s 至少需要 %d 个槽位，实际 %d 个" % (role, cfg["min"], n)})
    for src, dst in (sch.get("affects") or {}).items():
        if src not in slots:
            out.append({"code": "S.AFFECTS_SRC", "span": "affects.%s" % src, "msg": "affects 的键不是已声明槽位"})
        if not isinstance(dst, list):
            out.append({"code": "S.AFFECTS_DST", "span": "affects.%s" % src, "msg": "affects 目标必须是槽位名数组"})
            continue
        for d in dst:
            if d not in slots:
                out.append({"code": "S.AFFECTS_DST", "span": "affects.%s" % src, "msg": "目标不是已声明槽位：%s" % d})
    return out


def load_schema(ws):
    raw = read_json(ws / "schema.json")
    if not isinstance(raw, dict):
        raise EvolveError("schema.json 根节点必须是对象", 1)
    sch = normalize_schema(raw)
    problems = schema_problems(sch)
    if problems:
        raise EvolveError("槽位表不合法", 1, {"problems": problems})
    return sch


def slot_names(sch):
    return list((sch.get("slots") or {}).keys())


def role_of(sch, name):
    return (sch.get("slots") or {}).get(name, "")


def names_of_role(sch, role):
    return [n for n, r in (sch.get("slots") or {}).items() if r == role]


def schema_deps(sch):
    out = {}
    for name in slot_names(sch):
        role = role_of(sch, name)
        targets = []
        for r in BASE_AFFECTS.get(role, []):
            targets.extend(names_of_role(sch, r))
        if name in (sch.get("affects") or {}):
            targets = list(sch["affects"][name])
        out[name] = [t for t in dict.fromkeys(targets) if t != name and t in slot_names(sch)]
    return out


# ------------------------------------------------------------------ C0/C1


def _rej(code, span, msg):
    return {"code": code, "span": span, "msg": msg}


def _extra(obj, span, allowed, warnings):
    for k in sorted(set(obj) - allowed):
        warnings.append(_rej("W0.UNKNOWN_KEY", "%s.%s" % (span, k), "未知成员，已忽略"))


def _check_text(v, span, rejects, warnings):
    _extra(v, span, {"text"}, warnings)
    t = v.get("text")
    if not isinstance(t, str) or not t.strip():
        rejects.append(_rej("C0.TEXT_BODY", "%s.text" % span, "必须是非空字符串"))


def _check_input_decl(v, span, rejects, warnings):
    _extra(v, span, {"vars"}, warnings)
    vs = v.get("vars")
    if not isinstance(vs, dict):
        rejects.append(_rej("C0.INPUT_VARS", "%s.vars" % span, "必须是对象"))
        return
    for name, d in vs.items():
        s = "%s.vars.%s" % (span, name)
        if not isinstance(d, dict):
            rejects.append(_rej("C0.INPUT_ENTRY", s, "必须是对象"))
            continue
        _extra(d, s, {"type", "required", "desc"}, warnings)
        if d.get("type") not in TYPES:
            rejects.append(_rej("C0.TYPE", "%s.type" % s, "类型须为 %s 之一" % sorted(TYPES)))
        if not isinstance(d.get("required"), bool):
            rejects.append(_rej("C0.INPUT_ENTRY", "%s.required" % s, "必须是布尔值"))
        if not isinstance(d.get("desc"), str) or not d["desc"].strip():
            rejects.append(_rej("C0.INPUT_ENTRY", "%s.desc" % s, "必须是非空字符串"))


def _check_procedure(v, span, rejects, warnings):
    _extra(v, span, {"steps"}, warnings)
    steps = v.get("steps")
    if not isinstance(steps, list) or not steps:
        rejects.append(_rej("C0.STEPS", "%s.steps" % span, "必须是非空数组"))
        return
    seen = set()
    for i, st in enumerate(steps):
        s = "%s.steps[%d]" % (span, i)
        if not isinstance(st, dict):
            rejects.append(_rej("C0.STEP", s, "必须是对象"))
            continue
        _extra(st, s, {"id", "text", "uses", "produces"}, warnings)
        sid = st.get("id")
        if not isinstance(sid, str) or not sid.strip():
            rejects.append(_rej("C0.STEP_ID", "%s.id" % s, "必须是非空字符串"))
        elif sid in seen:
            rejects.append(_rej("C0.STEP_ID_DUP", "%s.id" % s, "id 重复：%s" % sid))
        else:
            seen.add(sid)
        if not isinstance(st.get("text"), str) or not st["text"].strip():
            rejects.append(_rej("C0.STEP_TEXT", "%s.text" % s, "必须是非空字符串"))
        for key in ("uses", "produces"):
            val = st.get(key)
            if not isinstance(val, list) or any(not isinstance(x, str) for x in val):
                rejects.append(_rej("C0.STEP_LIST", "%s.%s" % (s, key), "必须是字符串数组"))


def _check_output_decl(v, span, rejects, warnings):
    _extra(v, span, {"schema"}, warnings)
    sc = v.get("schema")
    if not isinstance(sc, dict) or not sc:
        rejects.append(_rej("C0.OUTPUT_SCHEMA", "%s.schema" % span, "必须是非空对象"))
        return
    for name, d in sc.items():
        s = "%s.schema.%s" % (span, name)
        if not isinstance(d, dict):
            rejects.append(_rej("C0.OUTPUT_FIELD", s, "必须是对象"))
            continue
        _extra(d, s, {"type", "desc"}, warnings)
        if d.get("type") not in TYPES:
            rejects.append(_rej("C0.TYPE", "%s.type" % s, "类型须为 %s 之一" % sorted(TYPES)))
        if not isinstance(d.get("desc"), str) or not d["desc"].strip():
            rejects.append(_rej("C0.OUTPUT_FIELD", "%s.desc" % s, "必须是非空字符串"))


def _check_rules(v, span, rejects, warnings):
    _extra(v, span, {"rules"}, warnings)
    rs = v.get("rules")
    if not isinstance(rs, list) or not rs:
        rejects.append(_rej("C0.RULES", "%s.rules" % span, "必须是非空数组"))
        return
    for i, r in enumerate(rs):
        if not isinstance(r, str) or not r.strip():
            rejects.append(_rej("C0.RULE", "%s.rules[%d]" % (span, i), "必须是非空字符串"))


ROLE_CHECKS = {
    "text": _check_text,
    "input_decl": _check_input_decl,
    "procedure": _check_procedure,
    "output_decl": _check_output_decl,
    "rules": _check_rules,
}


def c0(p, sch):
    rejects = []
    warnings = []
    if not isinstance(p, dict):
        return [_rej("C0.ROOT", "$", "提示词根节点必须是对象")], warnings
    for k in sorted(set(p) - {"meta", "slots"}):
        warnings.append(_rej("W0.TOP_UNKNOWN", k, "未知的顶层键，已忽略"))
    if "slots" not in p:
        return [_rej("C0.SLOT_SET", "$", "缺少 slots")], warnings
    slots = p.get("slots")
    if not isinstance(slots, dict):
        return [_rej("C0.SLOT_SET", "slots", "必须是对象")], warnings
    declared = slot_names(sch)
    got, want = set(slots), set(declared)
    for k in sorted(want - got):
        rejects.append(_rej("C0.SLOT_MISSING", "slots.%s" % k, "缺少槽位表声明的槽位"))
    for k in sorted(got - want):
        rejects.append(_rej("C0.SLOT_EXTRA", "slots.%s" % k, "未在槽位表声明（改结构须显式改 schema.json）"))
    for name in [n for n in declared if n in slots]:
        role = role_of(sch, name)
        fn = ROLE_CHECKS.get(role)
        span = "slots.%s" % name
        if fn is None:
            rejects.append(_rej("C0.ROLE_UNKNOWN", span, "角色未知：%s" % role))
            continue
        v = slots[name]
        if not isinstance(v, dict):
            rejects.append(_rej("C0.SHAPE", span, "槽位必须是对象"))
            continue
        fn(v, span, rejects, warnings)
    return rejects, warnings


def _role_slot(p, sch, role):
    names = [n for n in names_of_role(sch, role) if n in p.get("slots", {})]
    return p["slots"][names[0]] if names else None


def _iter_texts(p, sch):
    for name in slot_names(sch):
        if name not in p.get("slots", {}):
            continue
        role = role_of(sch, name)
        v = p["slots"][name]
        if not isinstance(v, dict):
            continue
        if role == "text" and isinstance(v.get("text"), str):
            yield "slots.%s.text" % name, v["text"]
        elif role == "rules" and isinstance(v.get("rules"), list):
            for i, r in enumerate(v["rules"]):
                if isinstance(r, str):
                    yield "slots.%s.rules[%d]" % (name, i), r
        elif role == "input_decl" and isinstance(v.get("vars"), dict):
            for k, d in v["vars"].items():
                if isinstance(d, dict) and isinstance(d.get("desc"), str):
                    yield "slots.%s.vars.%s.desc" % (name, k), d["desc"]
        elif role == "output_decl" and isinstance(v.get("schema"), dict):
            for k, d in v["schema"].items():
                if isinstance(d, dict) and isinstance(d.get("desc"), str):
                    yield "slots.%s.schema.%s.desc" % (name, k), d["desc"]


def c1(p, sch):
    rejects = []
    warnings = []
    in_decl = _role_slot(p, sch, "input_decl")
    out_decl = _role_slot(p, sch, "output_decl")
    proc = _role_slot(p, sch, "procedure")
    vars_ = set(in_decl.get("vars") or {}) if isinstance(in_decl, dict) else set()
    fields = set(out_decl.get("schema") or {}) if isinstance(out_decl, dict) else set()
    steps = proc.get("steps") if isinstance(proc, dict) and isinstance(proc.get("steps"), list) else []
    order = {}
    produced_all = set()
    for i, st in enumerate(steps):
        if not isinstance(st, dict):
            continue
        span = "steps[%d].produces" % i
        for tok in st.get("produces") or []:
            if not isinstance(tok, str):
                continue
            if not tok.startswith("out."):
                rejects.append(_rej("C1.PRODUCES_FORM", span, "产出须写成 out.<字段>，实际：%s" % tok))
                continue
            f = tok[4:]
            if f not in fields:
                rejects.append(_rej("C1.PRODUCES_UNKNOWN", span, "输出槽位未声明字段：%s" % f))
            else:
                produced_all.add(f)
                order.setdefault(f, i)
    used = set()
    for i, st in enumerate(steps):
        if not isinstance(st, dict):
            continue
        for u in st.get("uses") or []:
            if not isinstance(u, str):
                continue
            span = "steps[%d].uses" % i
            if u.startswith("out."):
                f = u[4:]
                if f not in fields:
                    rejects.append(_rej("C1.PRODUCES_UNKNOWN", span, "输出槽位未声明字段：%s" % f))
                elif order.get(f, 0) >= i:
                    rejects.append(_rej("C1.DEP_ORDER", span, "字段 %s 在第 %d 步才产出" % (f, order.get(f, 0) + 1)))
            elif u not in vars_:
                rejects.append(_rej("C1.VAR_UNDEFINED", span, "未声明的输入变量：%s" % u))
            else:
                used.add(u)
        text = st.get("text")
        if not isinstance(text, str):
            continue
        span = "steps[%d].text" % i
        for tok in TOKEN_RE.findall(text):
            if tok.startswith("out."):
                f = tok[4:]
                if f not in fields:
                    rejects.append(_rej("C1.PRODUCES_UNKNOWN", span, "输出槽位未声明字段：%s" % f))
                elif order.get(f, 0) >= i:
                    rejects.append(_rej("C1.DEP_ORDER", span, "字段 %s 在第 %d 步才产出" % (f, order.get(f, 0) + 1)))
            elif tok not in vars_:
                rejects.append(_rej("C1.VAR_UNDEFINED", span, "未声明的输入变量：%s" % tok))
            else:
                used.add(tok)
    for span, text in _iter_texts(p, sch):
        for tok in TOKEN_RE.findall(text):
            if tok.startswith("out."):
                if tok[4:] not in fields:
                    rejects.append(_rej("C1.PRODUCES_UNKNOWN", span, "输出槽位未声明字段：%s" % tok[4:]))
            elif tok not in vars_:
                rejects.append(_rej("C1.VAR_UNDEFINED", span, "未声明的输入变量：%s" % tok))
            else:
                used.add(tok)
    for f in sorted(fields - produced_all):
        rejects.append(_rej("C1.OUTPUT_UNPRODUCED", "out.%s" % f, "没有任何步骤产出该字段"))
    for v in sorted(vars_ - used):
        warnings.append(_rej("W1.VAR_ORPHAN", "vars.%s" % v, "声明了但从未使用"))
    return rejects, warnings


def prompt_stats(p, sch):
    in_decl = _role_slot(p, sch, "input_decl")
    out_decl = _role_slot(p, sch, "output_decl")
    proc = _role_slot(p, sch, "procedure")
    return {
        "chars": len(canon(p)),
        "slots": len(p.get("slots") or {}),
        "vars": len((in_decl or {}).get("vars") or {}) if isinstance(in_decl, dict) else 0,
        "steps": len((proc or {}).get("steps") or []) if isinstance(proc, dict) else 0,
        "fields": len((out_decl or {}).get("schema") or {}) if isinstance(out_decl, dict) else 0,
    }


def validate_prompt(p, sch):
    if not isinstance(p, dict):
        return {"ok": False, "level": "ERR", "rejects": [_rej("E.ROOT", "$", "根节点必须是对象")], "warnings": [], "stats": None}
    rejects, warnings = c0(p, sch)
    level = "C0"
    if not rejects:
        r2, w2 = c1(p, sch)
        warnings += w2
        rejects = r2
        level = "C1" if rejects else "PASS"
    return {
        "ok": not rejects,
        "level": level,
        "rejects": rejects,
        "warnings": warnings,
        "stats": prompt_stats(p, sch) if level != "C0" else None,
    }


# ------------------------------------------------------------------ invariants


def invariants_problems(data):
    out = []
    if not isinstance(data, dict) or not isinstance(data.get("invariants"), list):
        return ["invariants.json 必须是 {version, invariants:[...]}"]
    for i, inv in enumerate(data["invariants"]):
        if not isinstance(inv, dict):
            out.append("invariants[%d] 必须是对象" % i)
            continue
        if not isinstance(inv.get("id"), str) or not inv.get("id"):
            out.append("invariants[%d] 缺少 id" % i)
        kind = inv.get("kind")
        if kind not in INVARIANT_KINDS:
            out.append("invariants[%d] 未知 kind：%s" % (i, kind))
        if kind == "max_chars" and not isinstance(inv.get("value"), (int, float)):
            out.append("invariants[%d] max_chars 需要数值 value" % i)
        if kind == "no_placeholder":
            try:
                re.compile(inv.get("pattern", ""))
            except re.error as exc:
                out.append("invariants[%d] pattern 无法编译：%s" % (i, exc))
    return out


def load_invariants(ws):
    raw = read_json(ws / "invariants.json")
    probs = invariants_problems(raw)
    if probs:
        raise EvolveError("不变式定义不合法", 1, {"problems": probs})
    return raw


def _strings(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for v in node.values():
            yield from _strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from _strings(v)


def evaluate_invariants(p, sch, inv_data):
    out = {}
    codes_c1 = set()
    try:
        res = validate_prompt(p, sch)
        if res["level"] in ("C1", "C0"):
            codes_c1 = {r.get("code") for r in res["rejects"]}
    except Exception:  # noqa: BLE001
        codes_c1 = set()
    for inv in inv_data.get("invariants", []):
        iid = inv.get("id", "?")
        kind = inv.get("kind")
        ok, detail = False, "未知类型"
        if kind == "slot_set":
            want = set(slot_names(sch))
            got = set((p.get("slots") or {}).keys()) if isinstance(p, dict) else set()
            ok = want == got
            detail = "一致" if ok else "多出 %s，缺失 %s" % (sorted(got - want), sorted(want - got))
        elif kind == "output_covered":
            ok = "C1.OUTPUT_UNPRODUCED" not in codes_c1
            detail = "全部被产出" if ok else "存在无人产出的输出字段"
        elif kind == "vars_defined":
            ok = "C1.VAR_UNDEFINED" not in codes_c1
            detail = "无未声明变量" if ok else "存在未声明的输入变量"
        elif kind == "max_chars":
            limit = inv.get("value", 4000)
            n = len(canon(p))
            ok = n <= limit
            detail = "%d / %d" % (n, limit)
        elif kind == "no_placeholder":
            pat = inv.get("pattern", "")
            try:
                rx = re.compile(pat)
            except re.error as exc:
                out[iid] = {"ok": False, "detail": "正则无法编译：%s" % exc}
                continue
            hits = [s[:40] for s in _strings(p) if rx.search(s)]
            ok = not hits
            detail = "未出现" if ok else "命中 %d 处：%s" % (len(hits), hits[:3])
        out[iid] = {"ok": ok, "detail": detail}
    return out


def invariant_regressions(before, after, sch, inv_data):
    b = evaluate_invariants(before, sch, inv_data)
    a = evaluate_invariants(after, sch, inv_data)
    bad = []
    for iid, res in b.items():
        if res.get("ok") and not a.get(iid, {}).get("ok", True):
            bad.append({"id": iid, "detail": a[iid]["detail"], "was": res["detail"]})
    return bad


# ------------------------------------------------------------------ spec


def validate_spec(s):
    errs = []
    warns = []
    if not isinstance(s, dict):
        return [_rej("Y.ROOT", "$", "契约必须是对象")], warns
    if s.get("carrier") not in CARRIERS:
        errs.append(_rej("Y.CARRIER", "carrier", "载体须为 %s 之一" % sorted(CARRIERS)))
    if not isinstance(s.get("sections", []), list):
        errs.append(_rej("Y.SECTIONS", "sections", "必须是字符串数组"))
    for key in ("include", "exclude"):
        arr = s.get(key, [])
        if not isinstance(arr, list):
            errs.append(_rej("Y.LIST", key, "必须是数组"))
            continue
        for i, c in enumerate(arr):
            span = "%s[%d]" % (key, i)
            if not isinstance(c, dict):
                errs.append(_rej("Y.CLAUSE", span, "必须是对象"))
                continue
            if not c.get("name"):
                errs.append(_rej("Y.CLAUSE", "%s.name" % span, "缺少 name"))
            pat = c.get("pattern")
            if not isinstance(pat, str) or not pat:
                errs.append(_rej("Y.CLAUSE", "%s.pattern" % span, "缺少 pattern"))
                continue
            try:
                re.compile(pat)
            except re.error as exc:
                errs.append(_rej("Y.REGEX", "%s.pattern" % span, "正则无法编译：%s" % exc))
    measures = s.get("measures", [])
    if not isinstance(measures, list):
        errs.append(_rej("Y.LIST", "measures", "必须是数组"))
        measures = []
    for i, m in enumerate(measures):
        span = "measures[%d]" % i
        if not isinstance(m, dict):
            errs.append(_rej("Y.CLAUSE", span, "必须是对象"))
            continue
        if m.get("name") not in MEASURES:
            errs.append(_rej("Y.MEASURE", "%s.name" % span, "须为 %s 之一" % sorted(MEASURES)))
        if m.get("op") not in OPS:
            errs.append(_rej("Y.MEASURE", "%s.op" % span, "须为 %s 之一" % sorted(OPS)))
        if not isinstance(m.get("value"), (int, float)):
            errs.append(_rej("Y.MEASURE", "%s.value" % span, "必须是数值"))
    total = (
        len(s.get("sections", []) or [])
        + len(s.get("include", []) or [])
        + len(s.get("exclude", []) or [])
        + len(measures)
    )
    if total == 0:
        errs.append(_rej("Y.EMPTY", "$", "契约里没有任何可检条款，等于没定义交付物"))
    if not (s.get("exclude") or []):
        warns.append(_rej("WY.NO_EXCLUDE", "exclude", "没有禁含条款，存在 Goodhart 风险"))
    return errs, warns


def derive_criteria(s):
    crit = []
    n = 0

    def add(name, clause, weight):
        nonlocal n
        n += 1
        crit.append(
            {
                "id": "c%d" % n,
                "name": name,
                "clause": clause,
                "judge_artifact": "program",
                "judge_prompt": "model",
                "weight": weight,
                "provisional": True,
                "support": None,
            }
        )

    for i, sec in enumerate(s.get("sections", []) or []):
        add("交付物含章节「%s」" % sec, "sections[%d]" % i, 1)
    for i, c in enumerate(s.get("include", []) or []):
        add(c.get("name", ""), "include[%d]" % i, c.get("weight", 1))
    for i, c in enumerate(s.get("exclude", []) or []):
        add(c.get("name", ""), "exclude[%d]" % i, c.get("weight", 1))
    for i, m in enumerate(s.get("measures", []) or []):
        add("%s %s %s" % (m.get("name"), m.get("op"), m.get("value")), "measures[%d]" % i, m.get("weight", 1))
    total = sum(c["weight"] for c in crit) or 1
    for c in crit:
        c["weight"] = round(c["weight"] / total, 4)
    return {
        "version": 1,
        "frozen": False,
        "source": "derived",
        "spec": "output-spec.json",
        "spec_hash": obj_hash(s),
        "criteria": crit,
    }


def rho_c0(criteria):
    cs = (criteria or {}).get("criteria", [])
    total = sum(c.get("weight", 0) for c in cs) or 1
    mech = sum(c.get("weight", 0) for c in cs if c.get("judge_artifact") == "program")
    return round(mech / total, 4)


def _questions(verdict):
    if verdict == "REFUSE":
        return [
            "最终产物是什么载体（markdown / json / 代码 / 表格 / 散文）？",
            "合格的产物必须包含哪些部分、不允许出现什么？",
            "有没有一个你认为合格的真实样本，或一个明确不合格的样本？",
        ]
    if verdict == "DERIVED":
        return ["已按契约反推出判据草稿，请先确认 criteria.json，再冻结。"]
    if verdict == "CRITERIA_ONLY":
        return ["判据有了但没有交付物契约，建议补一份，否则结构类条款无法机检。"]
    return []


def audit_spec(spec, criteria):
    spec_errs, spec_warns = ([], [])
    if spec is not None:
        spec_errs, spec_warns = validate_spec(spec)
    issues = list(spec_errs)
    warns = list(spec_warns)
    crit_errs = []
    if criteria is not None:
        cs = criteria.get("criteria")
        if not isinstance(cs, list) or not cs:
            crit_errs.append(_rej("J.EMPTY", "criteria", "判据为空"))
            cs = []
        for i, c in enumerate(cs):
            span = "criteria[%d]" % i
            if c.get("judge_artifact") not in JUDGES:
                crit_errs.append(_rej("J.JUDGE", "%s.judge_artifact" % span, "须为 %s 之一" % sorted(JUDGES)))
            if not isinstance(c.get("weight"), (int, float)) or c.get("weight", 0) <= 0:
                crit_errs.append(_rej("J.WEIGHT", "%s.weight" % span, "权重必须为正数"))
            ref = c.get("clause")
            if ref and spec is not None:
                head = ref.split("[")[0]
                if head not in ("sections", "include", "exclude", "measures"):
                    crit_errs.append(_rej("J.CLAUSE", "%s.clause" % span, "引用不存在的条款类型：%s" % head))
            if c.get("judge_artifact") == "program" and not ref:
                crit_errs.append(_rej("J.NO_CLAUSE", span, "机械判据必须引用契约条款"))
            sup = c.get("support", None)
            if sup is not None and not (isinstance(sup, list) and all(isinstance(x, str) for x in sup)):
                crit_errs.append(_rej("J.SUPPORT", "%s.support" % span, "support 必须是槽位名数组或 null"))
    if spec is not None and criteria is not None:
        want = criteria.get("spec_hash")
        if isinstance(want, str) and want and obj_hash(spec) != want:
            crit_errs.append(_rej("J.SPEC_DRIFT", "spec_hash", "契约与判据记录的 spec_hash 不一致（契约被外部改过）"))
    issues += crit_errs
    r = rho_c0(criteria) if criteria else 0.0
    has_spec = spec is not None and not spec_errs
    has_crit = criteria is not None and not crit_errs
    if has_spec and has_crit:
        verdict = "FULL"
    elif has_spec and criteria is None:
        verdict = "DERIVED"
    elif criteria is not None and r == 0:
        verdict = "REFUSE"
        issues.append(_rej("J.NO_ANCHOR", "$", "判据里没有任何机械锚点（rho_C0 = 0）且无交付物契约"))
    elif criteria is not None and has_crit:
        verdict = "CRITERIA_ONLY"
    elif criteria is not None:
        verdict = "REFUSE"
    else:
        verdict = "REFUSE"
        issues.append(_rej("Y.MISSING", "$", "既没有交付物契约，也没有判据"))
    frozen = bool((criteria or {}).get("frozen"))
    stop_set = [c["id"] for c in (criteria or {}).get("criteria", []) if not c.get("provisional")]
    return {
        "verdict": verdict,
        "rho_C0": r,
        "frozen": frozen,
        "spec_ok": has_spec,
        "criteria_ok": has_crit,
        "stop_set": stop_set,
        "issues": issues,
        "warnings": warns,
        "questions": _questions(verdict),
    }


def measure_text(text, name):
    if name == "chars":
        return len(text)
    if name == "words":
        return len(re.findall(r"\S+", text))
    if name == "lines":
        return len([ln for ln in text.splitlines() if ln.strip()])
    if name == "sections":
        return len(re.findall(r"(?m)^#{1,6}\s+\S", text))
    raise ValueError(name)


def check_artifact(spec, criteria, text):
    rows = []
    for c in criteria.get("criteria", []):
        if c.get("judge_artifact") != "program":
            continue
        ref = c.get("clause") or ""
        head = ref.split("[")[0]
        try:
            idx = int(ref.split("[")[1].rstrip("]")) if "[" in ref else 0
        except (ValueError, IndexError):
            idx = 0
        ok = False
        detail = ""
        try:
            if head == "sections":
                name = (spec.get("sections") or [])[idx]
                ok = bool(re.search(r"(?m)^(?:#{1,6}\s*)?%s" % re.escape(name), text))
                detail = "章节「%s」%s" % (name, "存在" if ok else "缺失")
            elif head == "include":
                cl = (spec.get("include") or [])[idx]
                cnt = len(re.findall(cl["pattern"], text, flags=re.MULTILINE))
                need = cl.get("min", 1)
                ok = cnt >= need
                detail = "命中 %d 次，要求 >= %d" % (cnt, need)
            elif head == "exclude":
                cl = (spec.get("exclude") or [])[idx]
                cnt = len(re.findall(cl["pattern"], text, flags=re.MULTILINE))
                ok = cnt == 0
                detail = "命中 %d 次，要求 0" % cnt
            elif head == "measures":
                cl = (spec.get("measures") or [])[idx]
                val = measure_text(text, cl["name"])
                op, lim = cl["op"], cl["value"]
                ok = {"<=": val <= lim, ">=": val >= lim, "==": val == lim}[op]
                detail = "%s = %s，要求 %s %s" % (cl["name"], val, op, lim)
        except (IndexError, KeyError, ValueError, re.error) as exc:
            detail = "条款无法执行：%s" % exc
            ok = False
        rows.append({"id": c["id"], "name": c["name"], "ok": ok, "detail": detail, "weight": c["weight"]})
    total = sum(r["weight"] for r in rows) or 1
    score = round(sum(r["weight"] for r in rows if r["ok"]) / total, 4)
    return {"ok": all(r["ok"] for r in rows) if rows else False, "score": score, "checked": len(rows), "rows": rows}


# ------------------------------------------------------------------ index / diff


def build_index(p, sch):
    deps = schema_deps(sch)
    slots = {}
    for name in slot_names(sch):
        if name not in p.get("slots", {}):
            continue
        c = canon(p["slots"][name])
        role = role_of(sch, name)
        slots[name] = {
            "role": role,
            "hash": sha16(c),
            "chars": len(c),
            "deps": deps[name],
            "addresses": [st["id"] for st in p["slots"][name]["steps"]] if role == "procedure" else [],
        }
    return {
        "v": 2,
        "generator": "recursive-evolver/checks/evolve_run.py",
        "canonical": canon(p),
        "canonical_hash": sha16(canon(p)),
        "slots": slots,
        "deps": deps,
    }


def verify_index(p, idx, sch):
    problems = []
    if not isinstance(idx, dict):
        return ["index.json 不是对象"]
    if canon(p) != idx.get("canonical"):
        problems.append("canonical 不一致")
    for name in slot_names(sch):
        if name not in p.get("slots", {}):
            continue
        got = (idx.get("slots") or {}).get(name, {}).get("hash")
        if got != sha16(canon(p["slots"][name])):
            problems.append("槽位 %s 哈希不一致" % name)
    if idx.get("deps") != schema_deps(sch):
        problems.append("耦合图与当前 schema 不一致")
    return problems


def closure(seed, rel):
    out = set(seed)
    frontier = list(seed)
    while frontier:
        cur = frontier.pop()
        for nxt in rel.get(cur, []):
            if nxt not in out:
                out.add(nxt)
                frontier.append(nxt)
    return out


def diff_prompts(a, b, sch):
    names = [n for n in slot_names(sch) if n in a.get("slots", {}) and n in b.get("slots", {})]
    rel = schema_deps(sch)
    changed = [n for n in names if canon(a["slots"][n]) != canon(b["slots"][n])]
    affected = [n for n in names if n in closure(set(changed), rel)]

    def size(p, sel):
        return sum(len(canon(p["slots"][n])) for n in sel)

    full = size(b, names) or 1
    payload = size(b, affected)
    delta = size(b, changed)
    return {
        "changed": changed,
        "affected": affected,
        "delta_chars": delta,
        "payload_chars": payload,
        "full_chars": full,
        "payload_ratio": round(payload / full, 4),
        "local": len(changed) <= 1,
        "hashes": {n: sha16(canon(b["slots"][n])) for n in names},
    }


def snapshots(ws):
    hdir = ws / "history"
    if not hdir.exists():
        return []
    return sorted(p for p in hdir.glob("r*.json") if p.is_file())


def snapshot(ws, round_n):
    path = ws / "history" / ("r%03d.json" % round_n)
    if not path.exists():
        return None
    return read_json(path)


def current_round(ws):
    try:
        p = read_json(ws / "prompt.json")
    except EvolveError:
        return 0
    r = (p.get("meta") or {}).get("round", 0)
    return r if isinstance(r, int) and r >= 0 else 0


# ------------------------------------------------------------------ records / score


def verdict_to_score(value):
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, (int, float)):
        return 1.0 if value >= 1 else 0.0
    s = str(value or "").strip().lower()
    if s in PASS_WORDS:
        return 1.0
    if s in FAIL_WORDS:
        return 0.0
    return None


def slot_hashes(p):
    out = {}
    for name, value in (p.get("slots") or {}).items():
        out[name] = obj_hash(value)
    return out


def criteria_ids(criteria):
    return {c.get("id") for c in (criteria or {}).get("criteria", []) if c.get("id")}


def load_config(ws):
    raw = read_json_optional(ws / "config.json")
    cfg = dict(DEFAULT_CONFIG)
    if isinstance(raw, dict):
        cfg.update(raw)
    if not isinstance(cfg.get("max_rounds"), int) or cfg["max_rounds"] < 1:
        raise EvolveError("config.max_rounds 必须是正整数", 1)
    if cfg.get("budget") is not None and not isinstance(cfg.get("budget"), int):
        raise EvolveError("config.budget 必须是整数或 null", 1)
    for key in ("tie_epsilon", "min_coverage"):
        if not isinstance(cfg.get(key), (int, float)):
            raise EvolveError("config.%s 必须是数值" % key, 1)
    return cfg


def load_limits(ws):
    limits = dict(DEFAULT_LIMITS)
    raw = read_json_optional(ws / "cost-limits.json")
    if isinstance(raw, dict):
        for k, v in raw.items():
            if k in limits and isinstance(v, (int, float)):
                limits[k] = v
    return limits


def usage_totals(ledger):
    total = {"input_tokens": 0, "output_tokens": 0, "cache_read": 0, "cache_write": 0}
    for ev in ledger:
        if ev.get("event") != "usage":
            continue
        for k in total:
            v = ev.get(k)
            if isinstance(v, (int, float)):
                total[k] += int(v)
    total["total_tokens"] = total["input_tokens"] + total["output_tokens"] + total["cache_read"] + total["cache_write"]
    return total


def no_improve_streak(ledger):
    streak = 0
    for ev in reversed(ledger):
        if ev.get("event") != "score":
            continue
        if ev.get("improved") is False:
            streak += 1
        else:
            break
    return streak


def compute_score(ws, round_n=None):
    cfg = load_config(ws)
    criteria = read_json(ws / "criteria.json")
    if not criteria.get("frozen"):
        raise EvolveError("判据尚未冻结（criteria.frozen=false）；先运行 spec freeze", 2)
    cs = criteria.get("criteria", [])
    stop_set = [c for c in cs if not c.get("provisional")]
    if not stop_set:
        raise EvolveError("停机集为空：判据全是临时判据（provisional=true）", 2)
    records = read_jsonl(ws / "records.jsonl")
    ledger = read_jsonl(ws / "ledger.jsonl")
    cur_round = current_round(ws)
    if round_n is None:
        round_n = cur_round
    if round_n < 0 or round_n > cur_round:
        raise EvolveError("--round 必须在 0..%d 之间" % cur_round, 2)
    cur = snapshot(ws, round_n)
    if cur is None:
        raise EvolveError("缺少第 %d 轮快照 history/r%03d.json" % (round_n, round_n), 1)
    cur_hashes = slot_hashes(cur)
    base = snapshot(ws, 0) or cur
    base_slots = set((base.get("slots") or {}).keys())
    rows = []
    covered_w = 0.0
    weighted = 0.0
    total_w = 0.0
    missing = []
    carried = 0
    unclassified = 0
    for r in records:
        if not r.get("cid"):
            unclassified += 1
    for c in stop_set:
        cid = c.get("id")
        w = float(c.get("weight", 0) or 0)
        total_w += w
        mine = sorted(
            [r for r in records if r.get("cid") == cid and isinstance(r.get("round", 0), int) and int(r.get("round", 0)) <= round_n],
            key=lambda r: int(r.get("round", 0)),
        )
        chosen = None
        score = None
        for r in reversed(mine):
            v = verdict_to_score(r.get("verdict"))
            if v is None:
                continue
            at = snapshot(ws, int(r.get("round", 0)))
            if at is None:
                continue
            at_hashes = slot_hashes(at)
            sup = c.get("support")
            if isinstance(sup, list) and sup:
                slots = set(sup)
            elif isinstance(r.get("slot"), str) and r.get("slot"):
                slots = {r["slot"]}
            else:
                slots = set(base_slots)
            if all(s in cur_hashes and at_hashes.get(s) == cur_hashes.get(s) for s in slots):
                chosen, score = r, v
                if int(r.get("round", 0)) != round_n:
                    carried += 1
                break
        if score is None:
            missing.append(cid)
            rows.append({"cid": cid, "name": c.get("name"), "weight": w, "verdict": None})
        else:
            covered_w += w
            weighted += w * score
            rows.append(
                {
                    "cid": cid,
                    "name": c.get("name"),
                    "weight": w,
                    "verdict": "pass" if score else "fail",
                    "from_round": int(chosen.get("round", 0)),
                    "carried": int(chosen.get("round", 0)) != round_n,
                }
            )
    E = round(weighted / covered_w, 4) if covered_w else 0.0
    coverage = round(covered_w / total_w, 4) if total_w else 0.0
    prev = None
    for ev in reversed(ledger):
        if ev.get("event") == "score" and int(ev.get("round", -1)) < round_n:
            prev = float(ev.get("E", 0.0))
            break
    eps = float(cfg.get("tie_epsilon", 0.02))
    delta = None if prev is None else round(E - prev, 4)
    improved = None if delta is None else delta > eps
    tie = None if delta is None else abs(delta) <= eps
    stop = []
    if round_n >= int(cfg.get("max_rounds", 30)):
        stop.append("max_rounds")
    if round_n > 0:
        prev_p = snapshot(ws, round_n - 1)
        if prev_p is not None and canon(prev_p.get("slots")) == canon(cur.get("slots")):
            stop.append("no_change")
    if delta is not None and not improved:
        stop.append("no_improvement")
    usage = usage_totals(ledger)
    budget = cfg.get("budget")
    if isinstance(budget, int) and budget > 0 and usage["total_tokens"] >= budget:
        stop.append("budget_exhausted")
    if (ws / "cost.pause").exists():
        stop.append("cost_pause")
    min_cov = float(cfg.get("min_coverage", 0.8))
    ok = coverage >= min_cov
    return {
        "ok": ok,
        "round": round_n,
        "E": E,
        "coverage": coverage,
        "min_coverage": min_cov,
        "prev_E": prev,
        "delta": delta,
        "improved": improved,
        "tie": tie,
        "tie_epsilon": eps,
        "criteria": len(cs),
        "stop_set": len(stop_set),
        "excluded_provisional": len(cs) - len(stop_set),
        "carried": carried,
        "missing": missing,
        "unclassified_records": unclassified,
        "stop": stop,
        "rows": rows,
    }


# ------------------------------------------------------------------ cost


def _candidate_metrics(ws, target, sch):
    snaps = snapshots(ws)
    prev = None
    for path in reversed(snaps):
        prev = read_json(path)
        if isinstance(prev, dict):
            break
    if not isinstance(prev, dict):
        try:
            prev = read_json(ws / "prompt.json")
        except EvolveError:
            prev = None
    growth = None
    ratio = None
    if isinstance(prev, dict) and prev.get("slots") and isinstance(target, dict) and target.get("slots"):
        a, b = len(canon(prev)), len(canon(target))
        if a:
            growth = round((b - a) / a, 4)
        try:
            d = diff_prompts(prev, target, sch)
            full = d.get("full_chars") or 0
            ratio = round(d.get("payload_chars", 0) / full, 4) if full else None
        except Exception:  # noqa: BLE001
            ratio = None
    return {
        "prompt_chars": len(canon(target)) if isinstance(target, dict) else 0,
        "prompt_growth": growth,
        "payload_ratio": ratio,
    }


def compute_cost(ws, target=None, sch=None):
    limits = load_limits(ws)
    cfg = load_config(ws)
    try:
        records = read_jsonl(ws / "records.jsonl")
    except EvolveError:
        raise
    ledger = read_jsonl(ws / "ledger.jsonl")
    try:
        prompt = read_json(ws / "prompt.json")
    except EvolveError:
        prompt = {}
    if sch is None:
        sch = load_schema(ws)
    round_n = current_round(ws)
    c2 = [r for r in records if r.get("level") == "C2"]
    c2_rounds = len({r.get("round", 0) for r in c2})
    p2 = round(c2_rounds / round_n, 4) if round_n else 0.0
    records_per_round = round(len(records) / round_n, 2) if round_n else 0.0
    if isinstance(target, dict):
        cand = _candidate_metrics(ws, target, sch)
        prompt_chars = cand["prompt_chars"]
        prompt_growth = cand["prompt_growth"]
        payload_ratio = cand["payload_ratio"]
    else:
        prompt_chars = len(canon(prompt)) if prompt else 0
        prompt_growth = None
        payload_ratio = None
        snaps = snapshots(ws)
        if len(snaps) >= 2:
            try:
                prev = read_json(snaps[-2])
                cur = read_json(snaps[-1])
                a, b = len(canon(prev)), len(canon(cur))
                prompt_growth = round((b - a) / a, 4) if a else None
                d = diff_prompts(prev, cur, sch)
                full = d.get("full_chars") or 0
                payload_ratio = round(d.get("payload_chars", 0) / full, 4) if full else None
            except (EvolveError, KeyError, TypeError):
                pass
    usage = usage_totals(ledger)
    metrics = {
        "round": round_n,
        "prompt_chars": prompt_chars,
        "prompt_growth": prompt_growth,
        "payload_ratio": payload_ratio,
        "p2": p2,
        "records_per_round": records_per_round,
        "no_improve_streak": no_improve_streak(ledger),
        "usage": usage,
        "budget": cfg.get("budget"),
    }
    checks = [
        ("prompt_chars", metrics["prompt_chars"], limits["prompt_chars"], ">"),
        ("prompt_growth", metrics["prompt_growth"], limits["prompt_growth"], ">"),
        ("payload_ratio", metrics["payload_ratio"], limits["payload_ratio"], ">"),
        ("p2", metrics["p2"], limits["p2"], ">"),
        ("records_per_round", metrics["records_per_round"], limits["records_per_round"], ">"),
        ("no_improve_streak", metrics["no_improve_streak"], limits["no_improve_streak"], ">="),
    ]
    reasons = []
    warned = []
    for name, value, limit, mode in checks:
        if value is None:
            continue
        over = value >= limit if mode == ">=" else value > limit
        near = value >= limit * 0.8 if mode == ">" else value >= max(1, limit - 1)
        if over:
            reasons.append("%s=%s 超过阈值 %s" % (name, value, limit))
        elif near:
            warned.append("%s=%s 接近阈值 %s" % (name, value, limit))
    budget = metrics["budget"]
    used = metrics["usage"]["total_tokens"]
    if isinstance(budget, int) and budget > 0 and used > budget:
        reasons.append("usage_total=%d 超过预算 %d" % (used, budget))
    status = "pause" if reasons else ("warn" if warned else "ok")
    return {
        "ok": status != "pause",
        "status": status,
        "round": round_n,
        "pending": isinstance(target, dict),
        "metrics": metrics,
        "limits": limits,
        "reasons": reasons,
        "warnings": warned,
        "generated_at": now(),
    }


def evaluate_cost(ws, target=None, sch=None):
    res = compute_cost(ws, target, sch)
    prev = read_json_optional(ws / "cost.json") or {}
    acked = prev.get("acked_round")
    if res["status"] == "pause" and acked == res["round"]:
        res["status"] = "warn"
        res["ok"] = True
        res["acked"] = True
    res["acked_round"] = acked if acked is not None else -1
    return res


def persist_cost(ws, res):
    write_json(ws / "cost.json", res)
    pause = ws / "cost.pause"
    if res["status"] == "pause":
        write_json(pause, {"round": res["round"], "reasons": res["reasons"], "at": res["generated_at"]})
    elif pause.exists():
        pause.unlink()


# ------------------------------------------------------------------ lock / workspace


def make_lock(ws, round_no=0):
    files = {}
    for name in LOCK_FILES:
        path = ws / name
        files[name] = file_hash(path) if path.is_file() else None
    return {
        "version": 1,
        "hash": files.get("criteria.json"),
        "files": files,
        "round": round_no,
        "locked_at": now(),
    }


def lock_errors(ws):
    lock_path = ws / "criteria.lock.json"
    if not lock_path.is_file():
        return ["criteria.lock.json 缺失"]
    try:
        lock = json.loads(lock_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return ["criteria.lock.json 无法解析：%s" % exc]
    if not isinstance(lock, dict) or not isinstance(lock.get("files"), dict):
        return ["criteria.lock.json 缺少 files 哈希表"]
    errors = []
    for name in LOCK_FILES:
        expected = lock["files"].get(name)
        if not isinstance(expected, str):
            errors.append("锁定表缺少 %s 的哈希" % name)
            continue
        path = ws / name
        if not path.is_file():
            errors.append("%s 缺失" % name)
        elif file_hash(path) != expected:
            errors.append("%s 在冻结后被改动" % name)
    crit = ws / "criteria.json"
    if crit.is_file() and isinstance(lock.get("hash"), str) and file_hash(crit) != lock["hash"]:
        errors.append("criteria.json 与锁记录不一致")
    return errors


def require_lock(ws):
    errors = lock_errors(ws)
    if errors:
        raise EvolveError("判据冻结锁校验失败：%s" % "; ".join(errors), 3, {"drift": errors})


def extract_global(argv):
    ws = None
    slug = None
    rest = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--workspace" and i + 1 < len(argv):
            ws = argv[i + 1]
            i += 2
        elif a.startswith("--workspace="):
            ws = a.split("=", 1)[1]
            i += 1
        elif a == "--slug" and i + 1 < len(argv):
            slug = argv[i + 1]
            i += 2
        elif a.startswith("--slug="):
            slug = a.split("=", 1)[1]
            i += 1
        else:
            rest.append(a)
            i += 1
    return ws, slug, rest


def activate(ws, slug):
    try:
        workspace = str(ws.resolve().relative_to(PF_ROOT.resolve()))
    except ValueError:
        workspace = str(ws.resolve())
    write_json(ACTIVE_FILE, {"slug": slug, "workspace": workspace, "updated_at": now()})


def resolve_workspace(explicit=None, slug=None):
    if explicit:
        return Path(explicit).expanduser().resolve()
    if slug:
        return (PF_ROOT / "foundry-run" / slug / "evolution").resolve()
    if ACTIVE_FILE.exists():
        try:
            data = json.loads(ACTIVE_FILE.read_text(encoding="utf-8"))
            rel = data.get("workspace")
            if isinstance(rel, str) and rel:
                p = Path(rel)
                if not p.is_absolute():
                    p = PF_ROOT / p
                return p.resolve()
        except (json.JSONDecodeError, OSError):
            pass
    cands = [p for p in (PF_ROOT / "foundry-run").glob("*/evolution") if p.is_dir()]
    if len(cands) == 1:
        return cands[0].resolve()
    raise EvolveError("没有活动工作区：先运行 init --slug <slug>，或显式传入 --workspace DIR", 2)


# ------------------------------------------------------------------ commands


def cmd_init(ws_arg, slug, args):
    if not slug:
        raise EvolveError("init 需要 --slug <slug>", 2)
    if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]*$", slug):
        raise EvolveError("--slug 只能包含字母、数字、点、下划线和连字符", 2)
    max_rounds_raw = flag_value(args, "--max-rounds", "30")
    try:
        max_rounds = int(max_rounds_raw)
    except ValueError:
        raise EvolveError("--max-rounds 必须是整数", 2)
    if max_rounds < 1 or max_rounds > 100:
        raise EvolveError("--max-rounds 必须在 1..100 之间", 2)
    if ws_arg:
        ws = Path(ws_arg).expanduser().resolve()
    else:
        ws = (PF_ROOT / "foundry-run" / slug / "evolution").resolve()
    if ws.exists() and any(ws.iterdir()):
        raise EvolveError("工作区已存在且非空：%s" % ws, 1)
    ws.mkdir(parents=True, exist_ok=True)
    (ws / "history").mkdir(exist_ok=True)
    write_json(ws / "schema.json", DEFAULT_SCHEMA)
    write_json(ws / "invariants.json", DEFAULT_INVARIANTS)
    cfg = dict(DEFAULT_CONFIG)
    cfg["max_rounds"] = max_rounds
    write_json(ws / "config.json", cfg)
    write_json(ws / "cost-limits.json", DEFAULT_LIMITS)
    write_json(ws / "session.json", {"version": 1, "slug": slug, "max_rounds": max_rounds, "created_at": now()})
    (ws / "records.jsonl").write_text("", encoding="utf-8")
    append_jsonl(ws / "ledger.jsonl", {"event": "init", "slug": slug, "at": now()})
    if not ws_arg:
        activate(ws, slug)
    return {
        "ok": True,
        "slug": slug,
        "workspace": str(ws),
        "max_rounds": max_rounds,
        "next": "写 output-spec.json 后运行 spec import → spec audit → spec derive → spec freeze",
    }, 0


def cmd_spec(ws, args):
    sub = args[0] if args else "audit"
    rest = args[1:]
    if sub == "import":
        if (ws / "criteria.lock.json").exists():
            raise EvolveError("工作区已冻结：不能再改交付物契约；换新需求请重新 init", 3)
        src = flag_value(rest, "--file")
        if not src:
            raise EvolveError("用法：spec import --file output-spec.json", 2)
        try:
            data = json.loads(Path(src).read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError) as exc:
            raise EvolveError(str(exc), 2)
        errs, warns = validate_spec(data)
        if errs:
            return {"ok": False, "error": "契约不合法，未写入", "issues": errs}, 1
        write_json(ws / "output-spec.json", data)
        return {"ok": True, "path": "output-spec.json", "warnings": warns, "next": "spec audit → derive → freeze"}, 0
    if sub == "audit":
        spec = read_json_optional(ws / "output-spec.json")
        criteria = read_json_optional(ws / "criteria.json")
        res = audit_spec(spec, criteria)
        code = {"FULL": 0, "DERIVED": 1, "CRITERIA_ONLY": 1, "REFUSE": 3}[res["verdict"]]
        if res["verdict"] == "FULL" and res["issues"]:
            code = 1
        return res, code
    if sub == "derive":
        if (ws / "criteria.lock.json").exists():
            raise EvolveError("工作区已冻结：不能再派生判据；换新需求请重新 init", 3)
        spec = read_json(ws / "output-spec.json")
        errs, _warns = validate_spec(spec)
        if errs:
            return {"ok": False, "error": "契约不合法", "issues": errs}, 1
        out = derive_criteria(spec)
        write_json(ws / "criteria.json", out)
        return {
            "ok": True,
            "file": "criteria.json",
            "criteria": len(out["criteria"]),
            "rho_C0": rho_c0(out),
            "provisional": True,
            "next": "向用户展示判据并取得确认后运行 spec freeze --confirm --evidence",
        }, 0
    if sub == "freeze":
        confirm = has_flag(rest, "--confirm")
        evidence = flag_value(rest, "--evidence", "")
        if not confirm or not isinstance(evidence, str) or not evidence.strip():
            raise EvolveError("spec freeze 需要 --confirm 与非空 --evidence \"<用户确认依据>\"", 2)
        if (ws / "criteria.lock.json").exists():
            raise EvolveError("判据已经冻结（criteria.lock.json 存在），不能重复冻结", 3)
        spec = read_json_optional(ws / "output-spec.json")
        criteria = read_json_optional(ws / "criteria.json")
        if criteria is None:
            raise EvolveError("缺少 criteria.json；先运行 spec derive", 3)
        audit = audit_spec(spec, criteria)
        if audit["verdict"] == "REFUSE" or audit["issues"]:
            raise EvolveError("拒绝冻结：契约或判据未成形", 3, {"audit": audit})
        criteria = json.loads(json.dumps(criteria))
        criteria["frozen"] = True
        criteria["criteria"] = [dict(c, provisional=False) for c in criteria.get("criteria", [])]
        criteria["confirmation"] = {"evidence": evidence, "at": now(), "method": "conversation"}
        write_json(ws / "criteria.json", criteria)
        lock = make_lock(ws, 0)
        write_json(ws / "criteria.lock.json", lock)
        append_jsonl(
            ws / "ledger.jsonl",
            {
                "event": "spec_freeze",
                "criteria_hash": lock["hash"],
                "files": lock["files"],
                "evidence": evidence,
                "confirmed": True,
                "at": now(),
            },
        )
        return {
            "ok": True,
            "locked": lock,
            "rho_C0": audit["rho_C0"],
            "verdict": audit["verdict"],
            "next": "写 P0 全文后运行 baseline --file p0.json",
        }, 0
    if sub == "check":
        art = flag_value(rest, "--artifact")
        if not art:
            raise EvolveError("用法：spec check --artifact FILE", 2)
        spec = read_json(ws / "output-spec.json")
        criteria = read_json(ws / "criteria.json")
        try:
            text = Path(art).read_text(encoding="utf-8")
        except (FileNotFoundError, OSError) as exc:
            raise EvolveError(str(exc), 2)
        res = check_artifact(spec, criteria, text)
        return res, (0 if res["ok"] else 1)
    raise EvolveError("spec 子命令须为 import|audit|derive|freeze|check", 2)


def cmd_baseline(ws, args):
    require_lock(ws)
    criteria = read_json(ws / "criteria.json")
    if not criteria.get("frozen"):
        raise EvolveError("判据尚未冻结：先运行 spec freeze --confirm --evidence", 3)
    src = flag_value(args, "--file")
    inline = flag_value(args, "--json")
    force = has_flag(args, "--force")
    if src and inline:
        raise EvolveError("--file 与 --json 只能给一个", 2)
    try:
        if src:
            candidate = json.loads(Path(src).read_text(encoding="utf-8"))
        elif inline:
            candidate = json.loads(inline)
        else:
            raise EvolveError("用法：baseline --file p0.json 或 --json '{...}'", 2)
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        raise EvolveError("P0 JSON 无法读取：%s" % exc, 2)
    existing = read_json_optional(ws / "prompt.json")
    if existing is not None and not force:
        raise EvolveError("prompt.json 已存在；P0 只用于开新会话（确要重写加 --force）", 1)
    if force:
        for p in (ws / "history").glob("r*.json"):
            p.unlink()
        for name in ("records.jsonl", "ledger.jsonl", "cost.json", "cost.pause", "p0.pending"):
            p = ws / name
            if p.exists():
                p.unlink()
        (ws / "records.jsonl").write_text("", encoding="utf-8")
    sch = load_schema(ws)
    res = validate_prompt(candidate, sch)
    if not res["ok"]:
        return {"ok": False, "level": res["level"], "rejects": res["rejects"], "error": "初稿没过机械门，未写入"}, 1
    inv = load_invariants(ws)
    inv_res = evaluate_invariants(candidate, sch, inv)
    bad = {k: v for k, v in inv_res.items() if not v.get("ok")}
    if bad:
        return {"ok": False, "level": "INVARIANT", "invariants": bad, "error": "初稿破坏不变式，未写入"}, 1
    prompt = json.loads(json.dumps(candidate))
    prompt.setdefault("meta", {})["round"] = 0
    write_json(ws / "prompt.json", prompt)
    write_json(ws / "history" / "r000.json", prompt)
    idx = build_index(prompt, sch)
    write_json(ws / "index.json", idx)
    write_json(
        ws / "p0.pending",
        {"status": "pending", "round": 0, "canonical_hash": idx["canonical_hash"], "slug": session_slug(ws), "created_at": now()},
    )
    append_jsonl(
        ws / "ledger.jsonl",
        {"event": "baseline", "round": 0, "prompt_hash": idx["canonical_hash"], "at": now()},
    )
    return {
        "ok": True,
        "round": 0,
        "canonical_hash": idx["canonical_hash"],
        "pending": True,
        "warnings": res.get("warnings", []),
        "invariants": inv_res,
        "next": "停下，把 P0 全文展示给用户；用户确认后运行 p0-ack --evidence",
    }, 0


def session_slug(ws):
    try:
        data = read_json(ws / "session.json")
        return data.get("slug")
    except EvolveError:
        return None


def cmd_p0_ack(ws, args):
    evidence = flag_value(args, "--evidence", "")
    pending = ws / "p0.pending"
    if has_flag(args, "--status"):
        return {"ok": not pending.exists(), "pending": pending.exists()}, 0
    if not pending.exists():
        return {"ok": True, "acknowledged": False, "already": True, "hint": "没有待确认的 P0"}, 0
    if not isinstance(evidence, str) or not evidence.strip():
        raise EvolveError("p0-ack 需要 --evidence \"<用户确认 P0 全文的依据>\"", 2)
    data = read_json(pending)
    pending.unlink()
    append_jsonl(
        ws / "ledger.jsonl",
        {
            "event": "p0_ack",
            "round": 0,
            "prompt_hash": data.get("canonical_hash"),
            "evidence": evidence,
            "at": now(),
        },
    )
    return {
        "ok": True,
        "acknowledged": True,
        "data": data,
        "next": "解锁成功：record 写评审 → score --write → apply 单槽位补丁",
    }, 0


def _load_acl(ws):
    ledger = read_jsonl(ws / "ledger.jsonl")
    if any(ev.get("event") == "p0_ack" for ev in ledger):
        return True
    return False


def cmd_apply(ws, args):
    slot = flag_value(args, "--slot")
    src = flag_value(args, "--file")
    inline = flag_value(args, "--json")
    if not slot or (src is None and inline is None):
        raise EvolveError("用法：apply --slot NAME --file new_slot.json", 2)
    if src is not None and inline is not None:
        raise EvolveError("--file 与 --json 只能给一个", 2)
    if (ws / "p0.pending").exists():
        return {"ok": False, "applied": False, "error": "P0 尚未确认（p0.pending 存在），拒绝迭代", "hint": "先把 P0 展示给用户；确认后运行 p0-ack --evidence"}, 3
    if not _load_acl(ws):
        return {"ok": False, "applied": False, "error": "缺少 P0 确认记录（ledger 无 p0_ack），拒绝迭代"}, 3
    if (ws / "cost.pause").exists():
        data = read_json_optional(ws / "cost.pause") or {}
        return {
            "ok": False,
            "applied": False,
            "error": "成本守卫暂停：消耗指标超限",
            "reasons": data.get("reasons", []),
            "hint": "向用户报告风险；用户确认后运行 cost ack --evidence",
        }, 4
    require_lock(ws)
    sch = load_schema(ws)
    if slot not in slot_names(sch):
        raise EvolveError("槽位 %s 未在槽位表声明" % slot, 2, {"declared": slot_names(sch)})
    try:
        if src is not None:
            payload = json.loads(Path(src).read_text(encoding="utf-8"))
        else:
            payload = json.loads(inline)
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        raise EvolveError("补丁 JSON 无法读取：%s" % exc, 2)
    prompt = read_json(ws / "prompt.json")
    cand = json.loads(json.dumps(prompt))
    cand.setdefault("slots", {})[slot] = payload
    res = validate_prompt(cand, sch)
    if not res["ok"]:
        return {"ok": False, "applied": False, "level": res["level"], "rejects": res["rejects"], "error": "被机械门拒绝，未写入"}, 1
    inv = load_invariants(ws)
    bad = invariant_regressions(prompt, cand, sch, inv)
    if bad:
        return {"ok": False, "applied": False, "level": "REGRESS", "regressions": bad, "error": "破坏了既有不变式，未写入"}, 1
    nxt = int((prompt.get("meta") or {}).get("round", 0)) + 1
    cand.setdefault("meta", {})["round"] = nxt
    cost_res = evaluate_cost(ws, cand, sch)
    persist_cost(ws, cost_res)
    if cost_res["status"] == "pause":
        return {
            "ok": False,
            "applied": False,
            "error": "成本守卫暂停：本次写盘会把消耗推过阈值",
            "reasons": cost_res["reasons"],
            "surge": {k: cost_res["metrics"][k] for k in ("prompt_chars", "prompt_growth", "payload_ratio")},
            "hint": "停手并把 reasons/surge 告知用户；用户确认后运行 cost ack --evidence 再重试",
        }, 4
    (ws / "history").mkdir(exist_ok=True)
    if not (ws / "history" / "r000.json").exists():
        write_json(ws / "history" / "r000.json", prompt)
    write_json(ws / "history" / ("r%03d.json" % nxt), cand)
    write_json(ws / "prompt.json", cand)
    idx = build_index(cand, sch)
    write_json(ws / "index.json", idx)
    append_jsonl(
        ws / "ledger.jsonl",
        {
            "event": "apply",
            "round": nxt,
            "slot": slot,
            "before_hash": obj_hash(prompt),
            "after_hash": obj_hash(cand),
            "slot_hash_before": obj_hash(prompt.get("slots", {}).get(slot)),
            "slot_hash_after": obj_hash(payload),
            "at": now(),
        },
    )
    return {
        "ok": True,
        "applied": True,
        "round": nxt,
        "slot": slot,
        "role": role_of(sch, slot),
        "snapshot": "history/r%03d.json" % nxt,
        "canonical_hash": idx["canonical_hash"],
        "warnings": res.get("warnings", []),
        "cost": {"status": cost_res["status"], "warnings": cost_res.get("warnings", []), "acked": bool(cost_res.get("acked"))},
        "next": "record 写本轮评审 → score --write；再决定是否继续 apply",
    }, 0


def cmd_check(ws, args):
    sch = load_schema(ws)
    src = flag_value(args, "--file")
    if src:
        prompt = read_json(Path(src))
        res = validate_prompt(prompt, sch)
        return {"ok": res["ok"], "level": res["level"], "rejects": res["rejects"], "warnings": res["warnings"], "stats": res["stats"]}, (0 if res["ok"] else 1)
    prompt = read_json(ws / "prompt.json")
    res = validate_prompt(prompt, sch)
    inv = load_invariants(ws)
    inv_res = evaluate_invariants(prompt, sch, inv)
    ok = res["ok"] and all(v.get("ok") for v in inv_res.values())
    return {"ok": ok, "level": res["level"], "rejects": res["rejects"], "warnings": res["warnings"], "invariants": inv_res, "stats": res["stats"]}, (0 if ok else 1)


def cmd_diff(ws, args):
    sch = load_schema(ws)
    rest = positional(args)
    if len(rest) >= 2:
        a = read_json(Path(rest[0]))
        b = read_json(Path(rest[1]))
    else:
        snaps = snapshots(ws)
        if len(snaps) < 2:
            raise EvolveError("历史里不足两版，请显式给两个快照路径", 2)
        a = read_json(snaps[-2])
        b = read_json(snaps[-1])
    res = diff_prompts(a, b, sch)
    res["from"] = rest[0] if len(rest) >= 2 else snaps[-2].name
    res["to"] = rest[1] if len(rest) >= 2 else snaps[-1].name
    return res, 0


def cmd_record(ws, args):
    require_lock(ws)
    inline = flag_value(args, "--json")
    src = flag_value(args, "--file")
    if inline is None and src is None:
        raise EvolveError("用法：record --json '<review record>' 或 --file record.json", 2)
    if inline is not None and src is not None:
        raise EvolveError("--json 与 --file 只能给一个", 2)
    try:
        row = json.loads(inline) if inline is not None else json.loads(Path(src).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        raise EvolveError("评审记录 JSON 无法解析：%s" % exc, 2)
    if not isinstance(row, dict):
        raise EvolveError("评审记录必须是 JSON 对象", 2)
    criteria = read_json(ws / "criteria.json")
    if not criteria.get("frozen"):
        raise EvolveError("判据尚未冻结，不能记录评审", 3)
    cids = criteria_ids(criteria)
    cid = row.get("cid")
    if not isinstance(cid, str) or cid not in cids:
        raise EvolveError("cid 必须是冻结判据 id（可用：%s）" % ", ".join(sorted(cids)), 2)
    cur = current_round(ws)
    rnd = row.get("round", cur)
    if not isinstance(rnd, int) or rnd < 0 or rnd > cur:
        raise EvolveError("round 必须是 0..%d 的整数" % cur, 2)
    level = row.get("level", "C2")
    if level not in ("C2", "C3"):
        raise EvolveError("level 只能是 C2 或 C3", 2)
    if verdict_to_score(row.get("verdict")) is None:
        raise EvolveError("verdict 必须是 pass/ok/true/1 或 fail/reject/false/0", 2)
    sch = load_schema(ws)
    slot = row.get("slot")
    if slot is not None and slot not in slot_names(sch):
        raise EvolveError("slot 必须是已声明槽位：%s" % slot, 2)
    row = dict(row)
    row["round"] = rnd
    row["level"] = level
    append_jsonl(ws / "records.jsonl", row)
    append_jsonl(
        ws / "ledger.jsonl",
        {"event": "record", "round": rnd, "cid": cid, "level": level, "verdict": row.get("verdict"), "slot": slot, "at": now()},
    )
    return {"ok": True, "round": rnd, "cid": cid, "level": level, "total_records": len(read_jsonl(ws / "records.jsonl"))}, 0


def cmd_score(ws, args):
    write = has_flag(args, "--write")
    round_raw = flag_value(args, "--round")
    round_n = None
    if round_raw is not None:
        try:
            round_n = int(round_raw)
        except ValueError:
            raise EvolveError("--round 必须是整数", 2)
    if write:
        if (ws / "p0.pending").exists():
            raise EvolveError("P0 尚未确认（p0.pending 存在），拒绝写账", 3)
        if (ws / "cost.pause").exists():
            data = read_json_optional(ws / "cost.pause") or {}
            return {"ok": False, "error": "成本守卫暂停：消耗指标超限", "reasons": data.get("reasons", []), "hint": "向用户报告并运行 cost ack --evidence"}, 4
        require_lock(ws)
    res = compute_score(ws, round_n)
    if write and res.get("ok"):
        event = {
            "event": "score",
            "round": res["round"],
            "E": res["E"],
            "coverage": res["coverage"],
            "delta": res["delta"],
            "improved": res["improved"],
            "tie": res["tie"],
            "stop": res["stop"],
            "at": now(),
        }
        append_jsonl(ws / "ledger.jsonl", event)
        res["written"] = True
    return res, (0 if res.get("ok") else 1)


def cmd_cost(ws, args):
    sub = args[0] if args else "check"
    rest = args[1:]
    if sub == "check":
        res = evaluate_cost(ws)
        persist_cost(ws, res)
        return res, (1 if res["status"] == "pause" else 0)
    if sub == "show":
        data = read_json_optional(ws / "cost.json")
        if not isinstance(data, dict):
            data = evaluate_cost(ws)
        return data, (1 if data.get("status") == "pause" else 0)
    if sub == "ack":
        evidence = flag_value(rest, "--evidence", "")
        if not isinstance(evidence, str) or not evidence.strip():
            raise EvolveError("cost ack 需要 --evidence \"<用户确认继续的依据>\"", 2)
        res = read_json_optional(ws / "cost.json")
        if not isinstance(res, dict):
            res = evaluate_cost(ws)
        res["acked_round"] = current_round(ws)
        res["status"] = "warn"
        res["ok"] = True
        res["acked"] = True
        write_json(ws / "cost.json", res)
        pause = ws / "cost.pause"
        if pause.exists():
            pause.unlink()
        append_jsonl(
            ws / "ledger.jsonl",
            {"event": "cost_ack", "round": res["acked_round"], "evidence": evidence, "at": now()},
        )
        return {"ok": True, "acked_round": res["acked_round"], "evidence": evidence, "next": "可以继续；下一轮会重新检查"}, 0
    if sub == "record":
        row = {"event": "usage", "round": current_round(ws), "at": now()}
        mapping = {"--input": "input_tokens", "--output": "output_tokens", "--cache-read": "cache_read", "--cache-write": "cache_write", "--round": "round"}
        for flag, key in mapping.items():
            val = flag_value(rest, flag)
            if val is None:
                continue
            try:
                row[key] = int(val)
            except ValueError:
                raise EvolveError("%s 必须是整数" % flag, 2)
        append_jsonl(ws / "ledger.jsonl", row)
        return {"ok": True, "recorded": row}, 0
    if sub == "limits":
        return {"ok": True, "limits": load_limits(ws), "defaults": DEFAULT_LIMITS}, 0
    raise EvolveError("cost 子命令须为 check|show|ack|record|limits", 2)


def verify_workspace(ws):
    errors = []
    warnings = []
    summary = {}
    ws = Path(ws)
    if not ws.is_dir():
        return {"ok": False, "summary": summary, "errors": ["workspace 不存在：%s" % ws], "warnings": warnings}
    required = [
        "output-spec.json",
        "criteria.json",
        "criteria.lock.json",
        "schema.json",
        "invariants.json",
        "config.json",
        "cost-limits.json",
        "prompt.json",
        "index.json",
        "records.jsonl",
        "ledger.jsonl",
        "history/r000.json",
    ]
    for name in required:
        if not (ws / name).is_file():
            errors.append("缺少必需文件：%s" % name)
    spec = criteria = sch = inv = prompt = idx = None
    ledger = []
    records = []
    try:
        spec = read_json_optional(ws / "output-spec.json")
        criteria = read_json_optional(ws / "criteria.json")
        if (ws / "schema.json").is_file():
            sch = load_schema(ws)
        if (ws / "invariants.json").is_file():
            inv = load_invariants(ws)
        if (ws / "prompt.json").is_file():
            prompt = read_json(ws / "prompt.json")
        if (ws / "index.json").is_file():
            idx = read_json(ws / "index.json")
        ledger = read_jsonl(ws / "ledger.jsonl")
        records = read_jsonl(ws / "records.jsonl")
    except EvolveError as exc:
        errors.append(str(exc))
        payload = exc.payload or {}
        for prob in payload.get("problems") or []:
            errors.append("结构问题：%s" % prob)
    for err in lock_errors(ws):
        errors.append("冻结锁：%s" % err)
    if criteria is not None:
        if not criteria.get("frozen"):
            errors.append("criteria.frozen 不是 true")
        if spec is not None:
            audit = audit_spec(spec, criteria)
            for issue in audit.get("issues", []):
                errors.append("判据/契约问题 %s：%s" % (issue.get("code"), issue.get("msg")))
    if sch is not None and prompt is not None:
        res = validate_prompt(prompt, sch)
        if not res["ok"]:
            for rej in res["rejects"]:
                errors.append("C0/C1 拒绝 %s：%s %s" % (rej.get("span"), rej.get("code"), rej.get("msg")))
        if inv is not None:
            inv_res = evaluate_invariants(prompt, sch, inv)
            for iid, val in inv_res.items():
                if not val.get("ok"):
                    errors.append("不变式 %s 不成立：%s" % (iid, val.get("detail")))
    if (ws / "p0.pending").exists():
        errors.append("P0 尚未确认：p0.pending 仍存在")
    if not any(ev.get("event") == "p0_ack" for ev in ledger):
        errors.append("缺少 P0 确认记录（ledger 无 p0_ack）")
    if not any(ev.get("event") == "baseline" for ev in ledger):
        errors.append("缺少 baseline 账本事件")
    if prompt is not None:
        rnd = (prompt.get("meta") or {}).get("round", 0)
        if not isinstance(rnd, int) or rnd < 0:
            errors.append("prompt.meta.round 非负整数")
            rnd = 0
        summary["round"] = rnd
        snaps = {}
        for r in range(0, rnd + 1):
            path = ws / "history" / ("r%03d.json" % r)
            if not path.is_file():
                errors.append("缺少历史快照 history/r%03d.json" % r)
                continue
            try:
                snaps[r] = read_json(path)
            except EvolveError as exc:
                errors.append(str(exc))
        for path in snapshots(ws):
            m = re.search(r"r(\d+)\.json$", path.name)
            if m and int(m.group(1)) > rnd:
                errors.append("历史快照超出当前轮次：%s" % path.name)
        if rnd in snaps and canon(snaps[rnd]) != canon(prompt):
            errors.append("prompt.json 与最新快照不一致")
        if 0 in snaps:
            base_events = [ev for ev in ledger if ev.get("event") == "baseline"]
            if base_events and base_events[-1].get("prompt_hash") != obj_hash(snaps[0]):
                errors.append("baseline 账本哈希与 r000 不一致")
        declared = set(slot_names(sch)) if sch else set()
        for r in range(1, rnd + 1):
            if r - 1 not in snaps or r not in snaps:
                continue
            evs = [ev for ev in ledger if ev.get("event") == "apply" and ev.get("round") == r]
            if len(evs) != 1:
                errors.append("第 %d 轮 apply 账本事件数量为 %d（应为 1）" % (r, len(evs)))
                continue
            ev = evs[0]
            prev_p, cur_p = snaps[r - 1], snaps[r]
            if ev.get("before_hash") != obj_hash(prev_p):
                errors.append("第 %d 轮 apply before_hash 与 r%03d 不一致" % (r, r - 1))
            if ev.get("after_hash") != obj_hash(cur_p):
                errors.append("第 %d 轮 apply after_hash 与 r%03d 不一致" % (r, r))
            slot = ev.get("slot")
            if declared and slot not in declared:
                errors.append("第 %d 轮 apply 的槽位未声明：%s" % (r, slot))
            changed = []
            prev_slots = prev_p.get("slots") or {}
            cur_slots = cur_p.get("slots") or {}
            for name in set(prev_slots) | set(cur_slots):
                if canon(prev_slots.get(name)) != canon(cur_slots.get(name)):
                    changed.append(name)
            if changed and set(changed) != {slot}:
                errors.append("第 %d 轮实际改动槽位 %s 与账本记录槽位 %s 不一致" % (r, sorted(changed), slot))
            if isinstance(slot, str) and slot in cur_slots and ev.get("slot_hash_after") not in (None, obj_hash(cur_slots.get(slot))):
                errors.append("第 %d 轮 slot_hash_after 与快照不一致" % r)
        if idx is not None and sch is not None:
            for prob in verify_index(prompt, idx, sch):
                errors.append("索引失效：%s" % prob)
        if criteria is not None and criteria.get("frozen") and 0 in snaps:
            frozen_ids = criteria_ids(criteria)
            for i, row in enumerate(records):
                if row.get("cid") and row.get("cid") not in frozen_ids:
                    errors.append("records 第 %d 行 cid 不是冻结判据 id：%s" % (i + 1, row.get("cid")))
                rr = row.get("round")
                if isinstance(rr, int) and (rr < 0 or rr > rnd):
                    errors.append("records 第 %d 行 round 超出 0..%d" % (i + 1, rnd))
            try:
                sres = compute_score(ws, rnd)
            except EvolveError as exc:
                errors.append("评分复核失败：%s" % exc)
                sres = None
            if sres is not None:
                summary["E"] = sres["E"]
                summary["coverage"] = sres["coverage"]
                summary["stop"] = sres["stop"]
                if not sres["ok"]:
                    errors.append("评分覆盖率 %s 低于 min_coverage %s" % (sres["coverage"], sres["min_coverage"]))
                score_events = [ev for ev in ledger if ev.get("event") == "score" and ev.get("round") == rnd]
                if not score_events:
                    errors.append("账本缺少第 %d 轮 score 事件" % rnd)
                else:
                    ev = score_events[-1]
                    try:
                        if abs(float(ev.get("E", -1)) - float(sres["E"])) > 1e-4:
                            errors.append("账本 score E=%s 与复核 E=%s 不一致" % (ev.get("E"), sres["E"]))
                    except (TypeError, ValueError):
                        errors.append("账本 score 事件 E 非法")
                    if not ev.get("stop"):
                        errors.append("最后一轮 score 没有停机原因（迭代尚未停机）")
                if not sres["stop"]:
                    errors.append("当前轮没有停机原因（迭代尚未满足停机条件）")
    if (ws / "cost.pause").exists():
        errors.append("成本守卫暂停中：cost.pause 仍存在，需用户确认后 cost ack")
    if criteria is not None:
        summary["criteria_frozen"] = bool(criteria.get("frozen"))
        summary["criteria"] = len(criteria.get("criteria", []))
        summary["rho_C0"] = rho_c0(criteria)
    summary["p0_confirmed"] = not (ws / "p0.pending").exists()
    return {"ok": not errors, "summary": summary, "errors": errors, "warnings": warnings}


def cmd_verify(ws, args):
    res = verify_workspace(ws)
    return res, (0 if res["ok"] else 1)


def render_history_md(ws):
    sch = load_schema(ws)
    criteria_ids_set = set()
    try:
        criteria_ids_set = criteria_ids(read_json(ws / "criteria.json"))
    except EvolveError:
        pass
    ledger = read_jsonl(ws / "ledger.jsonl", strict=False)
    records = read_jsonl(ws / "records.jsonl", strict=False)
    snaps = snapshots(ws)
    lines = [
        "# 改稿史（完整）",
        "",
        "> 由 recursive-evolver/checks/evolve_run.py 根据 history/r*.json 与 records.jsonl 生成；逐轮列出实际变化的槽位。",
        "",
        "会话：`%s`；轮次：%d；快照数：%d。" % (session_slug(ws), len(snaps) - 1 if snaps else 0, len(snaps)),
        "",
    ]
    prev = None
    for path in snaps:
        try:
            p = read_json(path)
        except EvolveError:
            continue
        rnd = int((p.get("meta") or {}).get("round", 0))
        lines.append("## 第 %d 轮" % rnd)
        lines.append("")
        lines.append("- 提示词哈希：`%s`" % obj_hash(p))
        if prev is None:
            changed = slot_names(sch)
        else:
            ps = prev.get("slots") or {}
            cs = p.get("slots") or {}
            changed = [n for n in slot_names(sch) if canon(ps.get(n)) != canon(cs.get(n))]
            for n in set(ps) | set(cs):
                if n not in changed and canon(ps.get(n)) != canon(cs.get(n)):
                    changed.append(n)
        if not changed:
            lines.append("- 本轮槽位无改动。")
        for name in changed:
            if name not in p.get("slots", {}):
                continue
            lines.append("")
            lines.append("### 槽位 `%s`" % name)
            lines.append("")
            lines.append("```json")
            lines.append(json.dumps(p["slots"][name], ensure_ascii=False, indent=2))
            lines.append("```")
        fails = [r for r in records if int(r.get("round", 0)) == rnd and verdict_to_score(r.get("verdict")) == 0.0]
        if fails:
            lines.append("")
            lines.append("未通过项：")
            for r in fails:
                lines.append("- `%s`（%s）：%s" % (r.get("cid"), r.get("level", "C2"), r.get("msg", "")))
        lines.append("")
        prev = p
    return "\n".join(lines) + "\n"


def cmd_history(ws, args):
    out_path = flag_value(args, "--out")
    text = render_history_md(ws)
    if out_path:
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        Path(out_path).write_text(text, encoding="utf-8")
        emit({"ok": True, "out": str(out_path), "bytes": len(text.encode("utf-8"))})
        return 0
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    sys.stdout.write(text)
    return 0


def _task_summary(prompt):
    for value in (prompt.get("slots") or {}).values():
        if isinstance(value, dict) and isinstance(value.get("text"), str) and value["text"].strip():
            return " ".join(value["text"].split())[:160]
    return "（未从槽位中提取到需求摘要）"


def render_report_md(ws, verify_res):
    round_n = verify_res.get("summary", {}).get("round", current_round(ws))
    records = read_jsonl(ws / "records.jsonl", strict=False)
    ledger = read_jsonl(ws / "ledger.jsonl", strict=False)
    criteria = read_json_optional(ws / "criteria.json") or {}
    cs = criteria.get("criteria", [])
    prompt = read_json_optional(ws / "prompt.json") or {}
    cfg = load_config(ws)
    c2 = [r for r in records if r.get("level") == "C2"]
    c2_rounds = len({r.get("round", 0) for r in c2})
    p2 = round(c2_rounds / round_n, 4) if round_n else 0.0
    usage = usage_totals(ledger)
    stop = verify_res.get("summary", {}).get("stop", [])
    lines = [
        "# Recursive Evolver Report",
        "",
        "> 由 recursive-evolver/checks/evolve_run.py archive 生成。",
        "",
        "## 结果",
        "",
        "| 项 | 值 |",
        "|---|---|",
        "| 会话 | `%s` |" % (session_slug(ws) or ""),
        "| 轮次 | %s |" % round_n,
        "| 最终 E | %s |" % verify_res.get("summary", {}).get("E"),
        "| 覆盖率 | %s |" % verify_res.get("summary", {}).get("coverage"),
        "| 停机原因 | %s |" % ", ".join(stop or []),
        "| 判据数 | %s |" % len(cs),
        "| 机械可判占比 rho_C0 | %s |" % rho_c0(criteria),
        "| C2 触发轮次占比 p2 | %s |" % p2,
        "| 输入 token | %s |" % usage["input_tokens"],
        "| 输出 token | %s |" % usage["output_tokens"],
        "| token 合计 | %s |" % usage["total_tokens"],
        "| 预算 | %s |" % cfg.get("budget"),
        "| 归档时 verify | 退出 0（ok=true） |",
        "",
        "## 需求摘要",
        "",
        _task_summary(prompt),
        "",
        "## 假设与剩余风险",
        "",
        "- C2/C3 语义评审由模型如实写入 records.jsonl；脚本只校验结构与聚合，不证明评审判断本身正确。",
        "- 机械可判占比 rho_C0 为 %s；其余权重依赖语义判断，需独立验证或用户复核。" % rho_c0(criteria),
        "- 停机原因：%s；如需继续优化，应另开运行并保留本次归档。" % (", ".join(stop or []) or "（无）"),
        "- 成本守卫与冻结锁保护的是可观测约束；宿主真实 token 需要用 cost record 记账才可计量。",
        "",
        "## 交付物",
        "",
        "- `prompt.json`：最终版本提示词。",
        "- `history.md`：逐轮改稿史。",
        "- `criteria.json` / `criteria.lock.json`：冻结判据与哈希锁。",
        "- `ledger.jsonl` / `records.jsonl`：账本与评审记录。",
        "",
    ]
    return "\n".join(lines)


def cmd_archive(ws, args):
    force = has_flag(args, "--force")
    verify_res = verify_workspace(ws)
    if not verify_res["ok"]:
        raise EvolveError("verify 未通过，拒绝归档", 1, {"verify": verify_res})
    target = ws / "archive"
    if target.exists() and not force:
        raise EvolveError("archive 已存在；确要覆盖加 --force", 1)
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    (target / "history").mkdir()
    copy_names = [
        "prompt.json",
        "schema.json",
        "output-spec.json",
        "criteria.json",
        "criteria.lock.json",
        "invariants.json",
        "config.json",
        "cost-limits.json",
        "index.json",
        "cost.json",
        "session.json",
    ]
    copied = []
    for name in copy_names:
        src = ws / name
        if src.is_file():
            shutil.copy2(src, target / name)
            copied.append(name)
    for snap in snapshots(ws):
        shutil.copy2(snap, target / "history" / snap.name)
    history_text = render_history_md(ws)
    (target / "history.md").write_text(history_text, encoding="utf-8")
    copied.append("history.md")
    (target / "REPORT.md").write_text(render_report_md(ws, verify_res), encoding="utf-8")
    copied.append("REPORT.md")
    write_json(
        target / "report.json",
        {
            "generated_at": now(),
            "summary": verify_res.get("summary", {}),
            "stop": verify_res.get("summary", {}).get("stop", []),
        },
    )
    for name in ("records.jsonl", "ledger.jsonl"):
        src = ws / name
        if src.is_file():
            shutil.copy2(src, target / name)
            copied.append(name)
    append_jsonl(
        ws / "ledger.jsonl",
        {"event": "archive", "round": current_round(ws), "at": now(), "archive": "archive"},
    )
    shutil.copy2(ws / "ledger.jsonl", target / "ledger.jsonl")
    if "ledger.jsonl" not in copied:
        copied.append("ledger.jsonl")
    return {
        "ok": True,
        "archived_to": str(target),
        "files": copied,
        "summary": verify_res.get("summary", {}),
        "next": "把 archive/REPORT.md、archive/prompt.json、archive/history.md 与 verify 结果交回主会话，并在主交付 manifest 写 evolution",
    }, 0


def cmd_status(ws, args):
    out = {"ok": True, "workspace": str(ws), "slug": session_slug(ws), "round": current_round(ws)}
    out["p0_pending"] = (ws / "p0.pending").exists()
    out["criteria_frozen"] = bool((read_json_optional(ws / "criteria.json") or {}).get("frozen"))
    out["lock_errors"] = lock_errors(ws)
    out["cost_pause"] = (ws / "cost.pause").exists()
    if out["criteria_frozen"]:
        try:
            res = compute_score(ws)
            out["E"] = res["E"]
            out["coverage"] = res["coverage"]
            out["stop"] = res["stop"]
        except EvolveError as exc:
            out["score_error"] = str(exc)
    return out, 0


# ------------------------------------------------------------------ selftest


def _selftest_p0():
    return {
        "meta": {"round": 0},
        "slots": {
            "Task": {"text": "根据输入生成一份结构清晰、可检查的交付物。"},
            "Inputs": {
                "vars": {
                    "request": {"type": "string", "required": True, "desc": "用户的一句话需求"},
                    "context": {"type": "string", "required": False, "desc": "补充材料"},
                }
            },
            "Procedure": {
                "steps": [
                    {"id": "s1", "text": "读取 {request} 与 {context}，列出交付物要点。", "uses": ["request", "context"], "produces": []},
                    {"id": "s2", "text": "按要点生成正文。", "uses": ["request", "context"], "produces": ["out.result"]},
                ]
            },
            "Output": {"schema": {"result": {"type": "string", "desc": "最终交付物正文"}}},
            "Checks": {"rules": ["核对输出 {out.result} 是否覆盖全部输入要点。"]},
        },
    }


def _selftest_spec():
    return {
        "version": 1,
        "carrier": "markdown",
        "audience": "需要按固定结构交付内容的团队成员",
        "sections": ["目标", "输入", "步骤", "输出", "检查"],
        "include": [
            {"name": "包含编号步骤", "pattern": "(?m)^\\s*\\d+\\.\\s+\\S", "min": 2, "weight": 2},
            {"name": "声明输入变量", "pattern": "\\{[A-Za-z_][A-Za-z0-9_]*\\}", "min": 1, "weight": 1},
        ],
        "exclude": [{"name": "不出现绝对化承诺", "pattern": "绝对正确|保证完美", "weight": 1}],
        "measures": [{"name": "chars", "op": ">=", "value": 80, "weight": 1}],
    }


def cmd_selftest(args):
    script = Path(__file__).resolve()
    passed = 0

    def check(label, cond, extra=""):
        nonlocal passed
        if not cond:
            raise AssertionError("%s %s" % (label, extra))
        passed += 1

    def run(args_list, expect=None, raw=False):
        proc = subprocess.run(
            [sys.executable, str(script)] + args_list,
            cwd=str(PF_ROOT),
            capture_output=True,
            text=True,
            timeout=120,
        )
        if expect is not None and proc.returncode != expect:
            raise AssertionError(
                "命令 %s 期望退出 %s，实际 %s\nstdout=%s\nstderr=%s"
                % (" ".join(args_list), expect, proc.returncode, proc.stdout[-800:], proc.stderr[-400:])
            )
        if raw:
            return proc.returncode, proc.stdout
        try:
            data = json.loads(proc.stdout)
        except (json.JSONDecodeError, TypeError):
            raise AssertionError("命令 %s 未输出 JSON：%s" % (" ".join(args_list), proc.stdout[-500:]))
        return proc.returncode, data

    try:
        with tempfile.TemporaryDirectory(prefix="evolve-selftest-") as td:
            tmp = Path(td)
            rc, help_text = run(["--help"], 0, raw=True)
            check("--help", "evolve_run.py" in help_text and rc == 0)

            ws = tmp / "ws"
            _rc, d = run(["init", "--slug", "selftest", "--workspace", str(ws), "--max-rounds", "2"], 0)
            check("init 成功", d.get("ok") and (ws / "schema.json").is_file() and (ws / "ledger.jsonl").is_file())

            _rc, d = run(["spec", "audit", "--workspace", str(ws)], 3)
            check("无契约 audit=REFUSE", d.get("verdict") == "REFUSE")

            spec = _selftest_spec()
            spec_file = tmp / "spec.json"
            spec_file.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
            _rc, d = run(["spec", "import", "--file", str(spec_file), "--workspace", str(ws)], 0)
            check("spec import", d.get("ok"))
            _rc, d = run(["spec", "audit", "--workspace", str(ws)], 1)
            check("导入契约后 audit=DERIVED", d.get("verdict") == "DERIVED")
            _rc, d = run(["spec", "derive", "--workspace", str(ws)], 0)
            check("spec derive", d.get("ok") and d.get("provisional") is True)
            _rc, d = run(["spec", "freeze", "--workspace", str(ws)], 2)
            check("freeze 缺确认被拒", not d.get("ok"))
            _rc, d = run(["spec", "freeze", "--confirm", "--evidence", "用户确认契约与判据", "--workspace", str(ws)], 0)
            check("spec freeze", d.get("ok") and (ws / "criteria.lock.json").is_file())
            _rc, d = run(["spec", "audit", "--workspace", str(ws)], 0)
            check("冻结后 audit=FULL", d.get("verdict") == "FULL" and d.get("frozen") is True)

            p0 = _selftest_p0()
            p0_file = tmp / "p0.json"
            p0_file.write_text(json.dumps(p0, ensure_ascii=False), encoding="utf-8")
            _rc, d = run(["baseline", "--file", str(p0_file), "--workspace", str(ws)], 0)
            check("baseline 建立 P0", d.get("ok") and (ws / "p0.pending").is_file())

            task1_file = tmp / "task1.json"
            task1_file.write_text(json.dumps({"text": "按输入生成 Checklist，并逐项给出证据。"}, ensure_ascii=False), encoding="utf-8")
            _rc, d = run(["apply", "--slot", "Task", "--file", str(task1_file), "--workspace", str(ws)], 3)
            check("P0 未确认 apply 被拒", d.get("applied") is False)
            _rc, d = run(["score", "--write", "--workspace", str(ws)], 3)
            check("P0 未确认 score --write 被拒", not d.get("ok"))
            _rc, d = run(["p0-ack", "--workspace", str(ws)], 2)
            check("p0-ack 缺依据被拒", not d.get("ok"))
            _rc, d = run(["p0-ack", "--evidence", "用户已确认 P0 全文", "--workspace", str(ws)], 0)
            check("p0-ack 成功", d.get("ok") and not (ws / "p0.pending").exists())

            big = tmp / "big.json"
            big.write_text(json.dumps({"text": "x" * 4500}), encoding="utf-8")
            _rc, d = run(["apply", "--slot", "Task", "--file", str(big), "--workspace", str(ws)], 1)
            check("超长 Task 破坏不变式被拒", d.get("level") == "REGRESS" and current_round(ws) == 0)
            _rc, d = run(["apply", "--slot", "NoSuchSlot", "--file", str(task1_file), "--workspace", str(ws)], 2)
            check("未声明槽位被拒", not d.get("ok"))
            badshape = tmp / "badshape.json"
            badshape.write_text(json.dumps({"bogus": "x"}), encoding="utf-8")
            _rc, d = run(["apply", "--slot", "Task", "--file", str(badshape), "--workspace", str(ws)], 1)
            check("C0 形状错误被拒", d.get("level") == "C0")
            _rc, d = run(["apply", "--slot", "Task", "--file", str(task1_file), "--workspace", str(ws)], 0)
            check("apply 第 1 轮成功", d.get("ok") and d.get("round") == 1)
            check("快照 r001 存在", (ws / "history" / "r001.json").is_file())

            criteria = json.loads((ws / "criteria.json").read_text(encoding="utf-8"))
            cids = [c["id"] for c in criteria["criteria"]]
            badrec = json.dumps({"round": 1, "cid": "c999", "level": "C2", "slot": "Task", "verdict": "pass"})
            _rc, d = run(["record", "--json", badrec, "--workspace", str(ws)], 2)
            check("未知 cid 评审被拒", not d.get("ok"))
            for cid in cids:
                rec = json.dumps({"round": 1, "cid": cid, "level": "C2", "slot": "Task", "verdict": "pass", "msg": "契约通过"})
                _rc, d = run(["record", "--json", rec, "--workspace", str(ws)], 0)
                check("record %s" % cid, d.get("ok"))
            _rc, d = run(["score", "--write", "--workspace", str(ws)], 0)
            check("第 1 轮 score", d.get("ok") and d.get("E") == 1.0 and d.get("coverage") == 1.0 and d.get("written") is True)

            checks2 = tmp / "checks2.json"
            checks2.write_text(json.dumps({"rules": ["核对输出 {out.result} 是否覆盖全部输入要点，并逐条列出差异。"]}, ensure_ascii=False), encoding="utf-8")
            _rc, d = run(["cost", "check", "--workspace", str(ws)], 1)
            check("p2 超限触发成本暂停", d.get("status") == "pause" and (ws / "cost.pause").is_file())
            _rc, d = run(["apply", "--slot", "Checks", "--file", str(checks2), "--workspace", str(ws)], 4)
            check("成本暂停时 apply 返回 4", d.get("applied") is False and current_round(ws) == 1)
            _rc, d = run(["cost", "ack", "--evidence", "用户确认接受本轮成本风险", "--workspace", str(ws)], 0)
            check("成本 ack 放行", d.get("ok") and d.get("acked_round") == 1 and not (ws / "cost.pause").exists())
            _rc, d = run(["apply", "--slot", "Checks", "--file", str(checks2), "--workspace", str(ws)], 0)
            check("apply 第 2 轮成功", d.get("ok") and d.get("round") == 2)
            for cid in cids:
                rec = json.dumps({"round": 2, "cid": cid, "level": "C2", "slot": "Checks", "verdict": "fail", "msg": "未满足"})
                _rc, d = run(["record", "--json", rec, "--workspace", str(ws)], 0)
                check("record2 %s" % cid, d.get("ok"))
            _rc, d = run(["score", "--write", "--workspace", str(ws)], 0)
            check("第 2 轮停机", d.get("ok") and d.get("E") == 0.0 and "max_rounds" in (d.get("stop") or []) and "no_improvement" in (d.get("stop") or []))

            _rc, d = run(["verify", "--workspace", str(ws)], 0)
            check("verify 通过", d.get("ok") is True and d.get("summary", {}).get("round") == 2)
            check("verify summary E", d.get("summary", {}).get("E") == 0.0)

            bad = tmp / "bad_records"
            shutil.copytree(ws, bad)
            with (bad / "records.jsonl").open("a", encoding="utf-8") as fh:
                fh.write("{broken\n")
            _rc, d = run(["verify", "--workspace", str(bad)], 1)
            check("坏 JSONL 被 verify 拒绝", d.get("ok") is False)

            bad2 = tmp / "bad_prompt"
            shutil.copytree(ws, bad2)
            p = json.loads((bad2 / "prompt.json").read_text(encoding="utf-8"))
            p["slots"]["Task"]["text"] = "被篡改的 Task"
            (bad2 / "prompt.json").write_text(json.dumps(p, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            _rc, d = run(["verify", "--workspace", str(bad2)], 1)
            check("篡改 prompt 被 verify 拒绝", d.get("ok") is False)

            bad3 = tmp / "bad_lock"
            shutil.copytree(ws, bad3)
            (bad3 / "criteria.json").write_text((bad3 / "criteria.json").read_text(encoding="utf-8") + "\n", encoding="utf-8")
            _rc, d = run(["verify", "--workspace", str(bad3)], 1)
            check("判据锁漂移被 verify 拒绝", d.get("ok") is False)

            bad4 = tmp / "bad_index"
            shutil.copytree(ws, bad4)
            (bad4 / "index.json").unlink()
            _rc, d = run(["verify", "--workspace", str(bad4)], 1)
            check("缺索引被 verify 拒绝", d.get("ok") is False)

            _rc, d = run(["archive", "--workspace", str(ws)], 0)
            check("archive 成功", d.get("ok") and (ws / "archive" / "REPORT.md").is_file())
            for name in ("prompt.json", "history.md", "criteria.json", "criteria.lock.json", "ledger.jsonl"):
                check("归档含 %s" % name, (ws / "archive" / name).is_file())
            _rc, d = run(["verify", "--workspace", str(ws)], 0)
            check("归档后 verify 仍通过", d.get("ok") is True)

            ws2 = tmp / "ws_cost"
            _rc, d = run(["init", "--slug", "costcase", "--workspace", str(ws2), "--max-rounds", "3"], 0)
            inv = json.loads((ws2 / "invariants.json").read_text(encoding="utf-8"))
            for item in inv["invariants"]:
                if item.get("kind") == "max_chars":
                    item["value"] = 50000
            (ws2 / "invariants.json").write_text(json.dumps(inv, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            limits = json.loads((ws2 / "cost-limits.json").read_text(encoding="utf-8"))
            limits["prompt_growth"] = 0.05
            (ws2 / "cost-limits.json").write_text(json.dumps(limits, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            run(["spec", "import", "--file", str(spec_file), "--workspace", str(ws2)], 0)
            run(["spec", "derive", "--workspace", str(ws2)], 0)
            run(["spec", "freeze", "--confirm", "--evidence", "用户确认成本测试判据", "--workspace", str(ws2)], 0)
            run(["baseline", "--file", str(p0_file), "--workspace", str(ws2)], 0)
            run(["p0-ack", "--evidence", "用户确认 P0", "--workspace", str(ws2)], 0)
            huge = tmp / "huge1.json"
            huge.write_text(json.dumps({"text": "y" * 1500}), encoding="utf-8")
            _rc, d = run(["apply", "--slot", "Task", "--file", str(huge), "--workspace", str(ws2)], 4)
            check("成本超限 apply 返回 4", (ws2 / "cost.pause").is_file() and not (ws2 / "history" / "r001.json").exists())
            _rc, d = run(["cost", "ack", "--workspace", str(ws2)], 2)
            check("cost ack 缺依据被拒", not d.get("ok"))
            _rc, d = run(["cost", "ack", "--evidence", "用户确认接受成本风险", "--workspace", str(ws2)], 0)
            check("cost ack 成功", d.get("ok") and not (ws2 / "cost.pause").exists())
            _rc, d = run(["apply", "--slot", "Task", "--file", str(huge), "--workspace", str(ws2)], 0)
            check("ack 后重试成功", d.get("ok") and d.get("round") == 1)
            huge2 = tmp / "huge2.json"
            huge2.write_text(json.dumps({"text": "z" * 3000}), encoding="utf-8")
            _rc, d = run(["apply", "--slot", "Task", "--file", str(huge2), "--workspace", str(ws2)], 4)
            check("ack 只放行当前轮", d.get("applied") is False and (ws2 / "cost.pause").is_file())

        emit({"ok": True, "tests": passed, "passed": passed, "failed": 0, "suites": ["workspace", "spec", "p0", "apply", "record", "score", "verify", "archive", "cost"]})
        return 0
    except Exception as exc:  # noqa: BLE001
        emit({"ok": False, "tests": passed, "passed": passed, "failed": 1, "error": str(exc)})
        return 1


# ------------------------------------------------------------------ main


USAGE = """Recursive Evolver (RMP-RE) controller

Usage (from the Prompt Foundry root):
  python recursive-evolver/checks/evolve_run.py [--workspace DIR | --slug SLUG] <command> [options]

Commands:
  init --slug SLUG [--max-rounds N] [--workspace DIR]
  spec import --file spec.json
  spec audit
  spec derive
  spec freeze --confirm --evidence "<user confirmation>"
  spec check --artifact FILE
  baseline --file p0.json [--force]
  p0-ack --evidence "<user confirmation of P0>"
  record --json '<record>' | --file record.json
  score [--write] [--round N]
  apply --slot NAME --file new_slot.json | --json '<slot payload>'
  check [--file prompt.json]
  diff [OLD.json NEW.json]
  cost check | show | ack --evidence "<reason>" | record --input N --output N | limits
  verify [--workspace DIR]
  history [--out FILE]
  archive [--force]
  status
  selftest
  --help

Workspace defaults to foundry-run/<slug>/evolution/ under the Prompt Foundry root.
Exit codes: 0 ok/pass, 1 rejected/finding, 2 usage/input error,
            3 criteria/P0 not confirmed or lock drift, 4 cost guard pause.
"""


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
        sys.stdout.write(USAGE)
        return 0
    if argv[0] == "selftest":
        return cmd_selftest(argv[1:])
    try:
        ws_arg, slug, rest = extract_global(argv)
        if not rest:
            raise EvolveError("缺少命令；见 --help", 2)
        cmd = rest[0]
        args = rest[1:]
        if cmd == "init":
            payload, code = cmd_init(ws_arg, slug, args)
        else:
            ws = resolve_workspace(ws_arg, slug)
            if cmd == "spec":
                payload, code = cmd_spec(ws, args)
            elif cmd == "baseline":
                payload, code = cmd_baseline(ws, args)
            elif cmd == "p0-ack":
                payload, code = cmd_p0_ack(ws, args)
            elif cmd == "apply":
                payload, code = cmd_apply(ws, args)
            elif cmd == "check":
                payload, code = cmd_check(ws, args)
            elif cmd == "diff":
                payload, code = cmd_diff(ws, args)
            elif cmd == "record":
                payload, code = cmd_record(ws, args)
            elif cmd == "score":
                payload, code = cmd_score(ws, args)
            elif cmd == "cost":
                payload, code = cmd_cost(ws, args)
            elif cmd == "verify":
                payload, code = cmd_verify(ws, args)
            elif cmd == "history":
                return cmd_history(ws, args)
            elif cmd == "archive":
                payload, code = cmd_archive(ws, args)
            elif cmd == "status":
                payload, code = cmd_status(ws, args)
            else:
                raise EvolveError("未知命令：%s" % cmd, 2)
        emit(payload)
        return code
    except EvolveError as exc:
        payload = {"ok": False, "error": str(exc)}
        payload.update(exc.payload or {})
        emit(payload)
        return exc.code


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        sys.exit(130)
