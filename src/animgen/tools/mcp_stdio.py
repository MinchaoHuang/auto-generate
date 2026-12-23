"""最小的 stdio MCP 客户端，直接连 Roblox Studio 自带的 StudioMCP。

不依赖 mcp SDK。Studio 的 quick-connect 只写 Claude Desktop 的配置，主循环直接起这个进程。
2026-12-17 实测（Studio 0.751 / StudioMCP 1.0.0）：进程起来后要等几秒 list_roblox_studios 才有结果；
每个工具调用都要带 studio_id。
"""

from __future__ import annotations

import base64
import json
import queue
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

STUDIO_MCP = "/Applications/RobloxStudio.app/Contents/MacOS/StudioMCP"


class MCPError(RuntimeError):
    pass


class StudioMCPClient:
    def __init__(self, binary: str = STUDIO_MCP, studio_name: str | None = None, connect_timeout: float = 20):
        self.p = subprocess.Popen([binary], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, text=True, bufsize=1)
        self._q: queue.Queue[str] = queue.Queue()
        threading.Thread(target=self._pump, daemon=True).start()
        self._id = 0
        self._rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                 "clientInfo": {"name": "animgen", "version": "0.0.1"}}, 20)
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.studio_id = self._pick_studio(studio_name, connect_timeout)

    def _pump(self) -> None:
        assert self.p.stdout
        for line in self.p.stdout:
            self._q.put(line)

    def _send(self, msg: dict[str, Any]) -> None:
        assert self.p.stdin
        self.p.stdin.write(json.dumps(msg) + "\n")
        self.p.stdin.flush()

    def _rpc(self, method: str, params: dict[str, Any], timeout: float) -> dict[str, Any]:
        self._id += 1
        i = self._id
        self._send({"jsonrpc": "2.0", "id": i, "method": method, "params": params})
        end = time.time() + timeout
        while time.time() < end:
            try:
                line = self._q.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                m = json.loads(line)
            except json.JSONDecodeError:
                continue
            if m.get("id") == i:
                if "error" in m:
                    raise MCPError(f"{method}: {m['error']}")
                return m["result"]
        raise MCPError(f"{method}: 超时 {timeout}s")

    def _pick_studio(self, name: str | None, timeout: float) -> str:
        end = time.time() + timeout
        while True:
            studios = json.loads(self.call_text("list_roblox_studios", {}, with_studio=False))["studios"]
            # 关闭测试 place 后首页仍会在列表里，不参与场景选取。
            studios = [s for s in studios if s.get("mode") != "Unavailable" or s.get("name")]
            if name:
                studios = [s for s in studios if name in (s.get("name") or "")]
            if studios:
                if len(studios) > 1:
                    raise MCPError(f"开着多个 Studio，请在配置 [studio].studio_name 里指定：{[s['name'] for s in studios]}")
                return studios[0]["id"]
            if time.time() > end:
                raise MCPError("没有连上的 Studio：确认 Studio 开着，且 Assistant 设置里打开了 Enable Studio as MCP server")
            time.sleep(1)

    # ------------------------------------------------------------------
    def call(self, tool: str, args: dict[str, Any], timeout: float = 120, with_studio: bool = True) -> list[dict[str, Any]]:
        if with_studio:
            args = {"studio_id": self.studio_id, **args}
        res = self._rpc("tools/call", {"name": tool, "arguments": args}, timeout)
        if res.get("isError"):
            raise MCPError(f"{tool}: {self._text(res['content'])}")
        return res.get("content", [])

    @staticmethod
    def _text(content: list[dict[str, Any]]) -> str:
        return "\n".join(c.get("text", "") for c in content if c.get("type") == "text")

    def call_text(self, tool: str, args: dict[str, Any], timeout: float = 120, with_studio: bool = True) -> str:
        return self._text(self.call(tool, args, timeout, with_studio))

    def luau(self, code: str, datamodel: str = "Edit", timeout: float = 120) -> str:
        return self.call_text("execute_luau", {"code": code, "datamodel_type": datamodel}, timeout)

    def screenshot(self, out: Path, capture_id: str, camera: list[float] | None = None,
                   look_at: list[float] | None = None, *, datamodel: str = "Edit") -> Path:
        args: dict[str, Any] = {"datamodel_type": datamodel, "capture_id": capture_id}
        if camera and look_at:
            args |= {"camera_position": camera, "look_at_position": look_at}
        for c in self.call("screen_capture", args, 60):
            if c.get("type") == "image":
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(base64.b64decode(c["data"]))
                return out
        raise MCPError("screen_capture 没有返回图片")

    def close(self) -> None:
        self.p.terminate()
