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
## RW 强制规则（不可跳过）

本 PF 已接入 Requirements Workshop（`requirements-workshop/`）。任何项目开发类请求必须遵守：
1. **输出位置**：在写契约之前读取并执行 `modules/05-requirements-workshop.md`；RW 生成内容（预检、审计、`requirements-pack.json`、`RW_REPORT.md`、`CONFIRMATION*.md/json`）必须写入 `requirements-workshop/output/rw-<slug>/`，每次运行一个独立目录；不得写入 PF run 的 `requirements/` 作为输出。
2. **读取路径**：PF 只从 `requirements-workshop/output/rw-<slug>/requirements-pack.json` 读取需求，并核对同目录的 `RW_REPORT.md`、阶段确认记录 `CONFIRMATION-01/02/03-*`、`CONFIRMATION.md`、`CONFIRMATION.json`；原始请求只作为输入副本留在 `foundry-run/<slug>/requirements/request.md`。
3. **执行阶段确认**：完整审计时，必须在 baseline、audit、closure 每个阶段 gate 前完整展示本阶段全部关键点并取得用户确认；记录 `--stage <stage> --all-key-points`，不得只给摘要或用最终确认替代。
4. **最终交付确认**：进入合同/生产前，必须完整展示最终确认稿全部关键点并取得用户明确确认；`confirm --all-key-points` 与 `check` 必须通过，且三个阶段确认均有效。不得跳过确认或伪造确认。
5. **确认失效**：需求内容变化、用户提出修改或驳回后，必须修订、重新 gate，重新确认受影响阶段及后续阶段，最后重新最终确认。
纯回答或非项目任务可以跳过 RW，但要在 BRIEF 说明理由并保留跳过的证据。
{END}"""

INDEX_BLOCK = f"""{BEGIN}
## 需求系统接入
- 项目开发类请求在写契约前必须先执行 `modules/05-requirements-workshop.md`；系统本体在 `requirements-workshop/`，需求输出集中在 `requirements-workshop/output/`。
- PF 只从 `requirements-workshop/output/rw-<slug>/requirements-pack.json` 读取 RW 生成的需求，并核对同目录的阶段确认记录（`CONFIRMATION-01/02/03-*`）与 `CONFIRMATION.json`；未获用户对当前阶段/全部关键点的确认不得进入后续阶段或生产。
{END}"""

INTENT_BLOCK = f"""{BEGIN}
## RW 前置需求审计（必须）

若本次请求是项目开发类：
1. 在写 BRIEF 之前加载并执行 `modules/05-requirements-workshop.md`。
2. 把用户原始请求保存到 `foundry-run/<slug>/requirements/request.md`（输入副本）；运行 RW 预检与必要审计，生成产物必须写到 `requirements-workshop/output/rw-<slug>/`，不得写到 PF run 的 `requirements/` 作为输出。
3. 没有 RW 的 PASS（或明确的 SKIPPED）结论、`requirements-pack.json` 证据、完整审计各阶段确认记录（跳过型为最终跳过确认）和最终用户确认记录（`CONFIRMATION.json` 为 confirmed）时，不得进入 contract 之后的阶段。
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
