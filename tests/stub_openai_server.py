"""Tiny OpenAI-compatible stub server (stdlib only) for exercising the agent runner.

In-process:   server = StubServer(script="submit", port=0); server.start(); server.base_url
Standalone:   python tests/stub_openai_server.py --port 8899 --script slow

Scripts:
  submit  turn 1 validate, turn 2 submit design.yaml, turn 3 plain text
  slow    every reply waits `delay` s (streaming reasoning chunks), then calls list_files; never submits
  hang    never responds to chat completions
  fly     like submit, but flies three test flights (calm, light_breeze, gusty) before submitting;
          every reply waits `delay` s first so a live UI has something to watch
"""

from __future__ import annotations

import argparse
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

MODEL_ID = "stub/glider-stub"


def _tool_call(name: str, args: dict[str, Any], idx: int) -> dict[str, Any]:
    return {"id": f"call_stub_{idx}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


class StubServer:
    def __init__(self, script: str = "submit", port: int = 0, delay: float = 3.0, host: str = "127.0.0.1") -> None:
        if script not in ("submit", "slow", "hang", "fly"):
            raise ValueError(f"unknown script {script!r}")
        self.script = script
        self.delay = delay
        self._shutdown = threading.Event()
        stub = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args: Any) -> None:  # silence
                pass

            def _json(self, code: int, obj: Any) -> None:
                body = json.dumps(obj).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:
                if self.path.rstrip("/").endswith("/models"):
                    self._json(200, {"object": "list", "data": [{"id": MODEL_ID, "object": "model", "loaded": True}]})
                else:
                    self._json(404, {"error": "not found"})

            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                try:
                    req = json.loads(self.rfile.read(length) or b"{}")
                except json.JSONDecodeError:
                    self._json(400, {"error": "bad json"})
                    return
                if not self.path.rstrip("/").endswith("/chat/completions"):
                    self._json(404, {"error": "not found"})
                    return
                try:
                    stub._chat(self, req)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                    pass

        self._httpd = ThreadingHTTPServer((host, port), Handler)
        self._httpd.daemon_threads = True
        self._thread: threading.Thread | None = None

    @property
    def port(self) -> int:
        return int(self._httpd.server_address[1])

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/v1"

    def start(self) -> "StubServer":
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        self._shutdown.set()
        self._httpd.shutdown()
        self._httpd.server_close()

    def __enter__(self) -> "StubServer":
        return self.start()

    def __exit__(self, *exc: Any) -> None:
        self.stop()

    # ------------------------------------------------------------------
    def _sleep(self, seconds: float, on_tick: Any = None) -> None:
        end = time.monotonic() + seconds
        while not self._shutdown.is_set() and time.monotonic() < end:
            if on_tick is not None:
                on_tick()
            self._shutdown.wait(min(0.3, max(0.0, end - time.monotonic())))

    def _reply_for(self, req: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
        turn = sum(1 for m in req.get("messages", []) if m.get("role") == "assistant") + 1
        if self.script == "submit":
            if turn == 1:
                return "", [_tool_call("run_soarsim", {"command": "validate", "args": ["design.yaml"]}, turn)]
            if turn == 2:
                return "", [_tool_call("run_soarsim", {"command": "submit", "args": ["design.yaml"]}, turn)]
            return "Design submitted.", []
        if self.script == "fly":
            winds = ["calm", "light_breeze", "gusty"]
            if turn == 1:
                return "", [_tool_call("run_soarsim", {"command": "validate", "args": ["design.yaml"]}, turn)]
            if 2 <= turn <= 1 + len(winds):
                n = turn - 1
                args = ["design.yaml", "--wind", winds[n - 1], "--out", f"runs/run_{n:02d}"]
                return "", [_tool_call("run_soarsim", {"command": "fly", "args": args}, turn)]
            if turn == 2 + len(winds):
                return "", [_tool_call("run_soarsim", {"command": "submit", "args": ["design.yaml"]}, turn)]
            return "Design submitted.", []
        return "", [_tool_call("list_files", {"path": "."}, turn)]

    def _chat(self, h: BaseHTTPRequestHandler, req: dict[str, Any]) -> None:
        stream = bool(req.get("stream"))
        if self.script == "hang":
            self._shutdown.wait()
            return

        def sse(delta: dict[str, Any], finish: str | None = None) -> None:
            chunk = {
                "id": "chatcmpl-stub",
                "object": "chat.completion.chunk",
                "model": MODEL_ID,
                "choices": [{"index": 0, "delta": delta, "finish_reason": finish}],
            }
            h.wfile.write(b"data: " + json.dumps(chunk).encode("utf-8") + b"\n\n")
            h.wfile.flush()

        if stream:
            h.send_response(200)
            h.send_header("Content-Type", "text/event-stream")
            h.send_header("Cache-Control", "no-cache")
            h.send_header("Connection", "close")
            h.end_headers()
            h.close_connection = True
            if self.script in ("slow", "fly"):
                self._sleep(self.delay, lambda: sse({"reasoning_content": "thinking... "}))
            content, tool_calls = self._reply_for(req)
            if content:
                for i in range(0, len(content), 8):
                    sse({"content": content[i : i + 8]})
            for i, tc in enumerate(tool_calls):
                sse({"tool_calls": [{"index": i, **tc}]})
            sse({}, "tool_calls" if tool_calls else "stop")
            h.wfile.write(b"data: [DONE]\n\n")
            h.wfile.flush()
            return

        if self.script in ("slow", "fly"):
            self._sleep(self.delay)
        content, tool_calls = self._reply_for(req)
        message: dict[str, Any] = {"role": "assistant", "content": content}
        if tool_calls:
            message["tool_calls"] = tool_calls
        h._json(
            200,
            {
                "id": "chatcmpl-stub",
                "object": "chat.completion",
                "model": MODEL_ID,
                "choices": [{"index": 0, "message": message, "finish_reason": "tool_calls" if tool_calls else "stop"}],
            },
        )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8899)
    ap.add_argument("--script", choices=["submit", "slow", "hang", "fly"], default="submit")
    ap.add_argument("--delay", type=float, default=3.0)
    args = ap.parse_args()
    server = StubServer(script=args.script, port=args.port, delay=args.delay).start()
    print(f"Stub OpenAI server ({args.script}) at {server.base_url}", flush=True)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        server.stop()


if __name__ == "__main__":
    main()
