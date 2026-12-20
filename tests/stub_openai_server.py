"""Tiny OpenAI-compatible stub server (stdlib only) for exercising the agent runner.

In-process:   server = StubServer(script="submit", port=0); server.start(); server.base_url
Standalone:   python tests/stub_openai_server.py --port 8899 --script slow

Scripts:
  submit  turn 1 validate, turn 2 submit design.yaml, turn 3 plain text
  slow    every reply waits `delay` s (streaming reasoning chunks), then calls list_files; never submits
  hang    never responds to chat completions
  fly     like submit, but flies three test flights (calm, light_breeze, gusty) before submitting;
          every reply waits `delay` s first so a live UI has something to watch
  python  turn 1 run_python (reads design.yaml with numpy and yaml, writes sandbox_check.txt in the
          workspace), then like submit: proves the analysis sandbox can see and write the workspace

Token usage (`usage=`): "openai" (default) sends it on a final chunk with no choices when the
request asks with `stream_options.include_usage`, "deepseek" puts it on the last choice chunk
whether asked or not, "none" never reports it. Turn n reports 1000*n prompt tokens, of which
500*(n-1) were cached, and 100 completion tokens (`usage_for`). `report_cost=True` adds an
OpenRouter-style `usage.cost`; `reject_stream_options=True` answers a request that carries
`stream_options` with HTTP 400, like a server that does not know the field.

`studio=True` (or --studio) also answers the parts of Unsloth Studio's API that model configs use:
POST /v1/load (recorded in `.loads`), saved per-model settings, chat presets, the VRAM budget,
status and the llama-server flag catalog. Chat request bodies (minus messages) are kept in `.chats`.
"""

from __future__ import annotations

import argparse
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

MODEL_ID = "stub/glider-stub"

# What a Studio stub has "saved": one per-model launch setting row and one chat preset.
STUDIO_OVERRIDES = {
    f"{MODEL_ID}:Q4_0": {
        "custom_context_length": 32768, "kv_cache_dtype": "q8_0", "n_parallel": 1,
        "llama_extra_args": ["--flash-attn", "on", "--port", "9999"],
    },
    "other/model-GGUF:Q8_0": {"custom_context_length": 16384, "speculative_type": "mtp", "spec_draft_n_max": 2},
}
STUDIO_PRESETS = [
    {
        "name": "Stub 48K",
        "params": {"temperature": 1.0, "topP": 0.95, "topK": 20.0, "minP": 0.0, "maxTokens": 8192.0, "seed": None},
        "loadConfig": {"customContextLength": 49152, "maxSeqLength": 49152.0, "kvCacheDtype": "q4_0", "nParallel": 1, "disableVision": False},
    }
]


def _tool_call(name: str, args: dict[str, Any], idx: int) -> dict[str, Any]:
    return {"id": f"call_stub_{idx}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


SCRIPTS = ("submit", "slow", "hang", "fly", "python")

# Run by the `python` script's run_python call: fails unless the sandbox has numpy and yaml and the
# workspace mounted read-write.
SANDBOX_CHECK_CODE = """import numpy, yaml
with open("design.yaml") as f:
    design = yaml.safe_load(f)
with open("sandbox_check.txt", "w") as f:
    f.write("ok %d keys\\n" % len(design))
print("sandbox ok:", numpy.__version__, sorted(design)[:3])
"""


class StubServer:
    def __init__(
        self,
        script: str = "submit",
        port: int = 0,
        delay: float = 3.0,
        host: str = "127.0.0.1",
        studio: bool = False,
        usage: str = "openai",
        report_cost: bool = False,
        reject_stream_options: bool = False,
    ) -> None:
        if script not in SCRIPTS:
            raise ValueError(f"unknown script {script!r}")
        if usage not in ("openai", "deepseek", "none"):
            raise ValueError(f"unknown usage style {usage!r}")
        self.usage = usage
        self.report_cost = report_cost
        self.reject_stream_options = reject_stream_options
        self.script = script
        self.delay = delay
        self.studio = studio
        self.loads: list[dict[str, Any]] = []
        self.chats: list[dict[str, Any]] = []
        self.vram_fraction = 0.9
        self.load_error: tuple[int, Any] | None = None  # (status, detail) to refuse loads with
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
                path = self.path.split("?", 1)[0].rstrip("/")
                if path.endswith("/models"):
                    entry = {"id": MODEL_ID, "object": "model", "loaded": True}
                    if stub.studio:
                        entry["quant"] = "Q4_0"
                    self._json(200, {"object": "list", "data": [entry]})
                elif stub.studio and path == "/api/settings/openai-auto-switch/overrides":
                    key = f"{MODEL_ID}:Q4_0" if f"model_id={MODEL_ID.replace('/', '%2F')}" in self.path else None
                    self._json(200, {"overrides": STUDIO_OVERRIDES, "resolved_key": key, "resolved": STUDIO_OVERRIDES.get(key)})
                elif stub.studio and path == "/api/chat/settings":
                    self._json(200, {"settings": {"customPresets": STUDIO_PRESETS}})
                elif stub.studio and path == "/api/settings/vram-budget":
                    self._json(200, {"fraction": stub.vram_fraction, "default_fraction": 0.97, "min_fraction": 0.1, "max_fraction": 1.0})
                elif stub.studio and path == "/v1/llama-flags":
                    self._json(200, {"flags": {}, "managed": ["--port", "--host", "-m"], "switch_flags": []})
                elif stub.studio and path == "/v1/status":
                    last = stub.loads[-1] if stub.loads else {}
                    self._json(200, {
                        "active_model": MODEL_ID, "context_length": last.get("max_seq_length") or 131072,
                        "native_context_length": 131072, "max_context_length": 131072,
                    })
                else:
                    self._json(404, {"error": "not found"})

            def do_PUT(self) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                req = json.loads(self.rfile.read(length) or b"{}")
                if stub.studio and self.path.rstrip("/") == "/api/settings/vram-budget":
                    stub.vram_fraction = float(req["fraction"])
                    self._json(200, {"fraction": stub.vram_fraction, "default_fraction": 0.97})
                else:
                    self._json(404, {"error": "not found"})

            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                try:
                    req = json.loads(self.rfile.read(length) or b"{}")
                except json.JSONDecodeError:
                    self._json(400, {"error": "bad json"})
                    return
                if stub.studio and self.path.rstrip("/") == "/v1/load":
                    stub.loads.append(req)
                    if stub.load_error is not None:
                        self._json(stub.load_error[0], {"detail": stub.load_error[1]})
                        return
                    self._json(200, {
                        "status": "loaded", "model": req.get("model_path"), "display_name": "stub",
                        "context_length": req.get("max_seq_length") or 131072, "inference": {},
                    })
                    return
                if not self.path.rstrip("/").endswith("/chat/completions"):
                    self._json(404, {"error": "not found"})
                    return
                stub.chats.append({k: v for k, v in req.items() if k not in ("messages", "tools")})
                if stub.reject_stream_options and "stream_options" in req:
                    self._json(400, {"error": {"message": "Unrecognized request argument supplied: stream_options"}})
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
        if self.script == "python":
            if turn == 1:
                return "", [_tool_call("run_python", {"code": SANDBOX_CHECK_CODE}, turn)]
            if turn == 2:
                return "", [_tool_call("run_soarsim", {"command": "submit", "args": ["design.yaml"]}, turn)]
            return "Design submitted.", []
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

    def usage_for(self, turn: int) -> dict[str, Any]:
        u: dict[str, Any] = {
            "prompt_tokens": 1000 * turn,
            "completion_tokens": 100,
            "total_tokens": 1000 * turn + 100,
            "prompt_tokens_details": {"cached_tokens": 500 * (turn - 1)},
        }
        if self.report_cost:
            u["cost"] = round(0.001 * turn, 6)
        return u

    def _chat(self, h: BaseHTTPRequestHandler, req: dict[str, Any]) -> None:
        stream = bool(req.get("stream"))
        turn = sum(1 for m in req.get("messages", []) if m.get("role") == "assistant") + 1
        if self.script == "hang":
            self._shutdown.wait()
            return

        def sse(delta: dict[str, Any] | None, finish: str | None = None, usage: dict[str, Any] | None = None) -> None:
            chunk: dict[str, Any] = {
                "id": "chatcmpl-stub",
                "object": "chat.completion.chunk",
                "model": MODEL_ID,
                "choices": [] if delta is None else [{"index": 0, "delta": delta, "finish_reason": finish}],
            }
            if usage is not None:
                chunk["usage"] = usage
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
            asked = bool((req.get("stream_options") or {}).get("include_usage"))
            last_usage = self.usage_for(turn) if self.usage == "deepseek" else None
            sse({}, "tool_calls" if tool_calls else "stop", last_usage)
            if self.usage == "openai" and asked:
                sse(None, usage=self.usage_for(turn))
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
                **({"usage": self.usage_for(turn)} if self.usage != "none" else {}),
            },
        )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8899)
    ap.add_argument("--script", choices=SCRIPTS, default="submit")
    ap.add_argument("--host", default="127.0.0.1", help="Bind address (0.0.0.0 to be reachable from containers).")
    ap.add_argument("--delay", type=float, default=3.0)
    ap.add_argument("--studio", action="store_true", help="Also answer Unsloth Studio's load and settings API.")
    args = ap.parse_args()
    server = StubServer(script=args.script, port=args.port, delay=args.delay, host=args.host, studio=args.studio).start()
    print(f"Stub OpenAI server ({args.script}) at {server.base_url}", flush=True)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        server.stop()


if __name__ == "__main__":
    main()
