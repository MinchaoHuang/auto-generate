"""把选定的动作带到另一台机器：out/ 不进 git，云端选定的动作另存成 library/selected/<clip>.json。

文件里有 spec、选定候选的关节数据、合并后的评审和流程状态，装了 Studio 的机器 `animgen auto resume` 读回来接着写特效。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from animgen import steps
from animgen.config import Config
from animgen.datatypes import Candidate, MotionSpec

LOCAL = ("review_tasks", "edit_task", "rewrite_task", "edits", "carry", "pending")  # 指向本机 out/ 的，换机器没用


def pack(cfg: Config, st: dict[str, Any], spec: dict[str, Any], cand: dict[str, Any], review: dict[str, Any]) -> Path:
    p = cfg.resolve("library_dir") / "selected" / f"{st['clip']}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    data = {"version": 1, "clip": st["clip"], "spec": spec, "candidate": cand, "review": review,
            "state": {k: v for k, v in st.items() if k not in LOCAL}}
    p.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    return p


def unpack(cfg: Config, path: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """写好 out/<clip>/ 里后续步骤要读的文件，返回 (流程状态, 评审)。先截帧，截不了就什么都不留下。"""
    from animgen.tools.hard_check import hard_check
    from animgen.tools.studio import make_studio

    path = Path(path)
    if not path.exists():
        path = cfg.resolve("library_dir") / "selected" / path.name
    data = json.loads(path.read_text(encoding="utf-8"))
    out = cfg.resolve("out_dir") / data["clip"]
    if (out / "auto.json").exists():
        raise SystemExit(f"{out} 里已经有这个动作的进度，不覆盖；确认不要了再把它改名")
    spec, cand = MotionSpec.from_dict(data["spec"]), Candidate(**data["candidate"])
    chk = hard_check(cand, spec, cfg.hard_check, cfg.resolve("library_dir"))
    cap = steps._capture_one(make_studio(cfg.studio), cand, spec, out, int(cfg.pipeline.get("frames_per_body", 6)), chk)
    steps._dump(out / "candidates" / f"{cand.id}.json", cand.to_dict())
    steps._dump(out / "preview.json", {"clip": spec.clip, "spec": data["spec"], "generator": cand.source, "candidates": {cand.id: cap},
                                       "rejected_by_hard_check": {}})
    steps._dump(out / "picked.json", {"clip": spec.clip, "picked": cand.id, "agent_rank": 1, "note": f"接自 {path.name}"})
    return data["state"], data["review"]
