"""把 agent 无关的说明同步成各家 agent 能读的格式。改了 .agents/skills/ 或 agents/ 之后运行一次：

  python3 scripts/sync_agents.py

源文件（只改这些）：
  AGENTS.md                      仓库说明，Codex 和 Antigravity 直接读；Claude Code 通过 CLAUDE.md 引用
  .agents/skills/<name>/SKILL.md  skill，Codex 和 Antigravity 直接读
  agents/<name>.md               子代理（frontmatter: name, description；正文是指令）

生成（不要手改）：
  .claude/skills/<name>/          Claude Code 的 skill（复制）
  .claude/agents/<name>.md        Claude Code 子代理
  .codex/agents/<name>.toml       Codex 子代理（name / description / developer_instructions）
  .agents/agents/<name>.md        Antigravity 子代理
依据（2026-12-17 查证）：
  Codex skills 在 .agents/skills，子代理是 .codex/agents/*.toml   https://learn.chatgpt.com/docs/build-skills.md
                                                                 https://learn.chatgpt.com/docs/agent-configuration/subagents.md
  Antigravity skills 在 .agents/skills，子代理在 .agents/agents   https://antigravity.google/docs/skills.md
                                                                 https://antigravity.google/docs/subagents.md
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GEN_NOTE = "由 scripts/sync_agents.py 从 {src} 生成，不要手改。"


def parse(md: str) -> tuple[dict[str, str], str]:
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", md, re.S)
    if not m:
        raise ValueError("缺少 frontmatter")
    meta = {}
    for line in m.group(1).splitlines():
        k, _, v = line.partition(":")
        meta[k.strip()] = v.strip()
    return meta, m.group(2).strip()


def toml_str(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)  # JSON 字符串转义对 TOML 基本字符串也成立


def main() -> None:
    # skills → Claude Code
    src_skills = ROOT / ".agents" / "skills"
    dst_skills = ROOT / ".claude" / "skills"
    for d in sorted(p for p in src_skills.iterdir() if p.is_dir()):
        out = dst_skills / d.name
        if out.exists():
            shutil.rmtree(out)
        shutil.copytree(d, out)
        print("skill", d.name)

    # 子代理 → 三家
    for src in sorted((ROOT / "agents").glob("*.md")):
        meta, body = parse(src.read_text(encoding="utf-8"))
        name, desc = meta["name"], meta["description"]
        rel = src.relative_to(ROOT).as_posix()
        note = GEN_NOTE.format(src=rel)

        claude = ROOT / ".claude" / "agents" / f"{name}.md"
        claude.parent.mkdir(parents=True, exist_ok=True)
        claude.write_text(f"---\nname: {name}\ndescription: {desc}\n---\n\n<!-- {note} -->\n\n{body}\n", encoding="utf-8")

        codex = ROOT / ".codex" / "agents" / f"{name}.toml"
        codex.parent.mkdir(parents=True, exist_ok=True)
        codex.write_text(f"# {note}\nname = {toml_str(name)}\ndescription = {toml_str(desc)}\n"
                         f"developer_instructions = {toml_str(body)}\n", encoding="utf-8")

        agy = ROOT / ".agents" / "agents" / f"{name}.md"
        agy.parent.mkdir(parents=True, exist_ok=True)
        agy.write_text(f"---\nname: {name}\ndescription: {desc}\nmodel: inherit\n---\n\n<!-- {note} -->\n\n{body}\n",
                       encoding="utf-8")
        print("agent", name)


if __name__ == "__main__":
    main()
