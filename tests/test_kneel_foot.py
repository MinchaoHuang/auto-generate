"""单膝跪地换到真人体型：跪着的腿先碰地时，另一只踩地的脚不能悬空。"""

import pytest

from animgen.tools import bodies, motion_ops as mo, program as P
from test_hit_and_pivot import LUAU, run_contact_fit

KNEEL = {"fps": 30, "frames": 40, "life": 0, "tracks": {
    "pelvis": [[0, [0, -0.08, 0]], [15, [0, -1.13, 0.35]], [39, [0, -1.13, 0.35]]],
    "hips": [[0, [0, 0, 0]], [15, [10, 24, 0]], [39, [10, 24, 0]]],
    "foot_l": [[0, [0.6, 0.1, 0, 8, 0]], [6, [0.6, 0.7, 0, 8, 0]], [39, [0.6, 0.7, 0, 8, 0]]],
    "foot_r": [[0, [-0.55, -0.1, 0, -4, 0]], [15, [-0.55, -0.75, 0, -4, 65]], [39, [-0.55, -0.75, 0, -4, 65]]]}}


@pytest.fixture(scope="module")
def kneel():
    return P.compile_program(KNEEL)


def gap(c, body, f, foot):
    p = bodies.fit(c, body, [f])[0]
    return bodies._lowest(p[foot], bodies.load(body)["sizes"][foot]) - bodies.ground(body)


@pytest.mark.parametrize("body", bodies.NAMES)
def test_front_foot_stays_on_the_ground(kneel, body, monkeypatch):
    assert abs(gap(kneel, body, 30, "LeftFoot")) < 0.02
    track = mo.contact_track
    monkeypatch.setattr(mo, "contact_track", lambda c: {k: v for k, v in track(c).items() if k != "feet"})
    assert gap(kneel, body, 30, "LeftFoot") > 0.08  # 不放回去就是悬空的


def test_only_the_standing_foot_is_recorded_while_kneeling(kneel):
    t = mo.contact_track(kneel)
    assert list(t["knees"]) == ["Right"] and list(t["feet"]) == ["Left"]
    assert t["feet"]["Left"]["start"] > 3 and t["feet"]["Left"]["rows"][-1][1] == 1


@pytest.mark.skipif(not LUAU, reason="没有 luau 命令行")
@pytest.mark.parametrize("body", bodies.NAMES)
@pytest.mark.parametrize("f", [9, 12, 30])
def test_game_runtime_matches_python(kneel, body, f):
    rig, data = bodies._Rig(body), mo.contact_track(kneel)
    rig.pose(kneel, f)
    bodies._fit_root(rig, mo.clearance(kneel)[f])
    got = run_contact_fit(rig, data, f, "LeftFoot")
    bodies._fit_contact(rig, data, f)
    assert got == pytest.approx(rig.cf("LeftFoot")[1], abs=2e-3)
