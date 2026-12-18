#!/usr/bin/env python3
"""Install Requirements Workshop (RW) as a pre-contract hook in a PF copy.

Default is dry-run. Pass --apply to write. Refuses an unknown non-empty install
target unless --force is given. Repeated installs replace marked hook blocks
instead of duplicating them. Existing requirement output under
requirements-workshop/output/ is preserved.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

BEGIN = "<!-- RW-PF-HOOK:BEGIN -->"
END = "<!-- RW-PF-HOOK:END -->"
MODULE_MARKER = "<!-- RW-PF-MODULE:05 -->"

AGENTS_BLOCK = f"""{BEGIN}
## RW 子系统
项目开发类请求走独立 RW 子系统会话：见 `modules/05-requirements-workshop.md`、`modules/12-subsystems.md` 与 `system/registry.json`；主会话只读交接产物，不内联执行。
{END}"""

INDEX_BLOCK = f"""{BEGIN}
## RW 子系统
项目开发类请求先建立独立 RW 子系统会话（`modules/05-requirements-workshop.md`、`modules/12-subsystems.md`）；主会话只读 `requirements-workshop/output/rw-<slug>/` 的交接与确认，不内联、不代签。
{END}"""

INTENT_BLOCK = f"""{BEGIN}
## RW 前置需求审计（必须）

若本次请求是项目开发类：
1. 采用 `MESH`，读 `modules/05-requirements-workshop.md` 与 `modules/12-subsystems.md`；把原始请求存到 `foundry-run/<slug>/requirements/request.md`（输入副本）。
2. 建立独立 RW 子系统会话（`system=requirements-workshop`、`entry=requirements-workshop/AGENTS.md`），由它按 RW 自己的入口完成预检/审计/确认/gate/verify，输出到 `requirements-workshop/output/rw-<slug>/`；主会话不内联执行 RW。
3. 主会话只读交接产物（`requirements-pack.json`、`RW_REPORT.md`、阶段/最终确认记录）；没有 PASS/SKIPPED、有效 pack 与 `CONFIRMATION.json` 确认时，不得进入 contract 之后的阶段，也不代签。
{END}"""

OUTPUT_README = """# Requirements Workshop 输出

本目录保存本 PF 的 RW 生成需求，供 PF 和用户读取。每个 PF 项目运行使用一个子目录：

- `rw-<slug>/`：对应 PF run `foundry-run/<slug>/` 的完整 RW 输出。
- 目录存在不代表运行完成；以 `STATE.json`（stage/status）和 `CONFIRMATION.json` 为准。未完成或被替代的运行可作为历史保留，PF 不得把它们当作当前需求。

## PF 读取顺序

1. `rw-<slug>/requirements-pack.json`：机器可读需求包。
2. `rw-<slug>/RW_REPORT.md`：人类可读审计报告。
3. `rw-<slug>/CONFIRMATION-01-baseline.*`、`CONFIRMATION-02-audit.*`、`CONFIRMATION-03-closure.*`：三个阶段全部关键点的确认稿与确认记录（完整审计）。
4. `rw-<slug>/CONFIRMATION.md` / `CONFIRMATION.json`：最终交付的全部关键点确认稿与确认记录。
5. `rw-<slug>/STATE.json`、`PRECHECK.json`、`REQUIREMENTS.json`、`DECISIONS.json`：状态与完整审计证据。

PF 只有在三个阶段确认均已有效、用户明确确认最终全部关键点且
`python requirements-workshop/checks/rw_confirm.py check --runs-root requirements-workshop/output --slug rw-<slug>`
退出 0 后，才可继续生产。

## 强制规则（不可跳过）

- 每次 RW 运行必须通过 `--runs-root requirements-workshop/output` 写入本目录；不要写到 `foundry-run/<slug>/requirements/` 作为输出。
- 原始用户请求作为输入保存在 `foundry-run/<slug>/requirements/request.md`；运行目录内的 `REQUEST.md` 是 RW 保存的副本。
- 不要手改 `STATE.json`、`requirements-pack.json` 或用户确认记录；修订后要重新 gate、重新确认受影响阶段及后续阶段，并重新最终确认。
- 旧位置的 `rw-<slug>` 若存在，仅保留为兼容链接，不构成第二份输出。
- PF 为生成确认稿可以先读取需求包，但每个关键阶段 gate 前都必须先暂停并取得用户对该阶段全部关键点的确认，不得先 gate 后补确认，也不得用最终一次确认替代阶段确认。
- 只有用户明确确认全部关键点且最终确认检查退出 0 后，才能把需求用于合同/生产；不得跳过确认或伪造确认。
"""


def replace_block(text: str, block: str) -> str:
    pattern = re.compile(re.escape(BEGIN) + r".*?" + re.escape(END), re.S)
    if pattern.search(text):
        return pattern.sub(lambda _m: block, text, count=1)
    stripped = text.rstrip()
    if not stripped:
        return block + "\n"
    return stripped + "\n\n" + block + "\n"


def plan_actions(pf: Path, rw_root: Path, force: bool = False) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    if not (pf / "AGENTS.md").is_file():
        errors.append("目标目录缺少 AGENTS.md，不像 PF 工作区")
    if not (pf / "modules" / "00-intent.md").is_file():
        errors.append("目标目录缺少 modules/00-intent.md")
    if not (pf / "INDEX.md").is_file():
        errors.append("目标目录缺少 INDEX.md")
    if not (pf / "checks" / "foundry_run.py").is_file():
        errors.append("目标目录缺少 checks/foundry_run.py")
    dest = pf / "requirements-workshop"
    if dest.exists() and dest.resolve() != rw_root.resolve() and not (dest / ".rw-installed.json").is_file() and not force:
        errors.append(f"{dest} 已存在且不是本安装器创建的；需要 --force 才覆盖")
    module_dst = pf / "modules" / "05-requirements-workshop.md"
    if module_dst.exists() and not force:
        if MODULE_MARKER not in module_dst.read_text(encoding="utf-8"):
            errors.append(f"{module_dst} 已存在且不是本安装器创建的；需要 --force 才覆盖")
    actions = [
        f"复制 RW 到 {pf / 'requirements-workshop'}",
        f"写入 {pf / 'modules' / '05-requirements-workshop.md'}",
        f"在 {pf / 'AGENTS.md'} 追加/替换 RW 标记区块",
        f"在 {pf / 'INDEX.md'} 追加/替换 RW 标记区块",
        f"在 {pf / 'modules' / '00-intent.md'} 追加/替换 RW 标记区块",
        f"在 {pf / 'system' / 'registry.json'} 登记 requirements-workshop 子系统与技能（幂等）",
        f"准备需求输出目录 {pf / 'requirements-workshop' / 'output'}（保留已有运行；缺少时写入 README）",
    ]
    return actions, errors


def _copy_rw(src: Path, dest: Path) -> None:
    shutil.copytree(
        src,
        dest,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns(
            "rw-runs", "output", "pf-backup", "__pycache__", "*.pyc", ".rw-installed.json"
        ),
    )


def _ensure_registry(pf: Path) -> None:
    """Idempotently register the RW subsystem in the target PF registry."""
    registry_path = pf / "system" / "registry.json"
    if not registry_path.is_file():
        registry = {
            "schema": 1,
            "name": "prompt-foundry",
            "main": {"id": "main", "entry": "AGENTS.md", "index": "INDEX.md"},
            "subsystems": [],
            "skills": [],
        }
    else:
        try:
            registry = json.loads(registry_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"无法读取 {registry_path}：{exc}") from exc
    if not isinstance(registry, dict):
        raise RuntimeError(f"{registry_path} 必须是 JSON 对象")
    subsystems = registry.setdefault("subsystems", [])
    if not isinstance(subsystems, list):
        raise RuntimeError(f"{registry_path} 的 subsystems 必须是数组")
    if not any(isinstance(item, dict) and item.get("id") == "requirements-workshop" for item in subsystems):
        subsystems.append(
            {
                "id": "requirements-workshop",
                "name": "Requirements Workshop",
                "entry": "requirements-workshop/AGENTS.md",
                "index": "requirements-workshop/INDEX.md",
                "trigger": "项目开发类请求；见 modules/05-requirements-workshop.md",
                "handoff_in": ["foundry-run/<slug>/requirements/request.md"],
                "handoff_out": [
                    "requirements-workshop/output/rw-<slug>/requirements-pack.json",
                    "requirements-workshop/output/rw-<slug>/RW_REPORT.md",
                    "requirements-workshop/output/rw-<slug>/CONFIRMATION.json",
                ],
                "skills": [],
            }
        )
    registry_path.parent.mkdir(parents=True, exist_ok=True)
    registry_path.write_text(json.dumps(registry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def apply_install(pf: Path, rw_root: Path, force: bool) -> list[str]:
    actions, errors = plan_actions(pf, rw_root, force)
    if errors:
        raise RuntimeError("；".join(errors))
    dest = pf / "requirements-workshop"
    src = rw_root.resolve()
    if dest.exists():
        if dest.resolve() == src:
            actions[0] = "RW 已位于 requirements-workshop/，跳过复制"
        elif not (dest / ".rw-installed.json").is_file() and not force:
            raise RuntimeError(f"{dest} 已存在且不是本安装器创建的；需要 --force 才覆盖")
        else:
            _copy_rw(src, dest)
    else:
        _copy_rw(src, dest)
    module_src = src / "integration" / "modules" / "05-requirements-workshop.md"
    module_dst = pf / "modules" / "05-requirements-workshop.md"
    if module_dst.exists() and not force:
        old_module = module_dst.read_text(encoding="utf-8")
        if MODULE_MARKER not in old_module:
            raise RuntimeError(f"{module_dst} 已存在且不是本安装器创建的；需要 --force 才覆盖")
    module_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(module_src, module_dst)
    for rel, block in (("AGENTS.md", AGENTS_BLOCK), ("INDEX.md", INDEX_BLOCK), ("modules/00-intent.md", INTENT_BLOCK)):
        path = pf / rel
        text = path.read_text(encoding="utf-8")
        path.write_text(replace_block(text, block), encoding="utf-8")
    output_dir = dest / "output"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_readme = output_dir / "README.md"
    if not output_readme.exists():
        output_readme.write_text(OUTPUT_README, encoding="utf-8")
    _ensure_registry(pf)
    metadata = {
        "schema_version": "1.0",
        "tool": "requirements-workshop",
        "installer": "install_pf_hook.py",
        "hook_blocks": [BEGIN, END],
        "output_root": "requirements-workshop/output",
        "requires_user_confirmation": True,
    }
    (dest / ".rw-installed.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return actions


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="把 Requirements Workshop 安装为 PF 的项目需求前置门")
    parser.add_argument("--pf", required=True, help="目标 Prompt Foundry 目录（建议先使用隔离副本）")
    parser.add_argument("--apply", action="store_true", help="真正写入；默认只输出计划")
    parser.add_argument("--force", action="store_true", help="覆盖不是本安装器创建的 requirements-workshop/ 或 modules/05-requirements-workshop.md")
    args = parser.parse_args(argv)
    rw_root = Path(__file__).resolve().parents[1]
    pf = Path(args.pf)
    actions, errors = plan_actions(pf, rw_root, args.force)
    if errors:
        print("无法安装：\n" + "\n".join(f"- {item}" for item in errors), file=sys.stderr)
        return 1
    if not args.apply:
        print("dry-run；未写入。将执行：")
        for item in actions:
            print(f"- {item}")
        return 0
    try:
        actions = apply_install(pf, rw_root, args.force)
    except Exception as exc:  # noqa: BLE001
        print(f"安装失败：{exc}", file=sys.stderr)
        return 1
    print("已安装 Requirements Workshop 前置门：")
    for item in actions:
        print(f"- {item}")
    print("下一步：在 PF 副本中发起项目请求，确认 05-requirements-workshop 被加载。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
