"""基于 git 的任务队列：Mac 提交任务，3090 PC 上的 worker 认领、执行、回传文件。

两台机器之间没有直连网络，但都能 push 到 GitHub 上的 origin。队列放在专用的孤儿分支
`animgen-queue` 上，在本机以 git worktree 的形式检出到 `<repo>/.animgen-queue/`（已 gitignore），
不碰主分支和主工作区的 git 状态。

分支里的布局：
  jobs/<job_id>/request.json   客户端写：{"kind": "gen"|"repair", "created": ISO 时间, "payload": {...}}
  jobs/<job_id>/status.json    worker 写：{"state": "running"|"done"|"error", "error": str,
                                            "elapsed_s": float, "files": [repo 相对路径]}
  jobs/<job_id>/files/<repo 相对路径>   worker 产出的文件
job_id = <UTC yyyymmddHHMMSS>-<kind>-<6 位随机十六进制>。

公开函数：
  ensure_worktree(repo_root, remote, branch) -> Path
  submit(repo_root, kind, payload, ...) -> job_id
  wait(repo_root, job_id, timeout_s, poll_s, ...) -> status dict
  worker_loop(repo_root, handlers, poll_s, once, say, ..., files_root=None)
  make_kimodo_handlers(cfg, work_root) -> {"gen": ..., "repair": ...}

PC 上的产出不写进 PC 的仓库检出，而是写到仓库外的 work_root（默认和仓库同级的 `<仓库名>-worker-out/`，
可用 [generators.kimodo] worker_dir 改），目录布局和仓库一样（library/kimodo_runs/...）。否则 Mac 把同一批
文件提交进分支后，PC 上 git pull 会因为这些未跟踪文件同名而失败。
  worker(cfg, poll_s, once)                     `animgen worker` 调这个（PC 上，配 config/animgen.pc.toml）

git 一律用 subprocess 调用、显式 cwd，Windows（git-bash / cmd）和 macOS 都能用。提交身份沿用仓库配置；
仓库里没配身份时才用 animgen-queue 兜底（只影响队列分支的提交）。
"""

from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

DEFAULT_REMOTE = "origin"
DEFAULT_BRANCH = "animgen-queue"
WORKTREE_DIR = ".animgen-queue"
KINDS = ("gen", "repair")

# 同一进程内的多个线程共用一把锁；跨进程用 .git 里的锁文件（见 _queue_lock）
_THREAD_LOCK = threading.RLock()


# --------------------------------------------------------------------------- git 基础
class GitError(RuntimeError):
    pass


def _git(cwd: Path, *args: str, check: bool = True, input: str | None = None) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env.setdefault("GIT_TERMINAL_PROMPT", "0")  # 不要卡在凭据提示上
    # 按字节收发再自己解码：文本模式在 Windows 上会把 stdin 的 \n 改成 \r\n，mktree 等底层命令会读错
    raw = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, env=env,
                         input=input.encode("utf-8") if input is not None else None)
    r = subprocess.CompletedProcess(raw.args, raw.returncode, raw.stdout.decode("utf-8", "replace"),
                                    raw.stderr.decode("utf-8", "replace"))
    if check and r.returncode != 0:
        raise GitError(f"git {' '.join(args)} 失败（cwd={cwd}）：\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}")
    return r


def _identity_args(cwd: Path) -> list[str]:
    """仓库配置里有 user.name / user.email 就沿用；缺哪个才兜底。"""
    out = []
    if not _git(cwd, "config", "user.name", check=False).stdout.strip():
        out += ["-c", "user.name=animgen-queue"]
    if not _git(cwd, "config", "user.email", check=False).stdout.strip():
        out += ["-c", "user.email=animgen-queue@localhost"]
    return out


def _common_git_dir(repo_root: Path) -> Path:
    p = Path(_git(repo_root, "rev-parse", "--git-common-dir").stdout.strip())
    return p if p.is_absolute() else (repo_root / p).resolve()


@contextmanager
def _queue_lock(repo_root: Path, stale_s: float = 600.0):
    """进程间互斥：同一台机器上几个 animgen 进程同时提交 / 等待时，别同时动 worktree 的 index。
    锁文件放在 .git/animgen-queue.lock；超过 stale_s 秒没释放视为残留（进程被杀），直接接管。"""
    with _THREAD_LOCK:
        lock = _common_git_dir(repo_root) / "animgen-queue.lock"
        t0 = time.time()
        while True:
            try:
                fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
                break
            except FileExistsError:
                try:
                    if time.time() - lock.stat().st_mtime > stale_s:
                        lock.unlink(missing_ok=True)
                        continue
                except FileNotFoundError:
                    continue
                if time.time() - t0 > stale_s:
                    raise TimeoutError(f"等队列锁超时：{lock}（确认没有卡住的 animgen 进程后可以删掉它）")
                time.sleep(0.2)
        try:
            yield
        finally:
            lock.unlink(missing_ok=True)


# --------------------------------------------------------------------------- worktree
def _remote_has_branch(repo_root: Path, remote: str, branch: str) -> bool:
    r = _git(repo_root, "ls-remote", "--heads", remote, branch)
    return any(line.endswith(f"refs/heads/{branch}") for line in r.stdout.splitlines())


def _create_orphan_on_remote(repo_root: Path, remote: str, branch: str) -> None:
    """用底层命令造一个只含 .gitattributes 的根提交并推到远端（不依赖 git worktree --orphan，老版本 git 也能用）。
    .gitattributes 写 `* -text`：队列里的文件按字节原样存取，不做换行转换。"""
    blob = _git(repo_root, "hash-object", "-w", "--stdin", input="* -text\n").stdout.strip()
    tree = _git(repo_root, "mktree", input=f"100644 blob {blob}\t.gitattributes\n").stdout.strip()
    commit = _git(repo_root, *_identity_args(repo_root), "commit-tree", tree, "-m", "queue: init").stdout.strip()
    r = _git(repo_root, "push", remote, f"{commit}:refs/heads/{branch}", check=False)
    if r.returncode != 0 and not _remote_has_branch(repo_root, remote, branch):
        raise GitError(f"创建队列分支 {remote}/{branch} 失败：\n{r.stderr[-1500:]}")
    # 推失败但远端已有分支：别的机器抢先建好了，用它的


def _exclude_locally(repo_root: Path) -> None:
    """除了 .gitignore，再写进 .git/info/exclude：还没拉到新 .gitignore 的旧检出里也不会冒出未跟踪的 .animgen-queue/。"""
    ex = _common_git_dir(repo_root) / "info" / "exclude"
    line = f"/{WORKTREE_DIR}/"
    text = ex.read_text(encoding="utf-8") if ex.exists() else ""
    if line not in text.splitlines():
        ex.parent.mkdir(parents=True, exist_ok=True)
        ex.write_text(text + ("" if not text or text.endswith("\n") else "\n") + line + "\n", encoding="utf-8")


def ensure_worktree(repo_root: str | os.PathLike, remote: str = DEFAULT_REMOTE,
                    branch: str = DEFAULT_BRANCH) -> Path:
    """确保 <repo>/.animgen-queue/ 是队列分支的 worktree，返回它的路径。远端还没有队列分支时先创建。"""
    repo_root = Path(repo_root).resolve()
    wt = repo_root / WORKTREE_DIR
    with _queue_lock(repo_root):
        if (wt / ".git").exists() and _git(wt, "rev-parse", "--is-inside-work-tree", check=False).returncode == 0:
            return wt
        _git(repo_root, "worktree", "prune")  # 目录被删过的话，清掉残留登记
        if wt.exists() and not any(wt.iterdir()):
            wt.rmdir()
        elif wt.exists():
            raise RuntimeError(f"{wt} 已存在但不是 git worktree，请先移走")
        if not _remote_has_branch(repo_root, remote, branch):
            _create_orphan_on_remote(repo_root, remote, branch)
        _git(repo_root, "fetch", remote, f"+refs/heads/{branch}:refs/remotes/{remote}/{branch}")
        _exclude_locally(repo_root)
        # -B：本地分支已存在（比如上次的 worktree 被删了）就重置到远端
        _git(repo_root, "worktree", "add", "-B", branch, str(wt), f"{remote}/{branch}")
    return wt


def _sync(wt: Path, remote: str, branch: str) -> None:
    """拉远端：本地有没推出去的提交就 rebase 上去。不同任务写不同路径，正常不会冲突。"""
    r = _git(wt, "pull", "--rebase", "--no-edit", remote, branch, check=False)
    if r.returncode != 0:
        _git(wt, "rebase", "--abort", check=False)
        raise GitError(f"同步队列分支失败：\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}")


def _commit_push(wt: Path, paths: list[str], message: str, remote: str, branch: str, retries: int = 4) -> None:
    """提交 paths 并推送；被拒（non-fast-forward）就 pull --rebase 后重试，最多 retries 次，指数退避。"""
    _git(wt, "add", "-A", "--", *paths)
    if _git(wt, "diff", "--cached", "--quiet", check=False).returncode != 0:
        _git(wt, *_identity_args(wt), "commit", "-q", "-m", message)
    last = ""
    for i in range(retries + 1):
        r = _git(wt, "push", remote, f"HEAD:refs/heads/{branch}", check=False)
        if r.returncode == 0:
            return
        last = r.stderr
        if i == retries:
            break
        time.sleep(min(2 ** i, 15) * (0.5 + secrets.randbelow(1000) / 1000))
        _sync(wt, remote, branch)
    raise GitError(f"推送队列分支失败（重试 {retries} 次）：\n{last[-1500:]}")


# --------------------------------------------------------------------------- 客户端
def _new_job_id(kind: str) -> str:
    return f"{datetime.now(timezone.utc):%Y%m%d%H%M%S}-{kind}-{secrets.token_hex(3)}"


def _write_json(p: Path, obj: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _read_json(p: Path) -> dict | None:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def submit(repo_root: str | os.PathLike, kind: str, payload: dict[str, Any],
           remote: str = DEFAULT_REMOTE, branch: str = DEFAULT_BRANCH) -> str:
    """写 jobs/<job_id>/request.json，提交并推送，返回 job_id。"""
    if kind not in KINDS:
        raise ValueError(f"未知任务类型 {kind!r}，可选：{', '.join(KINDS)}")
    repo_root = Path(repo_root).resolve()
    wt = ensure_worktree(repo_root, remote, branch)
    job_id = _new_job_id(kind)
    with _queue_lock(repo_root):
        _sync(wt, remote, branch)
        _write_json(wt / "jobs" / job_id / "request.json",
                    {"kind": kind, "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                     "payload": payload})
        _commit_push(wt, [f"jobs/{job_id}"], f"queue: submit {job_id}", remote, branch)
    return job_id


def _safe_rel(rel: str) -> Path:
    """status.files 里的路径必须是 repo 内的相对路径（防止写到仓库外面）。"""
    p = Path(rel)
    if p.is_absolute() or p.drive or ".." in p.parts or not p.parts:
        raise RuntimeError(f"任务结果里有不安全的路径：{rel!r}")
    return p


def wait(repo_root: str | os.PathLike, job_id: str, timeout_s: float = 1800, poll_s: float = 10,
         remote: str = DEFAULT_REMOTE, branch: str = DEFAULT_BRANCH,
         say: Callable[[str], None] | None = None) -> dict:
    """轮询直到任务 done / error。done：把 files/ 拷到仓库工作区同样的相对路径，返回 status；
    error：抛 RuntimeError（带 worker 的报错）；超时：抛 TimeoutError。"""
    repo_root = Path(repo_root).resolve()
    wt = ensure_worktree(repo_root, remote, branch)
    job = wt / "jobs" / job_id
    t0 = time.time()
    last_state = None
    while True:
        with _queue_lock(repo_root):
            _sync(wt, remote, branch)
            status = _read_json(job / "status.json")
            if status and status.get("state") == "done":
                for rel in status.get("files", []):
                    src = job / "files" / _safe_rel(rel)
                    if not src.exists():
                        raise RuntimeError(f"任务 {job_id} 标了 done，但队列里缺文件 {rel}")
                    dst = repo_root / _safe_rel(rel)
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(src, dst)
                return status
        if status and status.get("state") == "error":
            raise RuntimeError(f"PC worker 执行任务 {job_id} 失败：{status.get('error', '')}")
        state = (status or {}).get("state", "queued")
        if say and state != last_state:
            say(f"[queue] {job_id}: {state}")
        last_state = state
        if time.time() - t0 > timeout_s:
            raise TimeoutError(
                f"等任务 {job_id} 超时（{timeout_s:.0f} 秒，状态：{state}）。PC 上的 worker 可能没在跑："
                f"在 3090 PC 上运行 `animgen --config config/animgen.pc.toml worker`"
                f"（PYTHONUTF8=1 PYTHONPATH=src python -m animgen --config config/animgen.pc.toml worker）")
        time.sleep(poll_s)


# --------------------------------------------------------------------------- worker
def _pending_jobs(wt: Path) -> list[str]:
    """有 request 没 status 的任务，按 job_id（UTC 时间开头）从旧到新。"""
    jobs = wt / "jobs"
    if not jobs.is_dir():
        return []
    return sorted(d.name for d in jobs.iterdir()
                  if d.is_dir() and (d / "request.json").exists() and not (d / "status.json").exists())


def _rel_to_repo(repo_root: Path, p: str | os.PathLike) -> str:
    p = Path(p)
    if not p.is_absolute():
        p = repo_root / p
    try:
        return p.resolve().relative_to(repo_root.resolve()).as_posix()
    except ValueError:
        raise RuntimeError(f"handler 返回了仓库外的文件：{p}") from None


def _run_job(repo_root: Path, wt: Path, job_id: str, handlers: dict[str, Callable[[dict], list]],
             remote: str, branch: str, say: Callable[[str], None], files_root: Path | None = None) -> dict:
    files_root = files_root or repo_root
    job = wt / "jobs" / job_id
    req = _read_json(job / "request.json") or {}
    kind = req.get("kind")
    with _queue_lock(repo_root):
        _write_json(job / "status.json", {"state": "running", "error": "", "elapsed_s": 0.0, "files": [],
                                          "started": datetime.now(timezone.utc).isoformat(timespec="seconds")})
        _commit_push(wt, [f"jobs/{job_id}"], f"queue: running {job_id}", remote, branch)
    say(f"[worker] {job_id}: running ({kind})")
    t0 = time.time()
    status: dict[str, Any]
    try:
        if kind not in handlers:
            raise ValueError(f"worker 不认识任务类型 {kind!r}（可处理：{', '.join(handlers)}）")
        files = [_rel_to_repo(files_root, f) for f in handlers[kind](req.get("payload") or {})]
        files = sorted(dict.fromkeys(files))
        status = {"state": "done", "error": "", "files": files}
    except Exception as e:  # noqa: BLE001  handler 出什么错都不能让循环退出
        status = {"state": "error", "error": f"{type(e).__name__}: {e}", "files": []}
        files = []
    status["elapsed_s"] = round(time.time() - t0, 1)
    with _queue_lock(repo_root):
        _sync(wt, remote, branch)
        out = job / "files"
        if out.exists():
            shutil.rmtree(out)
        for rel in files:
            dst = out / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(files_root / rel, dst)
        _write_json(job / "status.json", status)
        _commit_push(wt, [f"jobs/{job_id}"], f"queue: {status['state']} {job_id}", remote, branch)
    say(f"[worker] {job_id}: {status['state']} in {status['elapsed_s']}s"
        + (f" — {status['error']}" if status["error"] else f", {len(files)} files"))
    return status


def worker_loop(repo_root: str | os.PathLike, handlers: dict[str, Callable[[dict], list]], poll_s: float = 10,
                once: bool = False, say: Callable[[str], None] = print,
                remote: str = DEFAULT_REMOTE, branch: str = DEFAULT_BRANCH,
                files_root: str | os.PathLike | None = None) -> None:
    """拉队列、按从旧到新执行待办任务，回传结果。once=True 时把当前待办做完就返回。
    handler 抛错只记成该任务的 error，git 出错只打印后等下一轮，循环本身不退出。
    files_root：handler 返回的文件按它算相对路径（默认 repo_root）；PC 上传 work_root，产出不留在仓库检出里。"""
    repo_root = Path(repo_root).resolve()
    files_root = Path(files_root).resolve() if files_root else repo_root
    wt = ensure_worktree(repo_root, remote, branch)
    say(f"[worker] watching {remote}/{branch} in {wt} (kinds: {', '.join(handlers)})")
    while True:
        try:
            with _queue_lock(repo_root):
                _sync(wt, remote, branch)
                pending = _pending_jobs(wt)
            for job_id in pending:
                _run_job(repo_root, wt, job_id, handlers, remote, branch, say, files_root)
        except GitError as e:
            if once:
                raise
            say(f"[worker] git 出错，{poll_s} 秒后重试：{e}")
        if once:
            return
        time.sleep(poll_s)


# --------------------------------------------------------------------------- Kimodo handlers（PC 端）
def _committable(root: Path, recursive: bool) -> list[Path]:
    """run / 修复目录里进 git 的那类文件：*.json，跳过 kimodo*/ 原始 npz 目录和日志。"""
    files = root.rglob("*.json") if recursive else root.glob("*.json")
    out = []
    for f in files:
        parts = f.relative_to(root).parts
        if any(p.startswith("kimodo") for p in parts[:-1]):
            continue
        out.append(f)
    return sorted(out)


def default_work_root(repo_root: Path, settings: dict | None = None) -> Path:
    """PC 产出的落盘目录：[generators.kimodo] worker_dir，默认和仓库同级的 <仓库名>-worker-out/。"""
    w = (settings or {}).get("worker_dir")
    if w:
        p = Path(w).expanduser()
        return p if p.is_absolute() else (repo_root / p).resolve()
    return repo_root.resolve().parent / f"{repo_root.resolve().name}-worker-out"


def make_kimodo_handlers(cfg, work_root: Path | None = None) -> dict[str, Callable[[dict], list[Path]]]:
    """PC 端的任务处理：用 cfg 里的 [generators.kimodo] 设置建一个 mode = "wsl" 的 KimodoGenerator。
    产出写到 work_root/library/kimodo_runs/...（仓库外），返回的路径要按 work_root 算相对路径。"""
    from animgen.config import REPO_ROOT
    from animgen.datatypes import MotionSpec
    from animgen.tools.generators import KimodoGenerator

    settings = dict(cfg.generators.get("kimodo", {}))
    settings["mode"] = "wsl"
    work_root = Path(work_root or default_work_root(REPO_ROOT, settings)).resolve()
    runs = Path(settings.get("runs_dir", "library/kimodo_runs"))
    if runs.is_absolute():
        raise ValueError("worker 的 runs_dir 要写仓库相对路径，产出会放到 work_root 下的同一位置")
    settings["runs_dir"] = str(work_root / runs)
    (work_root / runs).mkdir(parents=True, exist_ok=True)
    gen = KimodoGenerator(settings)

    def handle_gen(payload: dict) -> list[Path]:
        spec = MotionSpec.from_dict(payload["spec"])
        seed, n = int(payload.get("seed", 0)), int(payload.get("n", 1))
        from animgen.tools.timeline import validate_spec

        errs = validate_spec(spec)
        if errs:
            raise ValueError("kimodo spec 有问题：" + "；".join(errs))
        d = gen.run_dir(spec, seed)
        if len(list(d.glob("sample_*.json"))) < n:  # 已有足够样本就不重跑（和 generate 的逻辑一致）
            gen._gen_wsl(spec, d, seed, n)
        files = _committable(d, recursive=False)
        if not any(f.name.startswith("sample_") for f in files):
            raise RuntimeError(f"Kimodo 跑完了，但 {d} 里没有 sample_*.json")
        return files

    def handle_repair(payload: dict) -> list[Path]:
        run = Path(payload["run"])
        if run.is_absolute() or ".." in run.parts:
            raise ValueError(f"run 要是仓库内的相对路径：{payload['run']}")
        run_dir = work_root / run
        sample = payload["sample"]
        if not (run_dir / f"{sample}.json").exists() and (gen.repo / run / f"{sample}.json").exists():
            # run 是改目录之前生成、已经进了 git 的：把它顶层的 json 复制到 work_root 再修
            run_dir.mkdir(parents=True, exist_ok=True)
            for f in (gen.repo / run).glob("*.json"):
                shutil.copyfile(f, run_dir / f.name)
        a, b = (int(x) for x in payload["frames"])
        prompt = payload.get("prompt") or None
        if not (run_dir / f"{sample}.json").exists():
            raise FileNotFoundError(f"PC 上没有 {run.as_posix()}/{sample}.json（这个 run 不是在这台 PC 上生成的？）")
        out = run_dir / f"repair_{sample}_{a}_{b}"
        force = bool(payload.get("force") or settings.get("repair_force"))
        if force or gen._read_repair_meta(out, prompt) is None:
            gen._repair_wsl(run_dir, sample, a, b, prompt)
            if gen._read_repair_meta(out, prompt) is None:
                raise RuntimeError(f"kimodo_repair.py 跑完了，但 {out} 里没有结果")
        return _committable(out, recursive=True)

    return {"gen": handle_gen, "repair": handle_repair}


def worker(cfg, poll_s: float = 10, once: bool = False) -> None:
    """`animgen worker` 的入口：在 PC 上跑（config/animgen.pc.toml），处理 Mac 提交的 Kimodo 任务。"""
    from animgen.config import REPO_ROOT

    k = cfg.generators.get("kimodo", {})
    work_root = default_work_root(REPO_ROOT, k)
    print(f"[worker] 产出写到 {work_root}（仓库外，避免挡住 git pull）", flush=True)
    worker_loop(REPO_ROOT, make_kimodo_handlers(cfg, work_root), poll_s=poll_s, once=once,
                remote=k.get("queue_remote", DEFAULT_REMOTE), branch=k.get("queue_branch", DEFAULT_BRANCH),
                files_root=work_root)
