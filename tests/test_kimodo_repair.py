"""Kimodo 局部修复：约束帧选择、源 npz 路径映射、约束格式、拼接、KimodoGenerator.repair 读现成结果。不需要 GPU。"""

import importlib.util
import json
import math
import tempfile
import unittest
from pathlib import Path

from animgen.datatypes import Candidate, MotionSpec
from animgen.tools.generators import KimodoGenerator

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("kimodo_repair", ROOT / "scripts" / "kimodo_repair.py")
kr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(kr)

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

HEADS = {
    "Hips": (0, 1.0, 0), "Chest": (0, 1.3, 0), "Neck1": (0, 1.5, 0), "Head": (0, 1.6, 0.02),
    "LeftShoulder": (0.05, 1.45, 0), "RightShoulder": (-0.05, 1.45, 0),
    "LeftArm": (0.2, 1.45, 0), "LeftForeArm": (0.5, 1.45, 0), "LeftHand": (0.75, 1.45, 0),
    "RightArm": (-0.2, 1.45, 0), "RightForeArm": (-0.5, 1.45, 0), "RightHand": (-0.75, 1.45, 0),
    "LeftLeg": (0.1, 0.95, 0), "LeftShin": (0.1, 0.5, 0), "LeftFoot": (0.1, 0.08, 0), "LeftToeBase": (0.1, 0.0, 0.1),
    "RightLeg": (-0.1, 0.95, 0), "RightShin": (-0.1, 0.5, 0), "RightFoot": (-0.1, 0.08, 0),
    "RightToeBase": (-0.1, 0.0, 0.1),
}
I3 = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]


def _soma_dump(T: int, source: str) -> dict:
    rest = {b: {"head": list(h), "mat": I3} for b, h in HEADS.items()}
    anim = {b: [{"head": list(h), "mat": I3} for _ in range(T)] for b, h in HEADS.items()}
    return {"fps": 30, "frames": T, "source": source, "rest": rest, "anim": anim}


class ConstraintFrames(unittest.TestCase):
    def test_middle_segment(self):
        fr = kr.select_constraint_frames(90, 30, 59, stride=3, margin=8)
        self.assertFalse(any(30 <= f <= 59 for f in fr))
        # 边界两侧 margin 帧全取
        for f in list(range(22, 30)) + list(range(60, 68)):
            self.assertIn(f, fr)
        self.assertIn(0, fr)
        self.assertIn(89, fr)
        # 远处隔 stride 取：相邻约束帧间隔不超过 stride
        self.assertLessEqual(max(b - a for a, b in zip(fr, fr[1:]) if b < 30 or a > 59), 3)
        # 比全取少
        self.assertLess(len(fr), 60)
        self.assertEqual(fr, sorted(set(fr)))

    def test_grid_hugs_dense_zone(self):
        fr = kr.select_constraint_frames(90, 40, 49, stride=4, margin=2)
        # 全取区是 38、39；网格从 37 开始往外每 4 帧：37、33、29…
        self.assertIn(38, fr)
        self.assertIn(39, fr)
        self.assertIn(37, fr)  # a - margin - 1 = 37，网格起点
        self.assertNotIn(36, fr)
        self.assertIn(33, fr)

    def test_segment_at_end(self):
        fr = kr.select_constraint_frames(90, 60, 89, stride=3, margin=8)
        self.assertEqual(max(fr), 59)
        self.assertTrue(all(f in fr for f in range(52, 60)))
        self.assertIn(0, fr)

    def test_segment_at_start(self):
        fr = kr.select_constraint_frames(90, 0, 10)
        self.assertEqual(min(fr), 11)
        self.assertIn(89, fr)

    def test_stride_one_takes_all(self):
        self.assertEqual(kr.select_constraint_frames(20, 5, 9, stride=1, margin=0),
                         [f for f in range(20) if not 5 <= f <= 9])

    def test_bad_ranges(self):
        with self.assertRaises(ValueError):
            kr.select_constraint_frames(90, 50, 40)
        with self.assertRaises(ValueError):
            kr.select_constraint_frames(90, 10, 90)
        with self.assertRaises(ValueError):
            kr.select_constraint_frames(90, 0, 89)


class SourceMapping(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.run = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _touch(self, rel):
        p = self.run / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x")
        return p

    def _meta(self, samples):
        (self.run / "meta.json").write_text(json.dumps({"samples": samples}))

    def test_names(self):
        self.assertEqual(kr.normalize_sample_name("sample_03.json"), "sample_03")
        self.assertEqual(kr.normalize_sample_name("3"), "sample_03")
        self.assertEqual(kr.repair_dir_name("sample_00", 60, 89), "repair_sample_00_60_89")
        with self.assertRaises(ValueError):
            kr.normalize_sample_name("kimodo_v0_00")

    def test_npz_field_in_meta(self):
        p = self._touch("kimodo_v2/kimodo_v2_01.npz")
        self._meta([{"sample": "sample_05.json", "variant": "x", "npz": "kimodo_v2/kimodo_v2_01.npz"}])
        self.assertEqual(kr.locate_source_npz(self.run, "sample_05"), p)

    def test_source_field_in_sample_json(self):
        p = self._touch("kimodo_v1/kimodo_v1_00.npz")
        (self.run / "sample_02.json").write_text(json.dumps(_soma_dump(2, "kimodo_v1_00.npz")))
        self.assertEqual(kr.locate_source_npz(self.run, "sample_02"), p)

    def test_single_variant_names(self):
        p = self._touch("kimodo/kimodo_01.npz")
        (self.run / "sample_01.json").write_text(json.dumps(_soma_dump(2, "kimodo_01.npz")))
        self.assertEqual(kr.locate_source_npz(self.run, "sample_01"), p)
        q = self._touch("kimodo.npz")
        (self.run / "sample_00.json").write_text(json.dumps(_soma_dump(2, "kimodo.npz")))
        self.assertEqual(kr.locate_source_npz(self.run, "sample_00"), q)

    def test_meta_order_fallback(self):
        # 和 r1 一样：3 个 variant，每个 2 个样本，meta 里没有 npz 字段、也没有 sample json
        labels = ["peak_fullbody", "peak_fullbody", "peak_hands", "peak_hands", "text_only", "text_only"]
        self._meta([{"sample": f"sample_{i:02d}.json", "variant": l} for i, l in enumerate(labels)])
        p = self._touch("kimodo_v2/kimodo_v2_01.npz")
        self.assertEqual(kr.locate_source_npz(self.run, "sample_05"), p)
        self.assertEqual(kr.npz_from_meta_order(self.run, json.loads((self.run / "meta.json").read_text())["samples"],
                                                "sample_02"),
                         [self.run / "kimodo_v1" / "kimodo_v1_00.npz"])

    def test_meta_order_single_variant(self):
        self._meta([{"sample": "sample_00.json", "variant": "default"}])
        cands = kr.npz_from_meta_order(self.run, json.loads((self.run / "meta.json").read_text())["samples"],
                                       "sample_00")
        self.assertEqual(cands, [self.run / "kimodo" / "kimodo_00.npz", self.run / "kimodo.npz"])

    def test_missing(self):
        self._meta([{"sample": "sample_00.json", "variant": "a"}])
        with self.assertRaises(FileNotFoundError):
            kr.locate_source_npz(self.run, "sample_00")


@unittest.skipIf(np is None, "需要 numpy")
class ConstraintFormat(unittest.TestCase):
    def _rot(self, axis, ang):
        axis = np.asarray(axis, float) / np.linalg.norm(axis)
        K = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
        return np.eye(3) + math.sin(ang) * K + (1 - math.cos(ang)) * K @ K

    def test_log_map_batch(self):
        Rs = np.stack([np.eye(3), self._rot([0, 1, 0], 0.7), self._rot([1, 1, 0], 2.0), self._rot([0, 0, 1], math.pi)])
        aa = kr.log_map_batch(Rs)
        np.testing.assert_allclose(aa[0], 0, atol=1e-9)
        np.testing.assert_allclose(aa[1], [0, 0.7, 0], atol=1e-6)
        np.testing.assert_allclose(aa[2], np.array([1, 1, 0]) / math.sqrt(2) * 2.0, atol=1e-6)
        self.assertAlmostEqual(float(np.linalg.norm(aa[3])), math.pi, places=5)
        np.testing.assert_allclose(np.abs(aa[3]), [0, 0, math.pi], atol=1e-5)

    def _fake_npz(self, T=12, J=77):
        rng = np.random.default_rng(0)
        loc = np.stack([[self._rot(rng.normal(size=3), rng.uniform(0, 1)) for _ in range(J)] for _ in range(T)])
        root = np.c_[np.linspace(0.3, 0.6, T), np.full(T, 0.95), np.linspace(-0.2, 0.1, T)]
        smooth = root.copy()
        smooth[:, 1] = 0
        smooth[:, 0] += 0.001
        return {"local_rot_mats": loc.astype(np.float32), "root_positions": root.astype(np.float32),
                "smooth_root_pos": smooth.astype(np.float32)}

    def test_fullbody_constraint(self):
        d = self._fake_npz()
        frames = [0, 3, 4, 11]
        (c,) = kr.build_repair_constraints(d, frames)
        self.assertEqual(c["type"], "fullbody")
        self.assertEqual(c["frame_indices"], frames)
        rots = np.array(c["local_joints_rot"])
        self.assertEqual(rots.shape, (4, 77, 3))
        # 轴角能还原成原来的局部旋转
        back = self._rot(rots[1, 5], np.linalg.norm(rots[1, 5]))
        np.testing.assert_allclose(back, d["local_rot_mats"][3, 5], atol=1e-4)
        root = np.array(c["root_positions"])
        np.testing.assert_allclose(root[0], [0, 0.95, 0], atol=1e-5)  # 第 0 帧髋 XZ 在原点，Y 是绝对高度
        np.testing.assert_allclose(root[3, [0, 2]], d["root_positions"][11, [0, 2]] - d["root_positions"][0, [0, 2]],
                                   atol=1e-5)
        self.assertEqual(np.array(c["smooth_root_2d"]).shape, (4, 2))

    def test_splice_keeps_outside(self):
        class NpzLike(dict):
            @property
            def files(self):
                return list(self.keys())

        T = 10
        orig = NpzLike(posed_joints=np.zeros((T, 3, 3)), root_positions=np.zeros((T, 3)))
        new = NpzLike(posed_joints=np.ones((T, 3, 3)), root_positions=np.ones((T, 3)), extra=np.array(5))
        out = kr.splice(orig, new, 3, 6)
        self.assertTrue((out["posed_joints"][:3] == 0).all() and (out["posed_joints"][7:] == 0).all())
        self.assertTrue((out["posed_joints"][3:7] == 1).all())
        self.assertEqual(int(out["extra"]), 5)


class GeneratorRepair(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.run = Path(self.tmp.name) / "clip" / "r1"
        self.run.mkdir(parents=True)
        (self.run / "sample_00.json").write_text(json.dumps(_soma_dump(4, "kimodo_v0_00.npz")))
        self.spec = MotionSpec(clip="clip", category="emote", text="t", frames=4, kimodo={"prompt": "p"})
        self.cand = Candidate(id="clip_r1_c0", source="kimodo", rig="R15", fps=30, frames=4, rotations={}, root=[],
                              meta={"source_file": str(self.run / "sample_00.json"), "kimodo_variant": "v"})

    def tearDown(self):
        self.tmp.cleanup()

    def _gen(self, **s):
        return KimodoGenerator({"runs_dir": str(Path(self.tmp.name)), **s})

    def test_target(self):
        run, sample, a, b = self._gen()._repair_target(self.cand, [1, 2])
        self.assertEqual((run, sample, a, b), (self.run, "sample_00", 1, 2))
        with self.assertRaises(ValueError):
            self._gen()._repair_target(self.cand, [1, 9])
        with self.assertRaises(ValueError):
            self._gen()._repair_target(Candidate(id="x", source="kimodo", rig="R15", fps=30, frames=4, rotations={}, root=[]), [1, 2])

    def test_not_wsl_without_results(self):
        with self.assertRaises(RuntimeError) as cm:
            self._gen().repair(self.cand, [1, 2], self.spec)
        self.assertIn("3090", str(cm.exception))

    def test_reads_existing_results_and_picks_smoothest_seam(self):
        out = self.run / "repair_sample_00_1_2"
        out.mkdir()
        for i in range(2):
            (out / f"sample_{i:02d}.json").write_text(json.dumps(_soma_dump(4, f"kimodo_{i:02d}_spliced.npz")))
        (out / "meta.json").write_text(json.dumps({"frames": [1, 2], "prompt": "p", "samples": [
            {"sample": "sample_00.json", "prompt": "p", "metrics": {"seam_jerk_deg": {"1": {"new": 5.0}, "3": {"new": 1.0}}}},
            {"sample": "sample_01.json", "prompt": "p", "metrics": {"seam_jerk_deg": {"1": {"new": 2.0}, "3": {"new": 2.5}}}},
        ]}))
        fixed = self._gen().repair(self.cand, [1, 2], self.spec)
        self.assertEqual(fixed.id, "clip_r1_c0_fix1_2")
        self.assertEqual(fixed.meta["repaired_from"], "clip_r1_c0")
        self.assertEqual(fixed.meta["repaired_frames"], [1, 2])
        self.assertTrue(fixed.meta["source_file"].endswith("repair_sample_00_1_2/sample_01.json"))
        self.assertEqual(len(fixed.meta["repair_alternatives"]), 1)
        self.assertEqual(fixed.meta["kimodo_variant"], "v")
        self.assertEqual(fixed.frames, 4)
        # 要求的新说法和现成结果不一致时不复用
        spec2 = MotionSpec(clip="clip", category="emote", text="t", frames=4, kimodo={"prompt": "p", "repair_prompt": "other"})
        with self.assertRaises(RuntimeError):
            self._gen().repair(self.cand, [1, 2], spec2)


if __name__ == "__main__":
    unittest.main()
