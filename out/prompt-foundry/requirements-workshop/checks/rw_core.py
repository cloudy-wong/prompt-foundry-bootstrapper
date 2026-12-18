"""Requirements Workshop core logic.

Deterministic helpers used by rw_run.py: domain detection, precheck triage,
structured validation and report rendering. Standard library only.
"""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_VERSION = "1.0"
THRESHOLD = 0.8
STATUSES = ("covered", "partial", "missing")
SEVERITIES = ("critical", "high", "medium", "low", "none")
PRIORITIES = ("must", "should", "could")
RESOLUTIONS = ("supplemented", "clarified", "original")
CALIBRATION_DECISIONS = ("keep", "add", "remove", "note")
EXCLUSION_BASES = ("user", "assumption")
SEPARATOR_RE = re.compile(r"[\s\u3000\-_/\\.,，。、:：;；!！?？()（）\[\]【】{}]+")
_DOMAIN_INDEX_CACHE: dict[int, tuple[object, dict]] = {}

HINT_RULES = (
    ("steam", re.compile(r"steam|蒸汽平台", re.IGNORECASE), "Steam 发行：补充平台商店、成就、云存档与 Steamworks 交付"),
    ("multiplayer", re.compile(r"联机|多人|合作|对战|co-?op|multiplayer", re.IGNORECASE), "联机：补充账号、网络同步、反作弊与运营"),
    ("modding", re.compile(r"模组|mod\b|创意工坊|workshop|ugc", re.IGNORECASE), "UGC/模组：补充 SDK、上传审核、版权与社区治理"),
    ("mobile", re.compile(r"手机|移动端|安卓|android|ios|app store", re.IGNORECASE), "移动端：补充权限、机型兼容与商店合规"),
    ("monetization", re.compile(r"买断|内购|付费|订阅|DLC|抽卡|定价", re.IGNORECASE), "商业化：补充定价、付费点、伦理与平台规则"),
    ("campaign", re.compile(r"战役|剧情|叙事|关卡", re.IGNORECASE), "内容：补充战役/叙事结构、进度与内容规模"),
    ("ai", re.compile(r"\bAI\b|人工智能|机器人", re.IGNORECASE), "AI：补充行为目标、难度、可解释性与测试"),
    ("data", re.compile(r"数据|分析|埋点|隐私|合规", re.IGNORECASE), "数据与合规：补充指标、隐私、保留与审计"),
)

REQUIRED_ARTIFACTS = (
    "PRECHECK.json",
    "PRECHECK.md",
    "RW_REPORT.md",
    "requirements-pack.json",
)


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _read_json(path: Path):
    with Path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _md_cell(value) -> str:
    text = "" if value is None else str(value)
    return text.replace("|", "\\|").replace("\n", " ").strip()


def _md_bool(value) -> str:
    return "是" if value else "否"


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _domain_errors(data) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["domain baseline must be a JSON object"]
    for key in ("domain", "label", "signals", "layers"):
        if key not in data:
            errors.append(f"domain baseline missing {key}")
    if not _text(data.get("domain")):
        errors.append("domain baseline needs non-empty domain")
    if not isinstance(data.get("signals"), list) or not data.get("signals"):
        errors.append(f"domain {data.get('domain')!r} needs a non-empty signals array")
    layers = data.get("layers")
    if not isinstance(layers, list) or not layers:
        errors.append(f"domain {data.get('domain')!r} needs non-empty layers")
        return errors
    seen: set[str] = set()
    for li, layer in enumerate(layers, start=1):
        if not isinstance(layer, dict):
            errors.append(f"layer {li} must be an object")
            continue
        if not _text(layer.get("id")) or not _text(layer.get("name")):
            errors.append(f"layer {li} needs id and name")
        dims = layer.get("dimensions")
        if not isinstance(dims, list) or not dims:
            errors.append(f"layer {layer.get('id')} needs non-empty dimensions")
            continue
        for di, dim in enumerate(dims, start=1):
            if not isinstance(dim, dict):
                errors.append(f"layer {layer.get('id')} dimension {di} must be an object")
                continue
            did = dim.get("id")
            if not _text(did):
                errors.append(f"layer {layer.get('id')} dimension {di} needs id")
                continue
            if did in seen:
                errors.append(f"duplicate dimension id in domain: {did}")
            seen.add(did)
            for key in ("name", "need", "acceptance"):
                if not _text(dim.get(key)):
                    errors.append(f"dimension {did} needs non-empty {key}")
            if not isinstance(dim.get("critical"), bool):
                errors.append(f"dimension {did} needs boolean critical")
            if not isinstance(dim.get("signals"), list) or not dim.get("signals"):
                errors.append(f"dimension {did} needs non-empty signals")
    return errors


def normalize_signal_text(value) -> str:
    """Normalize text for deterministic signal matching (NFKC, casefold, no separators)."""
    text = unicodedata.normalize("NFKC", str(value)).casefold()
    return SEPARATOR_RE.sub("", text)


def _domain_signal_index(domain_data: dict) -> dict:
    """Precompute normalized top-level and per-dimension signals for one domain."""
    cached = _DOMAIN_INDEX_CACHE.get(id(domain_data))
    if cached is not None and cached[0] is domain_data:
        return cached[1]
    dims = flat_dims(domain_data)
    index = {
        "signals": [normalize_signal_text(item) for item in domain_data.get("signals", [])],
        "dims": {dim["id"]: [normalize_signal_text(item) for item in dim.get("signals", [])] for dim in dims},
    }
    _DOMAIN_INDEX_CACHE[id(domain_data)] = (domain_data, index)
    return index


def load_domains(baselines_dir: Path) -> dict:
    domains: dict[str, dict] = {}
    baselines_dir = Path(baselines_dir)
    for path in sorted(baselines_dir.glob("*.json")):
        data = _read_json(path)
        errors = _domain_errors(data)
        if errors:
            raise ValueError(f"invalid domain baseline {path.name}: " + "; ".join(errors))
        domain = data["domain"]
        if domain in domains:
            raise ValueError(f"duplicate domain baseline: {domain}")
        domains[domain] = data
    if "general" not in domains:
        raise ValueError("missing general fallback domain baseline")
    for required in ("game", "software"):
        if required not in domains:
            raise ValueError(f"missing required domain baseline: {required}")
    return domains


def flat_dims(domain_data: dict) -> list[dict]:
    dims: list[dict] = []
    for layer in domain_data["layers"]:
        for dim in layer["dimensions"]:
            item = dict(dim)
            item["layer"] = layer["id"]
            item["layer_name"] = layer["name"]
            dims.append(item)
    return dims


def detect_domain(text: str, domains: dict) -> tuple[str, dict]:
    haystack = normalize_signal_text(text or "")
    scores: dict[str, int] = {}
    for domain, data in domains.items():
        signals = _domain_signal_index(data)["signals"]
        scores[domain] = sum(1 for signal in signals if signal and signal in haystack)
    best = max(scores.values()) if scores else 0
    if best <= 0:
        return "general", scores
    tied = {domain for domain, score in scores.items() if score == best}
    for preferred in ("game", "software", "general"):
        if preferred in tied:
            return preferred, scores
    return sorted(tied)[0], scores


def _dynamic_hints(text: str) -> list[dict]:
    hints: list[dict] = []
    for key, pattern, advice in HINT_RULES:
        match = pattern.search(text or "")
        if match:
            hints.append({"key": key, "matched": match.group(0), "advice": advice})
    return hints


def precheck_text(text: str, domains: dict, domain: str | None = None) -> dict:
    if domain is None:
        resolved, scores = detect_domain(text, domains)
        domain_source = "auto"
    else:
        resolved = domain
        domain_source = "user"
        scores = {}
    if resolved not in domains:
        raise ValueError(f"unknown domain: {resolved}")
    data = domains[resolved]
    dims = flat_dims(data)
    index = _domain_signal_index(data)
    haystack = normalize_signal_text(text or "")
    covered: list[dict] = []
    missing: list[dict] = []
    for dim in dims:
        normalized_signals = index["dims"].get(dim["id"], [])
        hits = [
            signal
            for signal, normalized in zip(dim["signals"], normalized_signals)
            if normalized and normalized in haystack
        ]
        if hits:
            covered.append(
                {
                    "id": dim["id"],
                    "name": dim["name"],
                    "layer": dim["layer"],
                    "critical": bool(dim.get("critical")),
                    "matched_signals": hits,
                }
            )
        else:
            missing.append(
                {
                    "id": dim["id"],
                    "name": dim["name"],
                    "layer": dim["layer"],
                    "critical": bool(dim.get("critical")),
                }
            )
    total = len(dims)
    ratio = round(len(covered) / total, 4) if total else 1.0
    critical_missing = [item for item in missing if item["critical"]]
    if critical_missing:
        decision = "RW_REQUIRED"
    elif ratio < THRESHOLD:
        decision = "RW_REQUIRED"
    elif missing:
        decision = "PASS_WITH_NOTES"
    else:
        decision = "PASS"
    reasons: list[str] = []
    if critical_missing:
        reasons.append(
            "关键维度缺失：" + "、".join(item["id"] for item in critical_missing[:12])
            + (" 等" if len(critical_missing) > 12 else "")
        )
    if ratio < THRESHOLD:
        reasons.append(f"整体维度覆盖率 {ratio:.0%} 低于阈值 {THRESHOLD:.0%}")
    if missing and not critical_missing and ratio >= THRESHOLD:
        reasons.append("仅剩非关键维度：" + "、".join(item["id"] for item in missing[:12]))
    if not missing:
        reasons.append("领域骨架的全部维度均有对应信号覆盖")
    return {
        "schema_version": SCHEMA_VERSION,
        "created_at": now_iso(),
        "domain": resolved,
        "domain_source": domain_source,
        "domain_scores": scores,
        "decision": decision,
        "rw_required": decision == "RW_REQUIRED",
        "threshold": THRESHOLD,
        "coverage_ratio": ratio,
        "covered_count": len(covered),
        "total": total,
        "covered": covered,
        "missing": missing,
        "critical_missing": critical_missing,
        "dynamic_hints": _dynamic_hints(text),
        "reasons": reasons,
        "note": "预检是关键词分诊，不是语义充分性证明；完整审计会逐维度复核。",
    }


def _skeleton_index(domain_data: dict) -> dict[str, tuple[str, str, dict]]:
    index: dict[str, tuple[str, str, dict]] = {}
    for layer in domain_data["layers"]:
        for dim in layer["dimensions"]:
            index[dim["id"]] = (layer["id"], layer["name"], dim)
    return index


def baseline_review(baseline: dict, domain_data: dict, expected_domain: str | None = None) -> tuple[list[dict], list[str]]:
    errors: list[str] = []
    if not isinstance(baseline, dict):
        return [], ["C_BASELINE.json 必须是 JSON 对象"]
    expected = expected_domain or domain_data["domain"]
    if baseline.get("domain") != expected:
        errors.append(f"C_BASELINE.domain 应为 {expected!r}，实际为 {baseline.get('domain')!r}")
    if not _text(baseline.get("product")):
        errors.append("C_BASELINE.product 不能为空")
    if not _text(baseline.get("core_value")):
        errors.append("C_BASELINE.core_value 不能为空")
    layers = baseline.get("layers")
    if not isinstance(layers, list) or not layers:
        return [], errors + ["C_BASELINE.layers 必须是非空数组"]
    skel = _skeleton_index(domain_data)
    included: list[dict] = []
    included_ids: set[str] = set()
    layer_ids: set[str] = set()
    for li, layer in enumerate(layers, start=1):
        if not isinstance(layer, dict):
            errors.append(f"C_BASELINE 第 {li} 层必须是对象")
            continue
        layer_id = layer.get("id")
        layer_name = layer.get("name")
        if not _text(layer_id) or not _text(layer_name):
            errors.append(f"C_BASELINE 第 {li} 层需要 id 与 name")
            continue
        if layer_id in layer_ids:
            errors.append(f"C_BASELINE 层 id 重复：{layer_id}")
        layer_ids.add(layer_id)
        dims = layer.get("dimensions")
        if not isinstance(dims, list) or not dims:
            errors.append(f"C_BASELINE 层 {layer_id} 必须有非空 dimensions")
            continue
        for dim in dims:
            if not isinstance(dim, dict):
                errors.append(f"C_BASELINE 层 {layer_id} 含非对象维度")
                continue
            did = dim.get("id")
            if not _text(did):
                errors.append(f"C_BASELINE 层 {layer_id} 有维度缺少 id")
                continue
            if did in included_ids:
                errors.append(f"C_BASELINE 维度 id 重复：{did}")
                continue
            if not _text(dim.get("name")):
                errors.append(f"C_BASELINE 维度 {did} 缺少 name")
            if not isinstance(dim.get("critical"), bool):
                errors.append(f"C_BASELINE 维度 {did} 的 critical 必须是布尔值")
            if not _text(dim.get("need")):
                errors.append(f"C_BASELINE 维度 {did} 缺少 need")
            origin = dim.get("origin")
            if origin not in ("domain_skeleton", "dynamic", "user"):
                errors.append(f"C_BASELINE 维度 {did} 的 origin 必须是 domain_skeleton/dynamic/user")
            if did in skel:
                s_layer, _, s_dim = skel[did]
                if origin != "domain_skeleton":
                    errors.append(f"骨架维度 {did} 的 origin 应为 domain_skeleton")
                if layer_id != s_layer:
                    errors.append(f"骨架维度 {did} 应位于层 {s_layer}")
                if s_dim.get("critical") and not dim.get("critical"):
                    errors.append(f"关键维度 {did} 不能被降级为非关键")
            else:
                if origin not in ("dynamic", "user"):
                    errors.append(f"新增维度 {did} 的 origin 必须是 dynamic 或 user")
                if not _text(dim.get("reason")):
                    errors.append(f"新增维度 {did} 需要 non-empty reason")
            included_ids.add(did)
            included.append(
                {
                    "id": did,
                    "name": dim.get("name"),
                    "layer": layer_id,
                    "layer_name": layer_name,
                    "critical": bool(dim.get("critical")),
                    "origin": origin,
                    "need": dim.get("need"),
                    "reason": dim.get("reason", ""),
                }
            )
    exclusions = baseline.get("exclusions", [])
    if not isinstance(exclusions, list):
        errors.append("C_BASELINE.exclusions 必须是数组")
        exclusions = []
    excluded_ids: set[str] = set()
    for item in exclusions:
        if not isinstance(item, dict):
            errors.append("exclusion 必须是对象")
            continue
        did = item.get("dimension_id")
        if did not in skel:
            errors.append(f"排除项引用未知骨架维度：{did!r}")
            continue
        if did in excluded_ids:
            errors.append(f"排除项重复：{did}")
        excluded_ids.add(did)
        if did in included_ids:
            errors.append(f"维度 {did} 同时被纳入和排除")
        if not _text(item.get("reason")):
            errors.append(f"排除项 {did} 需要 reason")
        basis = item.get("basis")
        if basis not in EXCLUSION_BASES:
            errors.append(f"排除项 {did} 的 basis 必须是 user 或 assumption")
        if skel[did][2].get("critical") and basis != "user":
            errors.append(f"关键维度 {did} 只有在用户确认（basis=user）时才能排除")
        if basis == "user" and item.get("confirmed_by_user") is not True:
            errors.append(f"排除项 {did} 的 basis=user 时需要 confirmed_by_user=true")
    missing_skeleton = sorted(set(skel) - included_ids - excluded_ids)
    if missing_skeleton:
        errors.append("C_BASELINE 静默漏掉骨架维度：" + "、".join(missing_skeleton[:20]))
    calibration = baseline.get("calibration")
    if not isinstance(calibration, list) or not calibration:
        errors.append("C_BASELINE.calibration 必须是非空数组（记录用户校正或默认采用）")
    else:
        for i, item in enumerate(calibration, start=1):
            if not isinstance(item, dict):
                errors.append(f"calibration 第 {i} 项必须是对象")
                continue
            if item.get("decision") not in CALIBRATION_DECISIONS:
                errors.append(f"calibration 第 {i} 项 decision 无效")
            if not _text(item.get("reason")):
                errors.append(f"calibration 第 {i} 项需要 reason")
        extra_dims = [d for d in included if d["origin"] in ("dynamic", "user")]
        if extra_dims and not any(item.get("decision") == "add" for item in calibration if isinstance(item, dict)):
            errors.append("存在动态/用户新增维度时，calibration 至少需要一条 decision=add 记录")
        if exclusions and not any(item.get("decision") == "remove" for item in calibration if isinstance(item, dict)):
            errors.append("存在排除项时，calibration 至少需要一条 decision=remove 记录")
    return included, errors


def coverage_review(coverage: dict, dims: list[dict], baseline: dict) -> tuple[list[dict], list[str]]:
    errors: list[str] = []
    if not isinstance(coverage, dict):
        return [], ["COVERAGE.json 必须是 JSON 对象"]
    if coverage.get("domain") != baseline.get("domain"):
        errors.append(f"COVERAGE.domain 应为 {baseline.get('domain')!r}")
    rows = coverage.get("rows")
    if not isinstance(rows, list):
        return [], errors + ["COVERAGE.rows 必须是数组"]
    dim_by_id = {d["id"]: d for d in dims}
    seen: set[str] = set()
    normalized: dict[str, dict] = {}
    for row in rows:
        if not isinstance(row, dict):
            errors.append("coverage 行必须是对象")
            continue
        did = row.get("dimension_id")
        if did not in dim_by_id:
            errors.append(f"coverage 引用了不存在或未纳入的维度：{did!r}")
            continue
        if did in seen:
            errors.append(f"coverage 维度重复：{did}")
            continue
        seen.add(did)
        status = row.get("status")
        severity = row.get("severity")
        if status not in STATUSES:
            errors.append(f"{did} 状态必须是 covered/partial/missing")
        if severity not in SEVERITIES:
            errors.append(f"{did} severity 必须是 critical/high/medium/low/none")
        if not _text(row.get("evidence")):
            errors.append(f"{did} 需要 evidence（引用原请求或明确说明未提及）")
        gap = row.get("gap", "")
        if status in ("missing", "partial") and not _text(gap):
            errors.append(f"{did} 为 {status} 时 gap 不能为空")
        if status == "covered" and severity != "none":
            errors.append(f"{did} 为 covered 时 severity 应为 none")
        if status in ("missing", "partial") and severity == "none":
            errors.append(f"{did} 为 {status} 时 severity 不能为 none")
        normalized[did] = {
            "dimension_id": did,
            "name": dim_by_id[did]["name"],
            "layer": dim_by_id[did]["layer"],
            "critical": dim_by_id[did]["critical"],
            "status": status,
            "severity": severity,
            "evidence": row.get("evidence"),
            "gap": gap,
        }
    missing_rows = [d["id"] for d in dims if d["id"] not in seen]
    if missing_rows:
        errors.append("COVERAGE 缺少维度行：" + "、".join(missing_rows[:20]))
    ordered = [normalized[d["id"]] for d in dims if d["id"] in normalized]
    return ordered, errors


def coverage_summary(rows: list[dict]) -> dict:
    return {
        "total": len(rows),
        "covered": sum(1 for row in rows if row["status"] == "covered"),
        "partial": sum(1 for row in rows if row["status"] == "partial"),
        "missing": sum(1 for row in rows if row["status"] == "missing"),
        "critical_gaps": sum(1 for row in rows if row["status"] in ("missing", "partial") and row.get("critical")),
    }


def requirements_review(requirements: dict, dims: list[dict], coverage_rows: list[dict]) -> tuple[list[dict], list[str], list[str]]:
    errors: list[str] = []
    dim_ids = {d["id"] for d in dims}
    if not isinstance(requirements, dict):
        return [], ["REQUIREMENTS.json 必须是 JSON 对象"], []
    items = requirements.get("requirements")
    if not isinstance(items, list):
        return [], ["REQUIREMENTS.requirements 必须是数组"], []
    seen: set[str] = set()
    by_dim: dict[str, list[str]] = {}
    for item in items:
        if not isinstance(item, dict):
            errors.append("requirement 条目必须是对象")
            continue
        rid = item.get("id")
        did = item.get("dimension_id")
        if not _text(rid):
            errors.append("requirement 需要 id")
        elif rid in seen:
            errors.append(f"requirement id 重复：{rid}")
        elif _text(rid):
            seen.add(rid)
        if did not in dim_ids:
            errors.append(f"requirement {rid} 引用了未纳入的维度 {did!r}")
        for key in ("title", "requirement", "acceptance"):
            if not _text(item.get(key)):
                errors.append(f"requirement {rid} 需要非空 {key}")
        if item.get("priority") not in PRIORITIES:
            errors.append(f"requirement {rid} priority 必须是 must/should/could")
        if item.get("resolution") not in RESOLUTIONS:
            errors.append(f"requirement {rid} resolution 必须是 supplemented/clarified/original")
        if _text(rid) and did in dim_ids:
            by_dim.setdefault(did, []).append(rid)
    unresolved: list[str] = []
    for row in coverage_rows:
        if row["status"] in ("missing", "partial") and row["dimension_id"] not in by_dim:
            unresolved.append(row["dimension_id"])
            errors.append(f"缺口未闭合：{row['dimension_id']}（{row['status']}）没有任何需求条目")
    return items, errors, unresolved


def decisions_review(decisions: dict, dims: list[dict]) -> list[str]:
    errors: list[str] = []
    if not isinstance(decisions, dict):
        return ["DECISIONS.json 必须是 JSON 对象"]
    dim_ids = {d["id"] for d in dims}
    for key in ("assumptions", "questions"):
        if not isinstance(decisions.get(key), list):
            errors.append(f"DECISIONS.{key} 必须是数组")
    assumptions = decisions.get("assumptions") if isinstance(decisions.get("assumptions"), list) else []
    questions = decisions.get("questions") if isinstance(decisions.get("questions"), list) else []
    seen: set[str] = set()
    for i, item in enumerate(assumptions, start=1):
        if not isinstance(item, dict):
            errors.append(f"assumption 第 {i} 项必须是对象")
            continue
        for key in ("id", "text", "basis", "impact"):
            if not _text(item.get(key)):
                errors.append(f"assumption 第 {i} 项需要非空 {key}")
        rid = item.get("id")
        if _text(rid):
            if rid in seen:
                errors.append(f"decision id 重复：{rid}")
            seen.add(rid)
        for did in item.get("dimension_ids", []) if isinstance(item.get("dimension_ids", []), list) else []:
            if did not in dim_ids:
                errors.append(f"assumption {rid} 引用未知维度 {did}")
    for i, item in enumerate(questions, start=1):
        if not isinstance(item, dict):
            errors.append(f"question 第 {i} 项必须是对象")
            continue
        for key in ("id", "text", "default"):
            if not _text(item.get(key)):
                errors.append(f"question 第 {i} 项需要非空 {key}")
        rid = item.get("id")
        if _text(rid):
            if rid in seen:
                errors.append(f"decision id 重复：{rid}")
            seen.add(rid)
        for did in item.get("dimension_ids", []) if isinstance(item.get("dimension_ids", []), list) else []:
            if did not in dim_ids:
                errors.append(f"question {rid} 引用未知维度 {did}")
    return errors


def precheck_markdown(precheck: dict) -> str:
    lines = [
        "# RW 预检",
        "",
        f"- 领域：{precheck['domain']}（{precheck['domain_source']}）",
        f"- 决策：**{precheck['decision']}**",
        f"- 维度覆盖：{precheck['covered_count']}/{precheck['total']}（{precheck['coverage_ratio']:.0%}）",
        f"- 阈值：{precheck['threshold']:.0%}",
        "",
        "## 原因",
    ]
    lines.extend(f"- {reason}" for reason in precheck.get("reasons", [])) or ["- 无"]
    lines.extend(["", "## 关键缺口"])
    if precheck.get("critical_missing"):
        lines.extend(
            f"- `{item['id']}` {item['name']}" for item in precheck["critical_missing"]
        )
    else:
        lines.append("- 无关键维度缺口")
    lines.extend(["", "## 已匹配维度"])
    if precheck.get("covered"):
        lines.extend(
            f"- `{item['id']}` {item['name']}（信号：{'、'.join(item['matched_signals'])}）"
            for item in precheck["covered"]
        )
    else:
        lines.append("- 无")
    lines.extend(["", "## 动态扩展提示"])
    if precheck.get("dynamic_hints"):
        lines.extend(f"- {item['advice']}（触发词：{item['matched']}）" for item in precheck["dynamic_hints"])
    else:
        lines.append("- 无")
    lines.extend(["", f"> {precheck.get('note', '')}", ""])
    return "\n".join(lines)


def _baseline_markdown(baseline: dict, dims: list[dict]) -> str:
    lines = [
        "# 完整产物 C 基线",
        "",
        f"- 领域：{baseline.get('domain')}",
        f"- 产品：{baseline.get('product')}",
        f"- 核心价值：{baseline.get('core_value')}",
        f"- 纳入维度数：{len(dims)}",
        "",
        "## 层与维度",
    ]
    current = None
    for dim in dims:
        if dim["layer"] != current:
            current = dim["layer"]
            lines.extend(["", f"### {dim['layer_name']}（`{dim['layer']}`）", "", "| 维度 | 关键 | 来源 | C 要求 |", "|---|---|---|---|"])
        lines.append(
            f"| `{dim['id']}` {_md_cell(dim['name'])} | {_md_bool(dim['critical'])} | "
            f"{dim['origin']} | {_md_cell(dim['need'])} |"
        )
    exclusions = baseline.get("exclusions", [])
    lines.extend(["", "## 排除项"])
    if exclusions:
        lines.extend(["| 维度 | 依据 | 已确认 | 原因 |", "|---|---|---|---|"])
        for item in exclusions:
            lines.append(
                f"| `{item.get('dimension_id')}` | {item.get('basis')} | "
                f"{_md_bool(item.get('confirmed_by_user'))} | {_md_cell(item.get('reason'))} |"
            )
    else:
        lines.append("- 无")
    lines.extend(["", "## 校准记录", "", "| 决策 | 对象 | 来源 | 原因 |", "|---|---|---|---|"])
    for item in baseline.get("calibration", []):
        lines.append(
            f"| {item.get('decision')} | {_md_cell(item.get('target', ''))} | "
            f"{_md_cell(item.get('source', ''))} | {_md_cell(item.get('reason'))} |"
        )
    lines.append("")
    return "\n".join(lines)


def _coverage_markdown(coverage: dict, rows: list[dict]) -> str:
    summary = coverage_summary(rows)
    lines = [
        "# 覆盖矩阵",
        "",
        f"- 领域：{coverage.get('domain')}",
        f"- 维度：{summary['total']}；covered {summary['covered']}；partial {summary['partial']}；missing {summary['missing']}",
        f"- 关键维度缺口：{summary['critical_gaps']}",
        "",
        "| 维度 | 层 | 关键 | 状态 | 严重度 | 原需求证据 | 缺口 |",
        "|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        lines.append(
            f"| `{row['dimension_id']}` {_md_cell(row['name'])} | {row['layer']} | {_md_bool(row['critical'])} | "
            f"{row['status']} | {row['severity']} | {_md_cell(row['evidence'])} | {_md_cell(row['gap'])} |"
        )
    lines.append("")
    return "\n".join(lines)


def _gap_rows(rows: list[dict], requirements: list[dict]) -> list[dict]:
    by_dim: dict[str, list[str]] = {}
    for item in requirements:
        by_dim.setdefault(item.get("dimension_id"), []).append(item.get("id"))
    gaps = []
    for row in rows:
        if row["status"] in ("missing", "partial"):
            refs = by_dim.get(row["dimension_id"], [])
            gaps.append(
                {
                    "dimension_id": row["dimension_id"],
                    "name": row["name"],
                    "status": row["status"],
                    "severity": row["severity"],
                    "critical": row["critical"],
                    "gap": row["gap"],
                    "resolved_by": refs,
                    "resolved": bool(refs),
                }
            )
    return gaps


def _gaps_markdown(gaps: list[dict]) -> str:
    lines = ["# 缺口清单", ""]
    if not gaps:
        lines.extend(["无缺口。", ""])
        return "\n".join(lines)
    lines.extend(["| 维度 | 状态 | 严重度 | 缺口 | 闭合物 |", "|---|---|---|---|---|"])
    for gap in gaps:
        refs = "、".join(f"`{rid}`" for rid in gap["resolved_by"]) if gap["resolved_by"] else "未闭合"
        lines.append(
            f"| `{gap['dimension_id']}` {_md_cell(gap['name'])} | {gap['status']} | {gap['severity']} | "
            f"{_md_cell(gap['gap'])} | {refs} |"
        )
    lines.append("")
    return "\n".join(lines)


def _requirements_markdown(items: list[dict]) -> str:
    lines = ["# 补齐后的需求", ""]
    if not items:
        lines.extend(["本次审计无需要补充的需求条目。", ""])
        return "\n".join(lines)
    lines.extend(["| ID | 维度 | 标题 | 需求 | 验收标准 | 优先级 | 来源 |", "|---|---|---|---|---|---|---|"])
    for item in items:
        lines.append(
            f"| `{item.get('id')}` | `{item.get('dimension_id')}` | {_md_cell(item.get('title'))} | "
            f"{_md_cell(item.get('requirement'))} | {_md_cell(item.get('acceptance'))} | "
            f"{item.get('priority')} | {item.get('resolution')} |"
        )
    lines.append("")
    return "\n".join(lines)


def _decisions_markdown(decisions: dict) -> str:
    lines = ["# 假设与待决策", "", "## 已采用假设"]
    assumptions = decisions.get("assumptions", [])
    if assumptions:
        lines.extend(["| ID | 假设 | 依据 | 影响 |", "|---|---|---|---|"])
        for item in assumptions:
            lines.append(
                f"| `{item.get('id')}` | {_md_cell(item.get('text'))} | {_md_cell(item.get('basis'))} | {_md_cell(item.get('impact'))} |"
            )
    else:
        lines.append("- 无")
    lines.extend(["", "## 建议确认的问题"])
    questions = decisions.get("questions", [])
    if questions:
        lines.extend(["| ID | 问题 | 默认路径 | 影响维度 |", "|---|---|---|---|"])
        for item in questions:
            dims = "、".join(item.get("dimension_ids", [])) or "—"
            lines.append(
                f"| `{item.get('id')}` | {_md_cell(item.get('text'))} | {_md_cell(item.get('default'))} | {dims} |"
            )
    else:
        lines.append("- 无")
    lines.append("")
    return "\n".join(lines)


def _report_markdown(state: dict, precheck: dict, baseline: dict, rows: list[dict], gaps: list[dict], items: list[dict], decisions: dict) -> str:
    summary = coverage_summary(rows)
    unresolved = [gap for gap in gaps if not gap["resolved"]]
    lines = [
        "# RW 审计报告",
        "",
        f"- run：`{state.get('slug')}`；领域：{baseline.get('domain')}",
        f"- 产品：{baseline.get('product')}",
        f"- 核心价值：{baseline.get('core_value')}",
        f"- 预检：{state.get('precheck_decision')}；维度覆盖 {precheck.get('covered_count')}/{precheck.get('total')}",
        f"- 完整 C：{summary['total']} 个维度（关键缺口 {summary['critical_gaps']}）",
        f"- 覆盖：covered {summary['covered']} / partial {summary['partial']} / missing {summary['missing']}",
        f"- 需求条目：{len(items)}；假设 {len(decisions.get('assumptions', []))}；待确认 {len(decisions.get('questions', []))}",
        "",
        "## 审计结论",
        "",
        "补充需求已覆盖全部 missing/partial 维度。" if not unresolved else "仍有未闭合缺口：" + "、".join(g["dimension_id"] for g in unresolved),
        "",
        "## 质量关注",
    ]
    for row in rows:
        if any(token in row["dimension_id"] for token in ("ui", "play", "access", "experience")):
            lines.append(f"- `{row['dimension_id']}` {row['name']}：{row['status']}；缺口：{row['gap'] or '—'}")
    if not any(any(token in row["dimension_id"] for token in ("ui", "play", "access", "experience")) for row in rows):
        lines.append("- 本次 C 模型未出现 ui/play/access/experience 命名的维度；由领域骨架或动态基线负责。")
    lines.extend(
        [
            "",
            "## 下一步",
            "",
            "将 `requirements-pack.json` 作为契约输入；PF 只有在没有未闭合的关键缺口时才继续生产。",
            "",
        ]
    )
    return "\n".join(lines)


def _pack(state: dict, precheck: dict, baseline: dict, dims: list[dict], rows: list[dict], requirements: list[dict], decisions: dict, gaps: list[dict], unresolved: list[str]) -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "tool": "requirements-workshop",
        "generated_at": now_iso(),
        "status": "audited" if unresolved == [] else "blocked",
        "run": {
            "slug": state.get("slug"),
            "domain": baseline.get("domain"),
            "request_file": state.get("request_file_original", ""),
            "precheck_decision": state.get("precheck_decision"),
            "forced": bool(state.get("forced")),
        },
        "precheck": {
            "decision": precheck.get("decision"),
            "coverage_ratio": precheck.get("coverage_ratio"),
            "covered_count": precheck.get("covered_count"),
            "total": precheck.get("total"),
            "critical_missing": [item["id"] for item in precheck.get("critical_missing", [])],
            "dynamic_hints": precheck.get("dynamic_hints", []),
        },
        "product": baseline.get("product"),
        "core_value": baseline.get("core_value"),
        "complete_product": {
            "layers": baseline.get("layers", []),
            "exclusions": baseline.get("exclusions", []),
            "calibration": baseline.get("calibration", []),
            "dimensions": [
                {
                    "id": dim["id"],
                    "name": dim["name"],
                    "layer": dim["layer"],
                    "critical": dim["critical"],
                    "origin": dim["origin"],
                    "need": dim["need"],
                }
                for dim in dims
            ],
        },
        "coverage": {
            "summary": coverage_summary(rows),
            "rows": rows,
        },
        "gaps": gaps,
        "requirements": requirements,
        "assumptions": decisions.get("assumptions", []),
        "questions": decisions.get("questions", []),
        "gate": {
            "decision": "PASS" if not unresolved else "BLOCK",
            "closure_passed": not unresolved,
            "unresolved_critical": unresolved,
        },
        "artifacts": {
            "baseline": "C_BASELINE.md",
            "coverage_matrix": "COVERAGE_MATRIX.md",
            "gaps": "GAPS.md",
            "requirements": "COMPLETED_REQUIREMENTS.md",
            "decisions": "DECISIONS_AND_ASSUMPTIONS.md",
            "report": "RW_REPORT.md",
        },
        "next": "PF 可把 requirements 与 assumptions 纳入契约并继续；未闭合关键缺口存在时必须阻塞。",
    }


def build_audit_outputs(state: dict, precheck: dict, baseline: dict, dims: list[dict], rows: list[dict], requirements: list[dict], decisions: dict) -> tuple[dict[str, str], list[str], list[str]]:
    """Build the expected audit outputs from the source JSON without writing."""
    _items, requirement_errors, unresolved = requirements_review({"requirements": requirements}, dims, rows)
    errors = requirement_errors + decisions_review(decisions, dims)
    gaps = _gap_rows(rows, requirements)
    pack = _pack(state, precheck, baseline, dims, rows, requirements, decisions, gaps, unresolved)
    files = {
        "C_BASELINE.md": _baseline_markdown(baseline, dims),
        "COVERAGE_MATRIX.md": _coverage_markdown({"domain": baseline.get("domain")}, rows),
        "GAPS.md": _gaps_markdown(gaps),
        "COMPLETED_REQUIREMENTS.md": _requirements_markdown(requirements),
        "DECISIONS_AND_ASSUMPTIONS.md": _decisions_markdown(decisions),
        "RW_REPORT.md": _report_markdown(state, precheck, baseline, rows, gaps, requirements, decisions),
        "requirements-pack.json": json.dumps(pack, ensure_ascii=False, indent=2) + "\n",
    }
    return files, errors, unresolved


def render_full(run_dir: Path, state: dict, precheck: dict, baseline: dict, dims: list[dict], rows: list[dict], requirements: list[dict], decisions: dict) -> tuple[list[str], list[str]]:
    """Validate closure and write all audit outputs. Returns (errors, unresolved)."""
    run_dir = Path(run_dir)
    files, errors, unresolved = build_audit_outputs(state, precheck, baseline, dims, rows, requirements, decisions)
    for name, content in files.items():
        _write(run_dir / name, content)
    return errors, unresolved


def build_skip_pack(state: dict, precheck: dict) -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "tool": "requirements-workshop",
        "generated_at": now_iso(),
        "status": "skipped",
        "run": {
            "slug": state.get("slug"),
            "domain": precheck.get("domain"),
            "request_file": state.get("request_file_original", ""),
            "precheck_decision": precheck.get("decision"),
        },
        "precheck": precheck,
        "requirements": [],
        "gate": {
            "decision": "SKIPPED",
            "closure_passed": True,
            "rw_required": False,
            "reason": "覆盖达到阈值且没有关键维度缺失；按预检结果跳过完整审计。",
        },
        "next": "PF 可继续；如果用户仍要完整审计，可用 --force 重新 init。",
    }


def render_skip(run_dir: Path, state: dict, precheck: dict) -> None:
    run_dir = Path(run_dir)
    pack = build_skip_pack(state, precheck)
    report = "\n".join(
        [
            "# RW 审计报告（跳过）",
            "",
            f"- run：`{state.get('slug')}`",
            f"- 领域：{precheck.get('domain')}",
            f"- 预检：**{precheck.get('decision')}**；覆盖 {precheck.get('covered_count')}/{precheck.get('total')}（{precheck.get('coverage_ratio'):.0%}）",
            f"- 原因：{'；'.join(precheck.get('reasons', []))}",
            "",
            "本次需求覆盖已达到预检阈值，未启动完整 RW 审计。该结论只基于关键词预检；若请求仍有语义模糊，应使用强制审计。",
            "",
        ]
    )
    _write(run_dir / "RW_REPORT.md", report)
    _write(run_dir / "requirements-pack.json", json.dumps(pack, ensure_ascii=False, indent=2) + "\n")


def verify_audit_artifacts(run_dir: Path, state: dict, domains: dict) -> list[str]:
    """Read-only final validation of a completed run, including rendered files."""
    run_dir = Path(run_dir)
    errors: list[str] = []
    for name in REQUIRED_ARTIFACTS:
        path = run_dir / name
        if not path.is_file() or path.stat().st_size == 0:
            errors.append(f"缺少或为空的产物：{name}")
    if state.get("status") != "done" or state.get("stage") != "done":
        errors.append("RW 运行尚未完成（stage/status 不是 done）")
    if errors:
        return errors
    try:
        precheck = _read_json(run_dir / "PRECHECK.json")
        pack = _read_json(run_dir / "requirements-pack.json")
    except (OSError, json.JSONDecodeError) as exc:
        return [f"无法读取 JSON 产物：{exc}"]
    if pack.get("status") == "skipped":
        if pack.get("gate", {}).get("decision") != "SKIPPED":
            errors.append("跳过型 pack 的 gate.decision 应为 SKIPPED")
        if pack.get("run", {}).get("slug") != state.get("slug"):
            errors.append("pack 与运行 slug 不一致")
        if state.get("forced") is True:
            errors.append("强制完整审计的运行不能以跳过型 pack 通过")
        if precheck.get("decision") == "RW_REQUIRED":
            errors.append("预检要求 RW 审计（RW_REQUIRED）时不能使用跳过型 pack")
        expected = build_skip_pack(state, precheck)
        expected.pop("generated_at", None)
        actual = json.loads(json.dumps(pack))
        actual.pop("generated_at", None)
        if actual != expected:
            errors.append("跳过型 requirements-pack.json 与 STATE/PRECHECK 不一致")
        return errors
    if state.get("domain") not in domains:
        return [f"未知领域：{state.get('domain')}"]
    try:
        baseline = _read_json(run_dir / "C_BASELINE.json")
        coverage = _read_json(run_dir / "COVERAGE.json")
        requirements = _read_json(run_dir / "REQUIREMENTS.json")
        decisions = _read_json(run_dir / "DECISIONS.json")
    except (OSError, json.JSONDecodeError) as exc:
        return [f"无法读取审计 JSON：{exc}"]
    dims, b_errors = baseline_review(baseline, domains[state["domain"]], state.get("domain"))
    rows, c_errors = coverage_review(coverage, dims, baseline)
    _items, r_errors, unresolved = requirements_review(requirements, dims, rows)
    d_errors = decisions_review(decisions, dims)
    errors += b_errors + c_errors + r_errors + d_errors
    if unresolved:
        errors.append("未闭合缺口：" + "、".join(unresolved))
    for name in (
        "C_BASELINE.md",
        "COVERAGE_MATRIX.md",
        "GAPS.md",
        "COMPLETED_REQUIREMENTS.md",
        "DECISIONS_AND_ASSUMPTIONS.md",
        "RW_REPORT.md",
    ):
        path = run_dir / name
        if not path.is_file() or path.stat().st_size == 0:
            errors.append(f"缺少或为空的渲染产物：{name}")
    gate = pack.get("gate", {})
    if pack.get("status") != "audited":
        errors.append("完整审计 pack 的 status 应为 audited")
    if gate.get("decision") != "PASS":
        errors.append("pack 的 gate.decision 不是 PASS")
    if gate.get("unresolved_critical"):
        errors.append("pack 仍含未闭合关键缺口")
    if pack.get("run", {}).get("slug") != state.get("slug"):
        errors.append("pack 与运行 slug 不一致")
    if precheck.get("domain") != state.get("domain"):
        errors.append("PRECHECK 与运行 domain 不一致")
    # Rebuild expected outputs from the authoritative JSON and compare. This
    # prevents a tampered source JSON from passing against stale rendered files.
    expected, _build_errors, _expected_unresolved = build_audit_outputs(
        state, precheck, baseline, dims, rows, _items if isinstance(_items, list) else [], decisions
    )
    for name in (
        "C_BASELINE.md",
        "COVERAGE_MATRIX.md",
        "GAPS.md",
        "COMPLETED_REQUIREMENTS.md",
        "DECISIONS_AND_ASSUMPTIONS.md",
        "RW_REPORT.md",
    ):
        path = run_dir / name
        if path.is_file():
            try:
                if path.read_text(encoding="utf-8") != expected[name]:
                    errors.append(f"渲染产物与源 JSON 不一致：{name}")
            except OSError as exc:
                errors.append(f"无法读取渲染产物 {name}：{exc}")
    expected_pack = json.loads(expected["requirements-pack.json"])
    actual_pack = json.loads(json.dumps(pack))
    expected_pack.pop("generated_at", None)
    actual_pack.pop("generated_at", None)
    if actual_pack != expected_pack:
        errors.append("requirements-pack.json 与源 JSON 不一致（请重新运行 render 或 gate closure）")
    return errors
