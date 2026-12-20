"""动作库和 rubric：存在 git 里的 library/ 目录。

- specs/          已通过的 spec（few-shot 和检索复用）
- poses/          姿势库，spec 里用 pose_ref 引用
- rubric/         每个类别一份评审规则（Markdown）
- vfx_templates/  特效模板（Luau）
- accepted/       已通过的动作数据（TODO）
- index/          向量索引（不进 git；TODO，现在用关键词重合度代替）
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from animgen.datatypes import Candidate, MotionSpec


def _tokens(s: str) -> set[str]:
    s = s.lower()
    words = set(re.findall(r"[a-z]+", s))
    cjk = re.findall(r"[\u4e00-\u9fff]", s)
    return words | {a + b for a, b in zip(cjk, cjk[1:])}


class Library:
    def __init__(self, root: Path):
        self.root = Path(root)

    def _specs(self) -> list[dict[str, Any]]:
        d = self.root / "specs"
        return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(d.glob("*.json"))] if d.exists() else []

    def similar_specs(self, request: str, k: int = 3) -> list[dict[str, Any]]:
        q = _tokens(request)
        scored = sorted(self._specs(), key=lambda s: -len(q & _tokens(s.get("text", "") + " " + s.get("clip", ""))))
        return scored[:k]

    def search(self, spec: MotionSpec) -> Candidate | None:
        """查已发布动作，能复用就不生成。TODO：向量检索 + 相似度阈值。"""
        return None

    def rubric(self, category: str) -> str:
        p = self.root / "rubric" / f"{category}.md"
        if not p.exists():
            p = self.root / "rubric" / "_default.md"
        return p.read_text(encoding="utf-8") if p.exists() else ""

    def accepted_examples(self, category: str) -> list[str]:
        d = self.root / "accepted" / category
        return [p.name for p in sorted(d.glob("*"))] if d.exists() else []

    def vfx_templates(self) -> list[str]:
        d = self.root / "vfx_templates"
        # 小写文件名是模板；首字母大写的是共享模块（Elements、FxKit）
        return [p.stem for p in sorted(d.glob("*.luau")) if p.stem[:1].islower()] if d.exists() else []
