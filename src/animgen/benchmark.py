"""Public regression fixtures, independent submissions and paired study reports."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from animgen.config import REPO_ROOT
from animgen.mesh_judge import evaluate

SUITE = REPO_ROOT / "benchmarks/mesh_v1"


def tasks():
    plan = json.loads((SUITE/"suite.json").read_text())
    if not isinstance(plan, list) or not plan or len(set(plan)) != len(plan):
        raise ValueError("Invalid mesh_v1 suite")
    return {key: task_spec(SUITE/key/"task.json", key) for key in plan}


def task_spec(path, name=None):
    task = json.loads(path.read_text())
    if not isinstance(task, dict) or (name is not None and task.get("id") != name):
        raise ValueError(f"Invalid task id in {path}")
    return task


def digest(data):
    return hashlib.sha256(data).hexdigest()


def score(task, base, edit):
    result = evaluate(task, base, edit)
    result["sha256"] = {"task": digest(json.dumps(task, sort_keys=True).encode()),
                        "base": digest(base.read_bytes()), "edit": digest(edit.read_bytes())}
    return result


def regression(cfg, dest, render):
    from animgen.mesh import build

    plan = tasks()
    dest.mkdir(parents=True, exist_ok=True)
    if any(dest.iterdir()):
        raise ValueError(f"请使用空目录，保留已有结果 {dest}")
    results = {}
    for key, task in plan.items():
        folder, source = dest/key, SUITE/key
        folder.mkdir()
        try:
            for variant in ("base", "edit"):
                patch = source/"edit.json" if variant == "edit" else None
                build(cfg, source/"base.json", folder/variant, render=render, patch=patch)
            base, edit = [folder/name/"asset.glb" for name in ("base", "edit")]
            report = score(task, base, edit)
            controls = {"unchanged": (base, base), "already_edited": (edit, edit), "reversed": (edit, base)}
            report["negative_controls"] = {k: evaluate(task, *pair)["failures"] for k, pair in controls.items()}
            for name, failures in report["negative_controls"].items():
                if not failures:
                    report["failures"].append(f"Unexpected pass for {name}")
                    report["pass"] = False
        except (OSError, ValueError, RuntimeError) as exc:
            report = {"task": key, "pass": False, "failures": [str(exc)]}
        (folder/"score.json").write_text(json.dumps(report, indent=2, ensure_ascii=False)+"\n")
        results[key] = {"pass": report["pass"], "failures": report["failures"],
                        "rejected_controls": sum(bool(x) for x in report.get("negative_controls", {}).values()),
                        "score": f"{key}/score.json"}
    summary = {"suite": "mesh_v1", "mode": "reference_regression", "tasks": results,
               "passed": sum(r["pass"] for r in results.values()), "total": len(plan)}
    (dest/"summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False)+"\n")
    return summary


def register(sub):
    bench = sub.add_parser("bench", help="查看任务、独立验收 GLB、运行回归或配对比较")
    actions = bench.add_subparsers(dest="action", required=True)
    actions.add_parser("list", help="仅显示任务和约束")
    run = actions.add_parser("run", help="运行公开示例和错误对照")
    run.add_argument("--out", type=Path, required=True)
    run.add_argument("--render", action="store_true")
    judge = actions.add_parser("score", help="只用任务约束和两份 GLB 评分")
    judge.add_argument("task", help="公开题 id 或独立 task.json 文件")
    judge.add_argument("base", type=Path)
    judge.add_argument("edit", type=Path)
    trace = actions.add_parser("trace", help="根据检查点验收一份游戏状态日志")
    trace.add_argument("spec", type=Path)
    trace.add_argument("log", type=Path)
    study = actions.add_parser("compare", help="比较来自配对实验的结果")
    study.add_argument("study", type=Path)
    study.add_argument("--verify-mesh", type=Path, metavar="TASK_DIR",
                       help="从 TASK_DIR/<task>/task.json 对每个通过记录重新验收两份 GLB")


def execute(args, cfg):
    if args.action == "list":
        return tasks(), True
    if args.action == "run":
        result = regression(cfg, args.out, args.render)
        return result, result["passed"] == result["total"]
    if args.action == "score":
        task = task_spec(Path(args.task)) if args.task.endswith(".json") else tasks().get(args.task)
        if not task:
            raise ValueError(f"未知任务 {args.task}")
        result = score(task, args.base, args.edit)
        return result, result["pass"]
    if args.action == "trace":
        from animgen.trace_judge import evaluate_trace
        result = evaluate_trace(task_spec(args.spec), json.loads(args.log.read_text()))
        return result, result["pass"]
    from animgen.paired import compare

    def verify_pass(name, proof):
        if Path(name).name != name or name in (".", ".."):
            raise ValueError(f"Invalid task id: {name}")
        if (not isinstance(proof, dict) or set(proof) != {"base", "edit"}
                or not all(isinstance(v, str) for v in proof.values())):
            raise ValueError(f"{name} 缺少 base 和 edit 两份 GLB 路径")
        task = task_spec(args.verify_mesh/name/"task.json", name)
        report = score(task, args.study.parent/proof["base"], args.study.parent/proof["edit"])
        if not report["pass"]:
            raise ValueError(f"{name} 通过记录未通过复核: {report['failures']}")
        return report["sha256"]

    result = compare(args.study, verify_pass=verify_pass if args.verify_mesh else None)
    return result, result["complete"]
