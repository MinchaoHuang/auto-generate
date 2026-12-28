"""会位移的动作：淡出时身体被拖回起点，不能算成脚滑。"""

import unittest

from animgen.tools.studio import MCPStudio, _summarize_samples, _travel_shift


def sample(t, z, out=None):
    foot = [0.0, 0.0, z]
    return {"t": t, "Left": foot, "Right": foot, **({"out": True} if out else {})}


class TravelSlideTest(unittest.TestCase):
    ROWS = [sample(0.2, 0.0), sample(0.3, 0.1), sample(0.4, -3.0, True), sample(0.5, -6.0, True)]

    def test_fade_out_is_reported_apart(self):
        r = _summarize_samples(self.ROWS, travel=True)
        self.assertEqual((r["Left_planted_slide"], r["Left_contact_slide"], r["Left_fade_out_slide"]), (0.1, 0.1, 6.1))

    def test_no_fade_samples_is_not_zero(self):
        self.assertIsNone(_summarize_samples(self.ROWS[:2], travel=True)["Left_fade_out_slide"])

    def test_target_shift_uses_the_peak_frame(self):
        reach = {"layer": "hand_reach", "params": {"target": "enemy", "offset": [0, 0, 0], "window": {"peak": "hit"}}}
        path, marks = [[0, 0], [-1, -2], [-3, -4]], [{"name": "hit", "frame": 1}]
        got = _travel_shift([reach, {"layer": "foot_plant"}], path, marks)
        self.assertEqual((got[0]["travelShift"], got[1]), ([-1, -2], {"layer": "foot_plant"}))
        self.assertNotIn("travelShift", reach)
        self.assertEqual(_travel_shift([reach], None, marks), [reach])

    def test_in_place_clips_still_count_everything(self):
        r = _summarize_samples(self.ROWS)
        self.assertEqual(r["Left_planted_slide"], 6.2)
        self.assertNotIn("Left_fade_out_slide", r)


class MissingBodiesTest(unittest.TestCase):
    def test_lists_bodies_without_a_template(self):
        class Fake:
            settings = {"test_bodies": ["Masculine", "Feminine", "Block"]}

            class mcp:
                luau = staticmethod(lambda code: "Block,Feminine\n")

        self.assertEqual(MCPStudio.missing_bodies(Fake()), ["Masculine"])


if __name__ == "__main__":
    unittest.main()
