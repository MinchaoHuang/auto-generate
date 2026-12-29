import math

from animgen.tools import arm_clear, leg_clear
from animgen.tools import motion_ops as mo
from animgen.tools import program


def _prog(hand):
    return {"frames": 13, "allow": 0.3, "tracks": {"pelvis": [[0, [0, -0.08, 0]]], "hand_r": [[0, hand], [12, hand]]}}


def _worst(c):
    legs = leg_clear.Legs(c)
    return max(legs.depth(f, "Right") for f in range(c.frames))


def _raw(prog, monkeypatch):
    with monkeypatch.context() as m:
        clear = arm_clear.clear_arms
        m.setattr(arm_clear, "clear_arms", lambda *a, **k: clear(*a, **{**k, "legs": False}))
        return program.build(prog, "v0")


def _hand(c):
    return mo.fk_frame(c, 6)["RightHand"][1]


def test_inside_measures_depth_from_the_surface():
    assert leg_clear.inside("Masculine", "RightUpperLeg", [5.0, 0.0, 0.0]) == 0
    assert leg_clear.inside("Masculine", "RightUpperLeg", [0.0, 0.0, 0.0]) > 0.2


def test_hand_in_the_thigh_is_moved_out_a_little(monkeypatch):
    prog = _prog([-1.0, -1.3, 0.1])
    raw, new = _raw(prog, monkeypatch), program.build(prog, "v0")
    assert _worst(raw) > leg_clear.DEEP and leg_clear.report(raw)
    assert _worst(new) < leg_clear.DEEP and not leg_clear.report(new)
    assert math.dist(_hand(raw), _hand(new)) < 0.5


def test_hand_away_from_the_legs_is_left_alone(monkeypatch):
    prog = _prog([-1.6, -0.3, 0.8])
    raw, new = _raw(prog, monkeypatch), program.build(prog, "v0")
    assert _worst(raw) == 0 and raw.rotations == new.rotations


def test_only_frames_near_the_contact_change(monkeypatch):
    away, thigh = [-1.6, -0.3, 0.8], [-1.0, -1.3, 0.1]
    prog = _prog(thigh)
    prog["frames"] = 45
    prog["tracks"]["hand_r"] = [[0, away], [10, away], [16, thigh], [22, away], [44, away]]
    raw, new = _raw(prog, monkeypatch), program.build(prog, "v0")
    a, b = raw.rotations["RightUpperArm"], new.rotations["RightUpperArm"]
    assert a[16] != b[16] and a[:5] == b[:5] and a[30:] == b[30:]
