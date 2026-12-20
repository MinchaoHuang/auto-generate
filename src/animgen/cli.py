"""命令行入口。这些命令是给 agent（Claude Code / Codex / Antigravity）调用的工具，本身不调用任何大模型。

  animgen check                              检查 Blender、动作库、Studio 连接
  animgen context "<需求>"                    写 spec 用的参考（相似 spec、rubric、姿势、动作库）
  animgen preview <spec.json>... [--seed N]  出候选 → 硬指标 → Studio 截帧 → 联系表 → 评审任务
  animgen rank <clip> [--reviews FILE]       读 agent 写的 reviews.json，出 ranking.json 和 review.md
  animgen pick <clip> <candidate_id>         记录人挑的结果
  animgen repair <clip> <candidate> --frames A B [--prompt ...]
                                             局部修复：只重生成 A–B 帧，其余帧不变（Kimodo 在 PC 上生成）
  animgen autofix <clip>... [--include-warn] 按错误标签（评审 + 硬指标）自动局部修复，最多 3 轮，不过就淘汰
  animgen vfx-auto <clip>                    从选定动作找节拍（蓄力、出手、受击、高潮、落地……），按规则选特效配方，
                                             写特效计划草稿 library/vfx_plans/<clip>.json（不需要 Studio）
  animgen vfx <clip> [--element fire] [--playtest]
                                             按 out/<clip>/vfx.json 挂特效截帧、查 marker 同步、导出；
                                             --playtest 时在 playtest 里查程序化修饰（脚贴地、看向）
  animgen viewer <clip>                      把候选装进测试 place，在 Studio 里按 Play 后按数字键切换着看
所有命令都接受 --config（默认 config/animgen.toml；测试用 config/animgen.fake.toml）。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from animgen import steps
from animgen.config import DEFAULT_CONFIG, load_config


def _print(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="animgen", description="Infinity Elements 动作量产工具链（agent 调用）")
    ap.add_argument("--config", default=str(DEFAULT_CONFIG))
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("check", help="检查环境")
    c = sub.add_parser("context", help="写 spec 用的参考")
    c.add_argument("request")
    p = sub.add_parser("preview", help="出候选并在 Studio 截帧")
    p.add_argument("spec", nargs="+", help="可以给多个 spec，依次跑（批量）")
    p.add_argument("--seed", type=int, default=0, help="换一批候选时加 1")
    p.add_argument("-q", "--quiet", action="store_true")
    p.add_argument("--autofix", action="store_true", help="硬指标不过的候选按错误标签表自动局部修复（最多 3 轮）")
    r = sub.add_parser("rank", help="读 reviews.json 出排序")
    r.add_argument("clip")
    r.add_argument("--reviews")
    r.add_argument("--reviewer", default="", help="谁排的，比如 claude-code / codex / antigravity")
    k = sub.add_parser("pick", help="记录人挑的结果")
    k.add_argument("clip")
    k.add_argument("candidate")
    k.add_argument("--note", default="")

    rp = sub.add_parser("repair", help="局部修复：只重生成候选的一段帧")
    rp.add_argument("clip")
    rp.add_argument("candidate")
    rp.add_argument("--frames", type=int, nargs=2, required=True, metavar=("START", "END"))
    rp.add_argument("--prompt", help="修复段换一种说法（英文）；修出明显不同的动作通常需要换说法、段长约 50 帧以上")

    af = sub.add_parser("autofix", help="按评审和硬指标的错误标签自动修复，最多 3 轮，不过就淘汰")
    af.add_argument("clip", nargs="+")
    af.add_argument("--include-warn", action="store_true", help="硬指标的 warn 也当标签")
    af.add_argument("--max-rounds", type=int)

    va = sub.add_parser("vfx-auto", help="找节拍、选配方，写特效计划草稿（不需要 Studio）")
    va.add_argument("clip", nargs="+")
    va.add_argument("--force", action="store_true", help="覆盖已定稿（不是 vfx-auto 写的）计划")
    v = sub.add_parser("vfx", help="挂特效截帧、查 marker 同步、导出")
    v.add_argument("clip")
    v.add_argument("--element", action="append", help="预览哪些元素，可重复；默认 fire 和 water")
    v.add_argument("--body", action="append", help="预览哪些体型，可重复；默认 Masculine 和 Block")
    v.add_argument("--playtest", action="store_true", help="在 playtest 里检查程序化修饰（会启动并停止 playtest）")
    v.add_argument("-q", "--quiet", action="store_true")

    w = sub.add_parser("viewer", help="把候选装进测试 place，playtest 里按键切换着看")
    w.add_argument("clip")

    a = ap.parse_args(argv)
    cfg = load_config(a.config)
    if a.cmd == "check":
        res = steps.check(cfg)
        for ok, msg in res:
            print(("✓ " if ok else "✗ ") + msg)
        return 0 if all(ok for ok, _ in res) else 1
    if a.cmd == "context":
        _print(steps.context(cfg, a.request))
    elif a.cmd == "preview":
        res = [steps.preview(cfg, Path(sp), seed=a.seed, verbose=not a.quiet, autofix=a.autofix) for sp in a.spec]
        _print(res[0] if len(res) == 1 else res)
    elif a.cmd == "rank":
        res = steps.rank(cfg, a.clip, Path(a.reviews) if a.reviews else None, a.reviewer)
        _print({"clip": res["clip"], "review_page": str(cfg.resolve("out_dir") / a.clip / "review.md"),
                "ranking": [(x["candidate_id"], x["score"]) for x in res["ranking"]]})
    elif a.cmd == "pick":
        _print(steps.pick(cfg, a.clip, a.candidate, a.note))
    elif a.cmd == "repair":
        _print(steps.repair(cfg, a.clip, a.candidate, a.frames, a.prompt))
    elif a.cmd == "autofix":
        res = [steps.autofix(cfg, c, a.include_warn, a.max_rounds) for c in a.clip]
        _print(res[0] if len(res) == 1 else res)
    elif a.cmd == "vfx-auto":
        from animgen.vfx_auto import vfx_auto

        _print([vfx_auto(cfg.resolve("out_dir"), cfg.resolve("library_dir"), c, force=a.force) for c in a.clip])
    elif a.cmd == "vfx":
        _print(steps.vfx(cfg, a.clip, a.element, a.body, a.playtest, verbose=not a.quiet))
    elif a.cmd == "viewer":
        _print(steps.viewer(cfg, a.clip))
    return 0


if __name__ == "__main__":
    sys.exit(main())
