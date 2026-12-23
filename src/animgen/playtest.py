"""本地 Studio 按键试玩器。启动前锁定具体场景和构建，仅停止自己启动的 Play。"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import time
from contextlib import contextmanager
from pathlib import Path

from animgen.play_report import render
from animgen.tools.studio import MCPStudio


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def validate_build(out: Path, filename: str):
    info = json.loads((out/"build.json").read_text())
    require(info["file"] == filename and re.fullmatch("[0-9a-f]{16}", info["build"]), "场景身份不匹配")
    require(hashlib.sha256((out/filename).read_bytes()).hexdigest() == info["sha256"], "本地 place 已变化，请重新构建")
    return info


def guard(m, info):
    studios = json.loads(m.call_text("list_roblox_studios", {}, with_studio=False))["studios"]
    target = next(s for s in studios if s["id"] == m.studio_id)
    require(target.get("mode") == "Edit" and target.get("file") == info["file"]
            and target.get("persistedToCloud") is False, "仅允许指定的本地空场景，且必须处于 Edit")
    code = f"""return tostring(game.PlaceId == 0 and game:GetService("RunService"):IsStudio()
        and game.ReplicatedStorage:FindFirstChild("Build_{info['build']}") ~= nil
        and workspace:FindFirstChild("Baseplate") ~= nil and workspace:FindFirstChild("Arrival") ~= nil)"""
    require(m.luau(code).strip() == "true", "打开的版本与构建不符，或不是本地测试场景")


class Playback:
    def __init__(self, m, folder, info):
        self.m, self.folder = m, folder
        self.start = time.monotonic()
        self.log = {"build": info["build"], "pass": False, "inputs": [], "steps": []}

    def now(self):
        return round(time.monotonic()-self.start, 3)

    def press(self, key, ms=0):
        actions = ([{"action": "keyDown", "key_code": key}, {"action": "wait", "wait_time_ms": ms},
                    {"action": "keyUp", "key_code": key}] if ms else [{"action": "keyPress", "key_code": key}])
        self.log["inputs"].append({"t": self.now(), "key": key, "hold_ms": ms})
        self.m.call("user_keyboard_input", {"datamodel_type": "Client", "actions": actions})

    def read(self):
        return json.loads(self.m.luau(self.probe, "Client"))

    def wait(self, label, condition, timeout=6):
        end = time.monotonic()+timeout
        while True:
            row = self.read()
            if condition(row):
                return row
            if time.monotonic() > end:
                self.log["last"] = row
                raise RuntimeError(f"{label} 等待超时 {row}")
            time.sleep(.06)

    def shot(self, label):
        row = self.read()
        path = self.folder / (label+".png")
        self.log["steps"].append({"name": label, "t": self.now(), "state": row, "image": path.name})
        self.m.screenshot(path, label, datamodel="Client")
        print(label, row.get("Phase"), row.get("PlayerHP"), row.get("EnemyHP"), flush=True)
        return row

    @contextmanager
    def record(self, enabled):
        if not enabled:
            yield
            return
        self.m.call("video_capture", {"datamodel_type": "Client", "is_start": True})
        try:
            yield
        finally:
            result = json.loads(self.m.call_text("video_capture", {"datamodel_type": "Client", "is_start": False}))
            self.log["recording"] = result
            for key, value in result.get("artifacts", {}).items():
                if isinstance(value, str) and Path(value).is_file() and key in ("video", "manifest", "frame_times"):
                    src = Path(value)
                    shutil.copyfile(src, self.folder/("play"+src.suffix if key == "video" else key+src.suffix))


@contextmanager
def session(out: Path, filename: str, probe: str):
    info = validate_build(out, filename)
    folder = out/"play"/(time.strftime("%Y%m%d-%H%M%S")+"-"+info["build"])
    folder.mkdir(parents=True)
    m = MCPStudio({"studio_name": filename, "allowed_place_ids": []}).mcp
    p = Playback(m, folder, info)
    p.probe = probe
    started = False
    try:
        guard(m, info)
        m.call("start_stop_play", {"is_start": True})
        started = True
        yield p
    except Exception as exc:
        p.log["error"] = str(exc)
        if started:
            try:
                p.shot("failure")
            except Exception as diag:
                p.log["diagnostic"] = str(diag)
        raise
    finally:
        try:
            if started:
                m.call("start_stop_play", {"is_start": False})
                p.log["pass"] = "error" not in p.log
        except Exception as exc:
            p.log["stop_error"] = str(exc)
            raise
        finally:
            m.close()
            (folder/"play.json").write_text(json.dumps(p.log, ensure_ascii=False, indent=2))
            render(folder, p.log)
            print(folder/"index.html", flush=True)
