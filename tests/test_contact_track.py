"""换体型用的接触记录：不需要 Studio。"""
import unittest

from animgen import r15
from animgen.datatypes import Candidate
from animgen.tools import motion_ops as mo


def cand(n=10, **rot):
    r = {j: [[0.0, 0.0, 0.0]] * n for j in r15.JOINT_OFFSETS}
    r.update(rot)
    return Candidate(id="t", source="kimodo", rig="R15", fps=30, frames=n, rotations=r, root=[[0.0, 0.0, 0.0]] * n)


class ContactTrack(unittest.TestCase):
    def test_standing_has_no_contact(self):
        self.assertIsNone(mo.contact_track(cand()))

    def test_hand_on_chest_is_recorded_only_while_it_is_there(self):
        up = [[0.0, 0.0, 0.0]] * 3 + [[0.6, 0.8, 0.0]] * 4 + [[0.0, 0.0, 0.0]] * 3
        low = [[0.0, 0.0, 0.0]] * 3 + [[2.0, 0.0, 0.0]] * 4 + [[0.0, 0.0, 0.0]] * 3
        t = mo.contact_track(cand(RightUpperArm=up, RightLowerArm=low))
        self.assertEqual(list(t["hands"]), ["Right"])
        self.assertNotIn("knees", t)
        tr = t["hands"]["Right"]
        self.assertEqual((tr["start"], len(tr["rows"])), (2, 6))
        self.assertTrue(all(len(r) == 12 for r in tr["rows"]))
        self.assertGreater(tr["rows"][2][3], 0.3)


if __name__ == "__main__":
    unittest.main()
