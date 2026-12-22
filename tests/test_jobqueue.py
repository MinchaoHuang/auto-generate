"""git 任务队列：临时 bare 仓库当 origin，克隆出 "mac" 和 "pc" 两份，不碰 GitHub 和真实仓库。"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from animgen import jobqueue


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=str(cwd), check=True, capture_output=True, text=True).stdout


class QueueTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="animgen_queue_"))
        self.origin = self.tmp / "origin.git"
        git(self.tmp, "init", "--bare", "-q", str(self.origin))
        seed = self.tmp / "seed"
        git(self.tmp, "init", "-q", str(seed))
        self._config(seed)
        (seed / "README.md").write_text("seed\n", encoding="utf-8")
        git(seed, "add", "README.md")
        git(seed, "commit", "-q", "-m", "init")
        git(seed, "push", "-q", str(self.origin), "HEAD:refs/heads/main")
        self.mac = self._clone("mac")
        self.pc = self._clone("pc")

    def tearDown(self):
        def onerror(func, path, exc):  # Windows 上 .git 里的只读对象文件
            import os
            import stat
            os.chmod(path, stat.S_IWRITE)
            func(path)
        shutil.rmtree(self.tmp, onerror=onerror)

    @staticmethod
    def _config(repo: Path):
        git(repo, "config", "user.name", "Queue Test")
        git(repo, "config", "user.email", "queue-test@example.invalid")
        git(repo, "config", "commit.gpgsign", "false")

    def _clone(self, name: str) -> Path:
        d = self.tmp / name
        git(self.tmp, "clone", "-q", "-b", "main", str(self.origin), str(d))
        self._config(d)
        return d


class TestJobQueue(QueueTestBase):
    def test_roundtrip_done(self):
        job = jobqueue.submit(self.mac, "gen", {"spec": {"clip": "c1"}, "seed": 0, "n": 2})
        self.assertRegex(job, r"^\d{14}-gen-[0-9a-f]{6}$")
        # 远端建好了队列分支，主分支没动
        self.assertIn("refs/heads/animgen-queue", git(self.origin, "for-each-ref"))
        self.assertEqual(git(self.mac, "status", "--porcelain").strip(), "")

        seen = []

        def handle_gen(payload):
            seen.append(payload)
            d = self.pc / "library" / "kimodo_runs" / payload["spec"]["clip"] / f"r{payload['seed']}"
            d.mkdir(parents=True)
            out = []
            for i in range(payload["n"]):
                p = d / f"sample_{i:02d}.json"
                p.write_text(json.dumps({"i": i}), encoding="utf-8")
                out.append(p)
            (d / "meta.json").write_text('{"samples": []}\n', encoding="utf-8")
            out.append(d / "meta.json")
            return out

        logs = []
        jobqueue.worker_loop(self.pc, {"gen": handle_gen}, once=True, say=logs.append)
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0]["n"], 2)

        status = jobqueue.wait(self.mac, job, timeout_s=5, poll_s=0.1)
        self.assertEqual(status["state"], "done")
        self.assertEqual(status["files"], ["library/kimodo_runs/c1/r0/meta.json",
                                           "library/kimodo_runs/c1/r0/sample_00.json",
                                           "library/kimodo_runs/c1/r0/sample_01.json"])
        got = self.mac / "library" / "kimodo_runs" / "c1" / "r0" / "sample_01.json"
        self.assertEqual(json.loads(got.read_text(encoding="utf-8")), {"i": 1})

        # 做过的任务不会再做
        jobqueue.worker_loop(self.pc, {"gen": handle_gen}, once=True, say=logs.append)
        self.assertEqual(len(seen), 1)

    def test_outputs_outside_checkout(self):
        """PC 产出写在仓库外的 files_root：回传路径仍是仓库相对路径，PC 检出里不留未跟踪文件。"""
        job = jobqueue.submit(self.mac, "gen", {"spec": {"clip": "c2"}, "seed": 1, "n": 1})
        work = self.tmp / "pc-worker-out"

        def handle_gen(payload):
            d = work / "library" / "kimodo_runs" / "c2" / "r1"
            d.mkdir(parents=True)
            p = d / "sample_00.json"
            p.write_text('{"i": 0}', encoding="utf-8")
            return [p]

        jobqueue.worker_loop(self.pc, {"gen": handle_gen}, once=True, say=lambda s: None, files_root=work)
        status = jobqueue.wait(self.mac, job, timeout_s=5, poll_s=0.1)
        self.assertEqual(status["files"], ["library/kimodo_runs/c2/r1/sample_00.json"])
        self.assertTrue((self.mac / "library/kimodo_runs/c2/r1/sample_00.json").exists())
        self.assertFalse((self.pc / "library").exists())

    def test_error_propagates(self):
        job = jobqueue.submit(self.mac, "repair", {"run": "library/kimodo_runs/x/r0", "sample": "sample_00",
                                                   "frames": [3, 9], "prompt": None})

        def boom(payload):
            raise FileNotFoundError("no npz for " + payload["sample"])

        jobqueue.worker_loop(self.pc, {"repair": boom}, once=True, say=lambda s: None)
        with self.assertRaises(RuntimeError) as cm:
            jobqueue.wait(self.mac, job, timeout_s=5, poll_s=0.1)
        self.assertIn("no npz for sample_00", str(cm.exception))

    def test_unknown_kind_and_order(self):
        j1 = jobqueue.submit(self.mac, "gen", {"k": 1})
        j2 = jobqueue.submit(self.mac, "repair", {"k": 2})
        order = []
        jobqueue.worker_loop(self.pc, {"gen": lambda p: order.append(p["k"]) or []}, once=True, say=lambda s: None)
        self.assertEqual(order, [1])
        self.assertEqual(jobqueue.wait(self.mac, j1, timeout_s=5, poll_s=0.1)["files"], [])
        with self.assertRaises(RuntimeError) as cm:
            jobqueue.wait(self.mac, j2, timeout_s=5, poll_s=0.1)
        self.assertIn("repair", str(cm.exception))

    def test_timeout_mentions_worker(self):
        job = jobqueue.submit(self.mac, "gen", {})
        with self.assertRaises(TimeoutError) as cm:
            jobqueue.wait(self.mac, job, timeout_s=0, poll_s=0)
        self.assertIn("worker", str(cm.exception))

    def test_push_race_is_retried(self):
        # 两边各自先建好 worktree，然后 pc 抢先推一个任务，mac 再推时要 rebase 重试
        jobqueue.ensure_worktree(self.mac)
        jobqueue.ensure_worktree(self.pc)
        a = jobqueue.submit(self.pc, "gen", {"from": "pc"})
        wt = self.mac / jobqueue.WORKTREE_DIR
        real_sync, calls = jobqueue._sync, []

        def first_sync_skipped(*a):  # submit 开头不拉，制造 non-fast-forward；重试时的拉取照常
            calls.append(a)
            if len(calls) > 1:
                real_sync(*a)

        with mock.patch.object(jobqueue, "_sync", side_effect=first_sync_skipped):
            b = jobqueue.submit(self.mac, "gen", {"from": "mac"})
        self.assertGreaterEqual(len(calls), 2)  # 确实走了重试
        git(wt, "fetch", "-q", "origin")
        names = git(wt, "ls-tree", "-r", "--name-only", "origin/animgen-queue")
        self.assertIn(f"jobs/{a}/request.json", names)
        self.assertIn(f"jobs/{b}/request.json", names)

    def test_worktree_recreated_after_delete(self):
        wt = jobqueue.ensure_worktree(self.mac)
        jobqueue.submit(self.mac, "gen", {})

        def onerror(func, path, exc):
            import os
            import stat
            os.chmod(path, stat.S_IWRITE)
            func(path)
        shutil.rmtree(wt, onerror=onerror)
        wt2 = jobqueue.ensure_worktree(self.mac)
        self.assertEqual(wt, wt2)
        self.assertTrue(any((wt2 / "jobs").iterdir()))


class TestKimodoQueueMode(unittest.TestCase):
    def test_generate_submits_gen_job(self):
        from animgen.datatypes import MotionSpec
        from animgen.tools.generators import KimodoGenerator

        with tempfile.TemporaryDirectory() as td:
            g = KimodoGenerator({"mode": "queue", "runs_dir": td, "queue_timeout_s": 7, "queue_poll_s": 1})
            spec = MotionSpec.from_dict({"clip": "qclip", "category": "emote", "text": "x", "kimodo": {"prompt": "a person waves"}})
            with mock.patch.object(jobqueue, "submit", return_value="J") as sub, \
                    mock.patch.object(jobqueue, "wait", return_value={"state": "done", "files": []}) as wt:
                with self.assertRaises(RuntimeError):  # 假 wait 没拷来样本
                    g.generate(spec, n=2, seed=3)
            kind, payload = sub.call_args.args[1], sub.call_args.args[2]
            self.assertEqual(kind, "gen")
            self.assertEqual((payload["seed"], payload["n"], payload["spec"]["clip"]), (3, 2, "qclip"))
            self.assertEqual(sub.call_args.kwargs["branch"], "animgen-queue")
            self.assertEqual(wt.call_args.kwargs["timeout_s"], 7.0)


if __name__ == "__main__":
    unittest.main()
