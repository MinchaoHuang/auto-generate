"""命令行入口。这些命令是给 agent（Claude Code / Codex / Antigravity）调用的工具，本身不调用任何大模型。

  animgen auto start <spec.json>... [--seed N] 全自动主入口：编译动作程序（或取 Kimodo 候选）→ 硬指标 → 截帧 → 等评审
  animgen auto next <clip>...                评审或改稿写好后推进：排序 → 返工或选定 → 特效 → 特效评审 → done
  animgen exam brief|control|final|report <考题.json> --sha <hash>  新动作考试（完整流程对裸模型）
  animgen auto resume <clip>.json...         接着做云端选定的动作（library/selected/ 里的文件），本机要有 Studio
  animgen auto confirm|report [<clip>...]     自动返工模式：全部结束后出确认评审任务 / 成绩单
  animgen auto status [<clip>...]            各 clip 的状态和下一步
  animgen program check <spec.json|程序.json>... [--variant 0,1] [--frames A B] [--cells N] [--no-render]
                                             写动作程序时自查：写法、硬指标、实测数据、方块人图（不需要 Studio，约几秒）
  animgen revise open <spec|程序|候选.json> "<原句>" [--variant N] [--hit 帧]   局部改稿：开一份副本和改动范围
  animgen revise retime|check <目录> [--frames A B] [--no-render]
                                             只动范围里的部位和帧，核对命中、脚步和其他部位没被改坏，出前后对照图（不需要 Studio）
  animgen worker [--once]                    PC 上跑：处理 Mac 经 git 队列发来的 Kimodo 生成和修复任务
  animgen check                              检查 Blender、Studio 连接，截帧用 Studio 还是离线渲染
  animgen context "<需求>"                    写 spec 用的参考（相似 spec、rubric、姿势、动作库）
  animgen pose check <spec.json>...          出候选前离线查 keypose：手落在哪、有没有插进头或躯干、膝和脚的离地高度
  animgen pose goal '<goal JSON>'           给脚、重心、手的目标点，用 IK 解出全身朝向（写法见 tools/pose_goal.py）
  animgen pose solve '<姿势 JSON>' [--right L U F] [--left L U F] [--space torso|ground]
                                             给手的目标位置，算上臂和前臂朝向，写进 keypose（不要凭感觉猜方向）
  animgen strike-sheet <候选.json>... [--at 帧] [--out DIR]
                                             离线画出手评审图：均匀总览 + 出手前后连续 8 帧（斜前方和侧面，带轨迹线）；
                                             --at 指定窗口中心帧（连击看另一拳、或自动找错时）
  animgen boxes <clip>...                    不开 Studio 的方块人联系表（Blender，每个 clip 约 2 秒），截帧前先筛一遍
  animgen mesh [spec.json] [--patch FILE] [--out DIR] [--no-render]   参数化建模、局部改稿和 GLB 回读
  animgen bench list|run|score|trace|compare       任务、回归、独立验收和配对比较
  animgen trial [--out DIR]                   生成 Emberfall 本地战斗试玩场景
  animgen dynamic motion A.json [B.json] --out DIR [--holds FILE]  逐帧回放、两版同步对比，标出静帧之间的单帧折返和跳变（不需要 Studio）
  animgen dynamic play RECORDING --out DIR    核对本地试玩录像的时间戳，按输入和命中事件定位画面（要 ffmpeg）
  animgen geode [prop.json] [--hand Right|Left] [--studio]  生成本地试玩场景和脚本，可选编辑模式实拍
  animgen preview <spec.json>... [--seed N]  出候选 → 硬指标 → 截帧（Studio 或离线）→ 联系表 → 评审任务
  animgen rank <clip> [--reviews FILE]       读 agent 写的 reviews.json，出 ranking.json 和 review.md
  animgen pairs <clip> [--tally]             过线候选匿名两两比较：出两份任务（X/Y 互换）；--tally 汇总投票、重排
  animgen pick <clip> <candidate_id>         记录人挑的结果
  animgen edit <clip> <candidate> --op reach|plant --joint JOINT --window LO HI --hold A B [--target X Y Z] [--studio]
  animgen repair <clip> <candidate> --frames A B [--prompt ...]
                                             局部修复：只重生成 A–B 帧，其余帧不变（Kimodo 在 PC 上生成）
  animgen autofix <clip>... [--include-warn] 按错误标签（评审 + 硬指标）自动局部修复，最多 3 轮，不过就淘汰
  animgen force <clip> <candidate> --preset straight_right [--opts JSON] [--launch N --impact N]
                                             给攻击动作补力度：锁脚、转胯、重心前移、压缩出手时间，存成新候选 <id>_force；
                                             特效 marker 跟着换帧号（不需要 Studio、不重新生成）
  animgen vfx-auto <clip>                    从选定动作找节拍（蓄力、出手、受击、高潮、落地……），按规则选特效配方，
                                             写特效计划草稿 library/vfx_plans/<clip>.json（不需要 Studio）
  animgen vfx <clip> [--element fire] [--playtest [--ground step]]
                                             按 out/<clip>/vfx.json 挂特效截帧、查 marker 同步、导出；
                                             --playtest 时在 playtest 里查程序化修饰（脚贴地、看向、手部到位）
  animgen vfx <clip> --draft [--shots 20 24 28] [--phone]
                                             写特效程序（vfx.json 的 layers）时边写边看，几秒出图，不导出；
                                             没有 Studio 时自动用离线预览（形状和时机准，粒子、材质近似）
  animgen viewer <clip>                      把候选装进测试 place，在 Studio 里按 Play 后按数字键切换着看
  animgen loco-check <clip> [--repeats 3] [--case matched] [--body Masculine] [--recompute DIR [--frac F]]
                                             走跑循环的锁脚测量：重建动画、一个 playtest 里重复几轮，报各轮的波动；
                                             --recompute 用存下的原始采样离线重算（不进 Studio）
  animgen publish <clip>... [--creator user:ID|group:ID] [--upload]
                                             把 vfx 导出的动作（带 marker）发布成 Roblox Animation 资产（经 Studio，
                                             不需要 API key）；默认只列计划，--upload 才发布；记录在 library/published/
  animgen game-kit [<clip>...]               生成 out/game_kit/Animgen/（资产 ID 表 + AnimgenPlayer + 特效和修饰运行时），
                                             游戏里放到 ReplicatedStorage
  animgen grant <clip>... --universe ID [--upload]
                                             给另一个所有者的游戏授权使用这些动画（Open Cloud，要环境变量里的 API key）
所有命令都接受 --config（默认 config/animgen.toml；测试用 config/animgen.fake.toml）。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from animgen import benchmark, steps
from animgen.config import DEFAULT_CONFIG, load_config


def _print(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="animgen", description="Infinity Elements 动作量产工具链（agent 调用）")
    ap.add_argument("--config", default=str(DEFAULT_CONFIG))
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("check", help="检查环境")
    au = sub.add_parser("auto", help="全自动状态机")
    au.add_argument("action", choices=["start", "next", "status", "resume", "confirm", "report"])
    au.add_argument("items", nargs="*", help="start：spec 文件；next/status：clip 名；resume：library/selected/ 里的文件名")
    au.add_argument("--seed", type=int, default=0)
    au.add_argument("--only", help="start：只截这几个候选，比如 0,1,4（先用 animgen boxes 筛过）")
    ex = sub.add_parser("exam", help="新动作考试：完整流程和裸模型对照，见 src/animgen/exam.py")
    ex.add_argument("action", choices=["brief", "control", "final", "report"])
    ex.add_argument("items", help="封存的考题 JSON")
    ex.add_argument("--sha", required=True, help="封存时记下的 sha256，对不上就不开")
    pg = sub.add_parser("program", help="动作程序：写完自查")
    pg.add_argument("action", choices=["check"])
    pg.add_argument("items", nargs="+", help="spec，或返工时的单个程序 JSON")
    pg.add_argument("--variant", help="只看这几个，比如 0,1")
    pg.add_argument("--frames", type=int, nargs=2, metavar=("A", "B"), help="只画这一段的每一帧")
    pg.add_argument("--cells", type=int, default=16)
    pg.add_argument("--no-render", action="store_true")
    rs = sub.add_parser("revise", help="局部改稿：只动点名的部位和帧，自动核对别处")
    how = rs.add_subparsers(dest="action", required=True)
    ro = how.add_parser("open", help="开一份改稿")
    ro.add_argument("source", type=Path, help="spec、动作程序、候选或 library/selected/ 里的 JSON")
    ro.add_argument("request", help="用户的原句，一个字不改")
    ro.add_argument("--variant", type=int, help="spec 里有几个版本时，改哪一个")
    ro.add_argument("--hit", type=int, help="原版没写命中帧时补上")
    ro.add_argument("--hit-part", help="原版没写出手部位时补上，比如 foot_r、shoulder_r")
    ro.add_argument("--out", type=Path)
    how.add_parser("retime", help="按 scope.json 的 time 重排副本的帧号").add_argument("dir", type=Path)
    rc = how.add_parser("check", help="合并、编译、核对、出对照图")
    rc.add_argument("dir", type=Path)
    rc.add_argument("--frames", type=int, nargs=2, metavar=("A", "B"), help="对照图只画新版的这一段")
    rc.add_argument("--cells", type=int, default=10)
    rc.add_argument("--left", action="store_true", help="侧面改从角色左边看")
    rc.add_argument("--no-render", action="store_true")
    wk = sub.add_parser("worker", help="PC 端队列 worker")
    wk.add_argument("--once", action="store_true")
    wk.add_argument("--poll", type=float, default=10)
    c = sub.add_parser("context", help="写 spec 用的参考")
    c.add_argument("request")
    ss = sub.add_parser("strike-sheet", help="离线画出手评审图")
    ss.add_argument("items", nargs="+", help="候选 JSON 文件")
    ss.add_argument("--at", type=int, default=None)
    ss.add_argument("--out", default=None, help="默认放在候选文件旁边的 strike_sheets/")
    ps = sub.add_parser("pose", help="离线查 / 求解 keypose")
    ps.add_argument("action", choices=["check", "solve", "goal"])
    ps.add_argument("items", nargs="*", help="check：spec 文件；solve：姿势 JSON（可省，默认站姿）")
    ps.add_argument("--right", nargs=3, type=float, metavar=("L", "U", "F"), help="右手目标 [左, 上, 前]，stud")
    ps.add_argument("--left", nargs=3, type=float, metavar=("L", "U", "F"), help="左手目标 [左, 上, 前]，stud")
    ps.add_argument("--space", choices=["torso", "ground"], default="torso",
                    help="torso：相对躯干中心；ground：上 = 手底离地高度，左/前相对髋")
    ps.add_argument("--elbow", nargs=3, type=float, metavar=("L", "U", "F"), help="肘朝哪边，默认向下略向外")
    ps.add_argument("--yaw", default="{}", help="转向 JSON，比如 '{\"Chest\": 30}'")
    bx = sub.add_parser("boxes", help="不开 Studio 的方块人联系表")
    bx.add_argument("clip", nargs="+")
    bx.add_argument("--frames", type=int, default=12)
    benchmark.register(sub)
    dynamic = sub.add_parser("dynamic", help="逐帧动作复核和试玩录像复核（离线）")
    modes = dynamic.add_subparsers(dest="mode", required=True)
    motion = modes.add_parser("motion", help="逐帧分析一或两个 R15 候选")
    motion.add_argument("files", nargs="+", type=Path)
    motion.add_argument("--holds", type=Path, help="JSON 数组，声明最终时间轴上的掌向要求")
    play = modes.add_parser("play", help="复核录像目录中的输入、回调和关键画面")
    play.add_argument("source", type=Path)
    for mode in (motion, play):
        mode.add_argument("--out", required=True, type=Path, help="新的或空的评审目录")
    mesh = sub.add_parser("mesh", help="用 Blender 生成具名部件或长杖，回读 GLB")
    mesh.add_argument("spec", type=Path, nargs="?")
    mesh.add_argument("--out", type=Path)
    mesh.add_argument("--style", help="指定长杖配色")
    mesh.add_argument("--patch", type=Path, help="只修改一个具名部件的几何参数")
    mesh.add_argument("--no-render", action="store_true")
    trial = sub.add_parser("trial", help="生成本地战斗试玩场景")
    trial.add_argument("--out", type=Path)
    trial.add_argument("--style", default="eclipse", help="使用 library/props/emberfall_styles.json 中的配色")
    g = sub.add_parser("geode", help="生成晶石台交互原型")
    g.add_argument("prop", type=Path, nargs="?")
    g.add_argument("--hand", choices=["Right", "Left"], default="Right", help="触发晶石台的手")
    g.add_argument("--studio", action="store_true", help="在指定的测试副本检查装配并拍照")
    p = sub.add_parser("preview", help="出候选并在 Studio 截帧")
    p.add_argument("spec", nargs="+", help="可以给多个 spec，依次跑（批量）")
    p.add_argument("--seed", type=int, default=0, help="换一批候选时加 1")
    p.add_argument("-q", "--quiet", action="store_true")
    p.add_argument("--side", action="store_true", help="补拍固定侧面视角，含手速峰和姿态极值")
    p.add_argument("--sampling", choices=["uniform", "events"], help="均匀取样或按最终 R15 事件取样")
    p.add_argument("--autofix", action="store_true", help="硬指标不过的候选按错误标签表自动局部修复（最多 3 轮）")
    r = sub.add_parser("rank", help="读 reviews.json 出排序")
    r.add_argument("clip")
    r.add_argument("--reviews")
    r.add_argument("--reviewer", default="", help="谁排的，比如 claude-code / codex / antigravity")
    pr = sub.add_parser("pairs", help="过线候选匿名两两比较")
    pr.add_argument("clip")
    pr.add_argument("--tally", action="store_true", help="两份投票都写完后汇总")
    k = sub.add_parser("pick", help="记录人挑的结果")
    k.add_argument("clip")
    k.add_argument("candidate")
    k.add_argument("--note", default="")

    rp = sub.add_parser("repair", help="局部修复：只重生成候选的一段帧")
    rp.add_argument("clip")
    rp.add_argument("candidate")
    rp.add_argument("--frames", type=int, nargs=2, required=True, metavar=("START", "END"))
    rp.add_argument("--prompt", help="修复段换一种说法（英文）；修出明显不同的动作通常需要换说法、段长约 50 帧以上")

    ed = sub.add_parser("edit", help="局部手部到位或锁脚，保留段外姿势")
    ed.add_argument("clip")
    ed.add_argument("candidate")
    ed.add_argument("--op", choices=["reach", "plant"], required=True)
    ed.add_argument("--joint", choices=["LeftHand", "RightHand", "LeftFoot", "RightFoot"], required=True)
    ed.add_argument("--window", type=int, nargs=2, required=True, metavar=("LO","HI"), help="两端保持原样")
    ed.add_argument("--hold", type=int, nargs=2, required=True, metavar=("A","B"), help="到位帧段，两端包含")
    position = ed.add_mutually_exclusive_group()
    position.add_argument("--offset", type=float, nargs=3, metavar=("X","Y","Z"), help="相对各体型保持首帧手中心的 HRP 偏移")
    position.add_argument("--target", type=float, nargs=3, metavar=("X","Y","Z"), help="手中心在 HRP 局部坐标系的目标，stud")
    ed.add_argument("--studio", action="store_true", help="读取测试副本各体型的实际关节位置")
    af = sub.add_parser("autofix", help="按评审和硬指标的错误标签自动修复，最多 3 轮，不过就淘汰")
    af.add_argument("clip", nargs="+")
    af.add_argument("--include-warn", action="store_true", help="硬指标的 warn 也当标签")
    af.add_argument("--max-rounds", type=int)

    fo = sub.add_parser("force", help="给攻击动作补力度：转胯、重心前移、压缩出手时间")
    fo.add_argument("clip")
    fo.add_argument("candidate")
    fo.add_argument("--preset", default="", help="straight_right / slash_right / uppercut_right / lift_both")
    fo.add_argument("--opts", default="{}", help="覆盖预设的 JSON，字段见 tools/force_layer.py 的 DEFAULTS")
    fo.add_argument("--launch", type=int, help="开始出手的帧，默认自动找")
    fo.add_argument("--impact", type=int, help="命中帧，默认自动找")
    fo.add_argument("--start", type=int, help="开始蓄力的帧，默认 launch 前 14 帧")
    fo.add_argument("--no-layer", action="store_true", help="只变速")
    fo.add_argument("--no-retime", action="store_true", help="只补力度，不变速")
    fo.add_argument("--suffix", default="_force")

    va = sub.add_parser("vfx-auto", help="找节拍、选配方，写特效计划草稿（不需要 Studio）")
    va.add_argument("clip", nargs="+")
    va.add_argument("--force", action="store_true", help="覆盖已定稿（不是 vfx-auto 写的）计划")
    v = sub.add_parser("vfx", help="挂特效截帧、查 marker 同步、导出")
    v.add_argument("clip")
    v.add_argument("--element", action="append", help="预览哪些元素，可重复；默认 fire 和 water")
    v.add_argument("--body", action="append", help="预览哪些体型，可重复；默认 Masculine 和 Block")
    v.add_argument("--draft", action="store_true", help="边写边看：只截 Masculine 两个机位，不导出")
    v.add_argument("--phone", action="store_true", help="和 --draft 一起用：按手机画质出图")
    v.add_argument("--shots", type=int, nargs="+", help="只截这些帧（可以超过动作长度）")
    v.add_argument("--playtest", action="store_true", help="在 playtest 里检查程序化修饰（会启动并停止 playtest）")
    v.add_argument("--ground", choices=["flat", "step"], default="flat",
                   help="playtest 检查用的地面：step 在右脚下垫 0.4 stud 台阶，查地面不平时的贴地")
    v.add_argument("-q", "--quiet", action="store_true")

    w = sub.add_parser("viewer", help="把候选装进测试 place，playtest 里按键切换着看")
    w.add_argument("clip")

    lc = sub.add_parser("loco-check", help="走跑循环锁脚测量（可重复，报波动）")
    lc.add_argument("clip")
    lc.add_argument("--repeats", type=int, default=3)
    lc.add_argument("--case", action="append", help="matched / matched_actual / ws16_scaled / ws16_unscaled，可多次")
    lc.add_argument("--body", default="Masculine")
    lc.add_argument("--recompute", help="out/<clip>/locomotion/<时间>/ 目录：用存下的采样离线重算")
    lc.add_argument("--frac", type=float, help="站立脚速度取最慢多少比例的帧（默认按触地占比）")
    pb = sub.add_parser("publish", help="发布成 Roblox Animation 资产（默认只列计划）")
    pb.add_argument("clip", nargs="+")
    pb.add_argument("--creator", help="user:<用户ID> 或 group:<群组ID>；不给就用配置 [publish] creator")
    pb.add_argument("--upload", action="store_true", help="真的发布（对外操作，先确认账号和动作）")
    gk = sub.add_parser("game-kit", help="生成给游戏用的运行时包")
    gk.add_argument("clip", nargs="*")
    gk.add_argument("--out", help="输出目录，默认 out/game_kit")
    gr = sub.add_parser("grant", help="给游戏授权使用动画（Open Cloud）")
    gr.add_argument("clip", nargs="+")
    gr.add_argument("--universe", type=int, required=True)
    gr.add_argument("--upload", action="store_true")

    a = ap.parse_args(argv)
    cfg = load_config(a.config)
    if a.cmd == "check":
        res = steps.check(cfg)
        for ok, msg in res:
            print(("✓ " if ok else "✗ ") + msg)
        return 0 if all(ok for ok, _ in res) else 1
    if a.cmd == "context":
        _print(steps.context(cfg, a.request))
    elif a.cmd == "bench":
        try:
            result, ok = benchmark.execute(a, cfg)
        except (OSError, ValueError, RuntimeError) as exc:
            ap.error(str(exc))
        _print(result)
        return 0 if ok else 1
    elif a.cmd == "dynamic":
        try:
            if a.mode == "motion":
                from animgen.dynamic_review import review_motion

                holds = json.loads(a.holds.read_text(encoding="utf-8")) if a.holds else []
                _print(review_motion(a.files, a.out, holds))
            else:
                from animgen.play_review import review_play

                _print(review_play(a.source, a.out))
        except (OSError, ValueError, RuntimeError) as exc:
            ap.error(str(exc))
    elif a.cmd == "mesh":
        from animgen.mesh import build, EXAMPLE

        try:
            _print(build(cfg, a.spec or EXAMPLE, a.out, a.style, not a.no_render, a.patch))
        except (OSError, ValueError, RuntimeError) as exc:
            ap.error(str(exc))
    elif a.cmd == "trial":
        from animgen.trial import build

        try:
            _print(build(a.out or cfg.resolve("out_dir") / "emberfall", a.style))
        except (OSError, ValueError) as exc:
            ap.error(str(exc))
    elif a.cmd == "geode":
        from animgen import geode
        try:
            _print(geode.export(cfg, a.prop or geode.EXAMPLE, a.studio, a.hand))
        except (OSError, ValueError) as exc:
            ap.error(str(exc))
    elif a.cmd == "preview":
        if a.side:
            cfg.pipeline["side"] = True
        if a.sampling:
            cfg.pipeline["sampling"] = a.sampling
        res = [steps.preview(cfg, Path(sp), seed=a.seed, verbose=not a.quiet, autofix=a.autofix) for sp in a.spec]
        _print(res[0] if len(res) == 1 else res)
    elif a.cmd == "strike-sheet":
        from animgen.datatypes import Candidate
        from animgen.tools import strike_sheet

        cands = [Candidate(**json.loads(Path(p).read_text(encoding="utf-8"))) for p in a.items]
        out = Path(a.out) if a.out else Path(a.items[0]).resolve().parent / "strike_sheets"
        _print({c: {k: str(p) for k, p in r.items()} for c, r in strike_sheet.render(cands, out, at=a.at).items()})
    elif a.cmd == "boxes":
        from animgen.datatypes import Candidate
        from animgen.tools import box_sheet
        for clip in a.clip:
            d = cfg.resolve("out_dir") / clip
            cs = [Candidate(**json.loads(f.read_text(encoding="utf-8"))) for f in sorted((d / "candidates").glob("*.json"))]
            _print({k: str(v) for k, v in box_sheet.render(cs, d / "boxes", a.frames).items()})
    elif a.cmd == "pose":
        from animgen.tools import pose_check
        if a.action == "check":
            _print({sp: pose_check.check_spec(json.loads(Path(sp).read_text(encoding="utf-8"))) for sp in a.items})
        elif a.action == "goal":
            from animgen.tools import pose_goal
            _print(pose_goal.solve_goal(json.loads(a.items[0])))
        else:
            _print(pose_check.solve(json.loads(a.items[0]) if a.items else {}, json.loads(a.yaw),
                                    right=a.right, left=a.left, space=a.space, elbow=a.elbow))
    elif a.cmd == "rank":
        res = steps.rank(cfg, a.clip, Path(a.reviews) if a.reviews else None, a.reviewer)
        _print({"clip": res["clip"], "review_page": str(cfg.resolve("out_dir") / a.clip / "review.md"),
                "ranking": [(x["candidate_id"], x["score"]) for x in res["ranking"]]})
    elif a.cmd == "pairs":
        from animgen.auto import MIN_SCORE

        if a.tally:
            res = steps.rank_pairs(cfg, a.clip)
            _print({"pairwise": res["pairwise"], "ranking": [(x["candidate_id"], x["score"]) for x in res["ranking"]]})
        else:
            ids = steps.pair_candidates(cfg, a.clip, MIN_SCORE)
            _print({"candidates": ids, "tasks": [str(t) for t in steps.make_pairs(cfg, a.clip, ids)] if ids else []})
    elif a.cmd == "pick":
        _print(steps.pick(cfg, a.clip, a.candidate, a.note))
    elif a.cmd == "edit":
        from animgen import edits
        from animgen.tools.local_edit import Edit
        try:
            request = Edit(a.op, a.joint, tuple(a.window), tuple(a.hold),
                           tuple(a.target) if a.target else None, tuple(a.offset) if a.offset else None)
            result = edits.run(cfg, a.clip, a.candidate, request, a.studio)
        except (ValueError, OSError) as exc:
            ap.error(str(exc))
        _print(result)
        return 0 if result["accepted"] else 1
    elif a.cmd == "repair":
        _print(steps.repair(cfg, a.clip, a.candidate, a.frames, a.prompt))
    elif a.cmd == "auto":
        from animgen import auto
        if a.action == "start":
            if not a.items:
                ap.error("auto start 要给 spec 文件")
            _print(auto.start(cfg, [Path(s) for s in a.items], a.seed,
                              only=[int(x) for x in a.only.split(",")] if a.only else None))
        elif a.action == "resume":
            if not a.items:
                ap.error("auto resume 要给 library/selected/ 里的文件")
            _print(auto.resume(cfg, [Path(x) for x in a.items]))
        elif a.action in ("confirm", "report"):
            from animgen import rework
            clips = a.items or sorted(p.parent.name for p in cfg.resolve("out_dir").glob("*/auto.json"))
            if a.action == "report":
                _print(rework.report(cfg, clips, auto.MIN_SCORE))
            else:
                _print({c: [str(t) for t in rework.confirm(cfg, auto._load_auto(cfg, c))] for c in clips})
        elif a.action == "next":
            if not a.items:
                ap.error("auto next 要给 clip 名")
            _print(auto.advance(cfg, a.items))
        else:
            _print(auto.status(cfg, a.items or None))
    elif a.cmd == "program":
        res = {}
        for p in a.items:
            try:
                res[p] = steps.program_check(cfg, Path(p), [int(x) for x in a.variant.split(",")] if a.variant else None,
                                             a.frames, a.cells, not a.no_render)
            except (ValueError, OSError) as e:
                res[p] = [{"problems": [str(e)]}]
        _print(res)
        return 1 if any(r["problems"] or r.get("errors") for rows in res.values() for r in rows) else 0
    elif a.cmd == "revise":
        from animgen import revise

        try:
            if a.action == "open":
                _print(revise.open_task(cfg, a.source, a.request, a.variant, a.hit, a.hit_part, a.out))
            elif a.action == "retime":
                _print(revise.retime(a.dir))
            else:
                res = revise.check(cfg, a.dir, a.frames, a.cells, not a.no_render, a.left)
                _print(res)
                return 0 if res["ok"] else 1
        except (ValueError, OSError) as exc:
            ap.error(str(exc))
    elif a.cmd == "exam":
        from animgen import auto, exam
        items = exam.load_items(Path(a.items), a.sha)
        _print(exam.report(cfg, items, auto.MIN_SCORE) if a.action == "report" else getattr(exam, a.action)(cfg, items))
    elif a.cmd == "worker":
        from animgen import jobqueue
        jobqueue.worker(cfg, poll_s=a.poll, once=a.once)
    elif a.cmd == "autofix":
        res = [steps.autofix(cfg, c, a.include_warn, a.max_rounds) for c in a.clip]
        _print(res[0] if len(res) == 1 else res)
    elif a.cmd == "force":
        opts = {**json.loads(a.opts), **({"preset": a.preset} if a.preset else {})}
        _print(steps.force(cfg, a.clip, a.candidate, opts, not a.no_layer, not a.no_retime, a.suffix,
                           launch=a.launch, impact=a.impact, start=a.start))
    elif a.cmd == "vfx-auto":
        from animgen.vfx_auto import vfx_auto

        _print([vfx_auto(cfg.resolve("out_dir"), cfg.resolve("library_dir"), c, force=a.force) for c in a.clip])
    elif a.cmd == "vfx":
        _print(steps.vfx(cfg, a.clip, a.element, a.body, a.playtest, verbose=not a.quiet, ground=a.ground,
                         draft=a.draft, shots=a.shots, phone=a.phone))
    elif a.cmd == "viewer":
        _print(steps.viewer(cfg, a.clip))
    elif a.cmd == "loco-check":
        _print(steps.loco_check(cfg, a.clip, a.repeats, a.body, a.case, a.recompute, a.frac))
    elif a.cmd == "publish":
        from animgen import publish
        _print(publish.publish(cfg, a.clip, upload=a.upload, creator=a.creator))
    elif a.cmd == "game-kit":
        from animgen import publish
        _print({"game_kit": str(publish.build_game_kit(cfg, Path(a.out) if a.out else None, a.clip or None))})
    elif a.cmd == "grant":
        from animgen import publish
        _print(publish.grant(cfg, a.clip, a.universe, upload=a.upload))
    return 0


if __name__ == "__main__":
    sys.exit(main())
