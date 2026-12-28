"""脚和膝盖跟着骨盆走（关键帧末尾写 "p"）：空翻、翻滚的腾空段不用逐帧换算世界坐标。"""

import copy
import math

import pytest

from animgen.tools import mixamo as mx, motion_ops as mo, program as P, protect

TUCK = [0.35, 0.75, -0.9, 0, 10, "p"]


def flip(**more):
    foot = lambda s: [[0, [0.6 * s, 0, 0, 0, 0]], [14, [0.6 * s, 0, 0, 0, 0]], [17, [0.6 * s, 0, 0, 0, 45]],
                      [23, [0.35 * s, *TUCK[1:]]], [32, [0.35 * s, *TUCK[1:]]], [38, [0.6 * s, -2.6, 0, 0, 0]], [59, [0.6 * s, -2.6, 0, 0, 0]]]
    return {"fps": 30, "frames": 60, "life": 0, "air": [[17, 38]], "tracks": {
        "pelvis": [[0, [0, -0.08, 0]], [11, [0, -0.8, -0.1]], [17, [0, 0, -0.4]], [28, [0, 1.8, -1.6]], [38, [0, -0.4, -2.8]], [44, [0, -0.9, -2.7]], [59, [0, -0.1, -2.6]]],
        "hips": [[0, [0, 0, 0]], [11, [0, 25, 0]], [17, [0, -25, 0]], [38, [0, -340, 0], "lin"], [44, [0, -330, 0]], [59, [0, -360, 0]]],
        "chest": [[0, [0, 0, 0]], [11, [0, 35, 0]], [17, [0, -25, 0]], [38, [0, -335, 0], "lin"], [44, [0, -320, 0]], [59, [0, -360, 0]]],
        "head": [[0, [0, 0, 0]], [17, [0, -25, 0]], [38, [0, -340, 0], "lin"], [59, [0, -360, 0]]],
        "foot_l": foot(1), "foot_r": foot(-1), **more}}


def knee_hinge(c, f, side):
    """膝盖转轴和骨盆左右轴的一致程度：1 是正常往前弯，负的就是反弯。"""
    p = mo.fk_frame(c, f)
    return mx.dot(*(mx.mv(p[k][0], [1, 0, 0]) for k in (f"{side}UpperLeg", "LowerTorso")))


def test_tuck_stays_with_the_body():
    c = P.compile_program(flip())
    for f in range(23, 33):
        assert math.dist(protect.where(mo.fk_frame(c, f), "foot_l", "p"), [0.35, -0.9, 0.75]) < 0.02


def test_auto_knees_never_bend_backwards_upside_down():
    prog = flip()
    c = P.compile_program(prog)
    # 同一段脚步写成世界坐标，膝盖也不能反弯
    world = copy.deepcopy(prog)
    for k, s in (("foot_l", "Left"), ("foot_r", "Right")):
        rows = []
        for f in range(18, 38):
            q = P._w(mo.fk_frame(c, f)[f"{s}Foot"][1])
            rows.append([f, [q[0], q[2], max(0, q[1] - mo.ground_y() - 0.156), 0, -20 - 15 * (f - 17)], "lin"])
        world["tracks"][k] = [r for r in prog["tracks"][k] if r[0] <= 17 or r[0] >= 38] + rows
    for p in (prog, world):
        c = P.compile_program(p)
        assert min(knee_hinge(c, f, s) for f in range(18, 38) for s in ("Left", "Right")) > 0.5


def test_takeoff_and_landing_are_smooth_and_planted():
    c = P.build(flip(), "x")
    assert c.meta["planted"]["LeftFoot"][0][0] == 0 and c.meta["planted"]["LeftFoot"][-1][1] == 59
    on = {f for a, b in c.meta["planted"]["LeftFoot"] for f in range(a, b + 1)}
    assert not on & set(range(18, 38))
    body = [protect.where(mo.fk_frame(c, f), "foot_l", "p") for f in range(c.frames)]
    assert max(math.dist(a, b) for a, b in zip(body[17:38], body[18:39])) < 0.8  # 和踢腿差不多快，没有一帧跳过去


def test_sideways_flip_keeps_the_foot_under_the_leg():
    prog = flip()
    prog["tracks"]["hips"] = [[0, [0, 0, 0]], [17, [0, 0, 20]], [38, [0, 0, 340], "lin"], [59, [0, 0, 360]]]
    c = P.compile_program(prog)
    for f in range(23, 33):
        p = mo.fk_frame(c, f)
        got, want = mx.mul(mx.tr(p["LowerTorso"][0]), p["LeftFoot"][0]), P.rot([0, 10, 0])
        assert max(abs(got[i][j] - want[i][j]) for i in range(3) for j in range(3)) < 0.01


def test_side_split_keeps_knees_to_the_front():
    prog = flip()
    for k, s in (("foot_l", 1), ("foot_r", -1)):
        prog["tracks"][k][3:5] = [[f, [1.7 * s, 0, y, 0, 0, "p"]] for f, y in ((23, -0.4), (28, -0.2), (32, -0.4))]
    c = P.compile_program(prog)
    for f in range(23, 33):
        p = mo.fk_frame(c, f)
        for s in ("Left", "Right"):
            d = mx.sub(mx.mv(p[f"{s}LowerLeg"][0], [0, 1, 0]), mx.mv(p[f"{s}UpperLeg"][0], [0, 1, 0]))
            assert -mx.mv(mx.tr(p["LowerTorso"][0]), d)[2] > 0.1


def test_pivot_offset_ends_at_the_flip():
    prog = flip()
    prog["pivot"] = [{"part": "foot_l", "frames": [2, 10]}]
    prog["tracks"]["foot_l"][1:1] = [[2, [0.6, 0, 0, 0, 0]], [10, [0.6, 0, 0, 60, 0]]]
    prog["tracks"]["foot_l"][3] = [14, [0.6, 0, 0, 60, 0]]
    prog["tracks"]["foot_l"][4] = [17, [0.6, 0, 0, 60, 45]]
    assert P.validate(prog) == []
    land = protect.where(mo.fk_frame(P.compile_program(prog), 45), "foot_l", "w")
    assert math.dist([land[0], land[2]], [0.6, -2.6]) < 0.05


def test_knee_can_follow_the_body():
    c = P.compile_program(flip(knee_l=[[0, [0.7, 0, 1, "p"]]]))
    p = mo.fk_frame(c, 28)
    d = mx.mv(mx.tr(p["LowerTorso"][0]), mx.sub(mx.mv(p["LeftLowerLeg"][0], [0, 1, 0]), mx.mv(p["LeftUpperLeg"][0], [0, 1, 0])))
    assert -d[0] > 0.2 and -d[2] > 0


def test_keep_and_report_use_the_body_frame():
    from animgen.tools import stages

    prog = {**flip(), "keep": [{"part": "foot_l", "frames": 23}]}
    trace = []
    c = P.build(prog, "x", trace)
    assert c.meta["keep"][0]["ref"] == "p" and protect.broken(c) == []
    row = next(r for r in stages.key_errors(prog, trace) if r["track"] == "foot_l" and r["frame"] == 23)
    assert row["ref"] == "p" and row["err"][-1] < 0.05


def test_revise_leaves_the_flip_alone():
    old = flip()
    new = copy.deepcopy(old)
    new["tracks"]["hand_l"] = [[0, [1.5, -1, 0.1]], [50, [1.0, 0.4, 1.4]]]
    new["base"] = {"program": old, "change": [{"parts": ["hand_l"], "frames": [44, 59]}]}
    assert P.validate(new) == []
    a, b = P.build(old, "a"), P.build(new, "b")
    for f in range(60):
        assert math.dist(mo.fk_frame(a, f)["LeftFoot"][1], mo.fk_frame(b, f)["LeftFoot"][1]) < 0.01


@pytest.mark.parametrize("track,value,word", [("foot_l", [0, 0, 0, 0, 0, "c"], "参考系"), ("foot_l", [0, 0, 0, 0, "p"], "5 个数"),
                                              ("knee_l", [0, 0, 1, "h"], "参考系"), ("pelvis", [0, 0, 0, "p"], "3 个数")])
def test_bad_values_are_explained(track, value, word):
    prog = flip()
    prog["tracks"][track] = [[0, value]]
    assert any(word in x for x in P.validate(prog))


def test_loop_feet_stay_in_world():
    prog = {"frames": 21, "loop": True, "tracks": {"foot_l": [[0, [0.5, 0, -2, 0, 0, "p"]]]}}
    assert any("循环" in x for x in P.validate(prog))
