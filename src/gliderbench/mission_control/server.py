"""HTTP routing, mutation guard, SSE stream and static file serving for Mission Control."""

from __future__ import annotations

import ipaddress
import json
import mimetypes
import os
import socket
import threading
import time
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from gliderbench.config import BENCHMARK_VERSION

from .classes import build_classes
from .compare import build_compare
from .endpoints import ApiError, EndpointStore, list_models
from .gliders import build_gliders
from .held_out import HeldOutReplayError, load_held_out_replay
from .launcher import CommandFactory, RunLauncher
from .presets import PresetStore, model_settings_catalog
from .runs import (
    _load_flight_replay_payload,
    build_design,
    build_flights_part,
    build_meta,
    build_paths,
    build_run_state,
    design_fingerprint,
    flights_fingerprint,
    read_messages,
    resolve_run_dir,
    transcript_fingerprint,
)
from .tracks import build_tracks

STATIC_DIR = Path(__file__).resolve().parent / "static"
# Editable checkouts serve brochure edits immediately. Wheels and images bundle the
# same public assets with the UI and have no checkout-relative landing directory.
_SOURCE = STATIC_DIR.parents[3]
LANDING_DIR = _SOURCE / "landing" if (_SOURCE / "frontend" / "vite.config.ts").is_file() else STATIC_DIR / "brochure"
MAX_BODY = 1_000_000
LOCAL_HOSTS = {"localhost", "127.0.0.1", "[::1]"}
WILDCARD_HOSTS = {"", "0.0.0.0", "::", "[::]"}

_CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".ico": "image/x-icon",
    ".map": "application/json; charset=utf-8",
    ".json": "application/json; charset=utf-8",
}

# The UI is built from frontend/ into STATIC_DIR (never committed); without it `/` explains how.
_NOT_BUILT_PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Mission Control's UI is not built</title>
<style>body{font:16px/1.5 system-ui,sans-serif;max-width:40rem;margin:4rem auto;padding:0 1rem}
pre{background:#eee;color:#111;padding:.75rem 1rem;border-radius:6px}</style></head>
<body><h1>Mission Control's UI is not built</h1>
<p>The server is running and the API works, but the web interface has not been built yet.
From the repository root (Node 24 required), run:</p>
<pre>cd frontend
npm ci
npm run build</pre>
<p>Then reload this page. Docker images already include the built UI.</p>
</body></html>
"""

_IMMUTABLE = "public, max-age=31536000, immutable"


def _split_host(value: str) -> str:
    value = value.strip().lower()
    if value.startswith("["):
        end = value.find("]")
        return value[: end + 1] if end != -1 else value
    return value.rsplit(":", 1)[0] if ":" in value else value


def _is_ip_literal(host: str) -> bool:
    try:
        ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return False
    return True


def _local_host_names() -> set[str]:
    """Hostnames and IP addresses of this machine that a LAN client may put in Host."""
    names: set[str] = set()
    candidates: set[str] = set()
    try:
        hostname = socket.gethostname()
        candidates.update({hostname, socket.getfqdn()})
        candidates.update(socket.gethostbyname_ex(hostname)[2])
    except OSError:
        pass
    for name in candidates:
        name = name.strip().lower()
        if not name:
            continue
        names.add(name)
        if ":" in name:
            names.add(f"[{name}]")
    return names


def _public_origins() -> tuple[set[str], set[str]]:
    """Origins and Host values allowed by GLIDERBENCH_PUBLIC_URL (comma separated).

    A Cloudflare Tunnel (or another reverse proxy) forwards the public Host and sends the
    public Origin with browser requests. Without these, Mission Control's DNS-rebinding guard
    rejects both with 403.
    """
    origins: set[str] = set()
    hosts: set[str] = set()
    for raw in os.environ.get("GLIDERBENCH_PUBLIC_URL", "").split(","):
        raw = raw.strip()
        if not raw:
            continue
        try:
            parts = urllib.parse.urlsplit(raw)
            port = parts.port
        except ValueError:
            raise ValueError(f"GLIDERBENCH_PUBLIC_URL has an invalid URL or port: {raw!r}") from None
        scheme = parts.scheme.lower()
        hostname = (parts.hostname or "").lower()
        if scheme not in {"http", "https"} or not hostname:
            raise ValueError(f"GLIDERBENCH_PUBLIC_URL must include an http:// or https:// origin: {raw!r}")
        if parts.username is not None or parts.password is not None or parts.path not in {"", "/"} or parts.query or parts.fragment:
            raise ValueError(f"GLIDERBENCH_PUBLIC_URL must be an origin without credentials, path, query or fragment: {raw!r}")
        host = f"[{hostname}]" if ":" in hostname else hostname
        if port is not None and port != (443 if scheme == "https" else 80):
            host = f"{host}:{port}"
        hosts.add(host)
        origins.add(f"{scheme}://{host}")
    return origins, hosts


class MissionControlServer(ThreadingHTTPServer):
    daemon_threads = True
    launcher: RunLauncher
    endpoint_store: EndpointStore

    def server_close(self) -> None:
        launcher = getattr(self, "launcher", None)
        if launcher is not None:
            launcher.shutdown()
        super().server_close()


def _make_handler(
    runs_dir: Path, launcher: RunLauncher, store: EndpointStore, bound_host: str, presets: PresetStore
) -> type[BaseHTTPRequestHandler]:
    wildcard = bound_host in WILDCARD_HOSTS
    public_origins, public_hosts = _public_origins()
    allowed_hosts = set(LOCAL_HOSTS) | _local_host_names() | public_hosts
    if not wildcard:
        allowed_hosts.add(_split_host(bound_host if ":" not in bound_host else f"[{bound_host}]"))

    class MissionControlHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:
            return

        # -- responses ------------------------------------------------------

        def _send_bytes(self, body: bytes, content_type: str, status: int = 200, close: bool = False,
                        cache_control: str = "no-store") -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache_control)
            if close:
                self.send_header("Connection", "close")
                self.close_connection = True
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _send_json(self, obj: Any, status: int = 200, close: bool = False) -> None:
            body = json.dumps(obj, separators=(",", ":")).encode("utf-8")
            self._send_bytes(body, "application/json; charset=utf-8", status=status, close=close)

        def _error(self, status: int, message: str, close: bool = False) -> None:
            self._send_json({"error": message}, status=status, close=close)

        # -- guard ----------------------------------------------------------

        def _guard(self, need_json: bool) -> bool:
            host_header = self.headers.get("Host", "")
            host = _split_host(host_header)
            # A wildcard bind is reachable by the machine's LAN IPs (and through Docker port
            # forwarding), whose Host is an IP literal. Hostnames stay restricted so a DNS
            # rebinding page cannot reach the server under its own origin.
            if host not in allowed_hosts and not (wildcard and _is_ip_literal(host)):
                self._error(403, "Forbidden host", close=True)
                return False
            origin = self.headers.get("Origin")
            if origin is not None:
                origin = origin.strip().lower()
                # Direct Mission Control access speaks plain HTTP; a public hostname is only
                # trusted with the scheme configured in GLIDERBENCH_PUBLIC_URL.
                same_origin = f"http://{host_header.strip().lower()}"
                if origin not in public_origins and (host in public_hosts or origin != same_origin):
                    self._error(403, "Forbidden origin", close=True)
                    return False
            if need_json:
                ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                if ctype != "application/json":
                    self._error(415, "Content-Type must be application/json", close=True)
                    return False
            return True

        def _read_body(self) -> Any:
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                raise ApiError(400, "Invalid Content-Length") from None
            if length < 0 or length > MAX_BODY:
                raise ApiError(400, "Body too large")
            raw = self.rfile.read(length) if length else b""
            if not raw.strip():
                return {}
            try:
                return json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                raise ApiError(400, "Body is not valid JSON") from None

        # -- verbs ----------------------------------------------------------

        def do_POST(self) -> None:
            if not self._guard(need_json=True):
                # The error and Connection: close are already on the wire. A client
                # can send the body separately from the headers. Closing with that
                # write pending can reset the connection on Windows and lose the
                # response. Discard one bounded read without parsing the body.
                try:
                    length = int(self.headers.get("Content-Length") or 0)
                    if 0 < length <= MAX_BODY:
                        self.connection.settimeout(0.25)
                        self.rfile.read1(length)
                except (ValueError, OSError):
                    pass
                return
            try:
                self._route_post(urllib.parse.urlparse(self.path).path)
            except ApiError as exc:
                self._error(exc.status, exc.message)
            except Exception as exc:  # noqa: BLE001
                self._error(500, f"{type(exc).__name__}: {exc}")

        def do_DELETE(self) -> None:
            if not self._guard(need_json=False):
                return
            try:
                parts = [urllib.parse.unquote(p) for p in urllib.parse.urlparse(self.path).path.strip("/").split("/")]
                if len(parts) == 3 and parts[:2] == ["api", "endpoints"]:
                    if store.delete(parts[2]):
                        self._send_json({"deleted": parts[2]})
                    else:
                        self._error(404, f"Endpoint '{parts[2]}' not found")
                    return
                if len(parts) == 3 and parts[:2] == ["api", "model-presets"]:
                    if presets.delete(parts[2]):
                        self._send_json({"deleted": parts[2]})
                    else:
                        self._error(404, f"Preset '{parts[2]}' not found")
                    return
                self._error(404, "Not found")
            except ApiError as exc:
                self._error(exc.status, exc.message)
            except Exception as exc:  # noqa: BLE001
                self._error(500, f"{type(exc).__name__}: {exc}")

        def _route_post(self, path: str) -> None:
            parts = [urllib.parse.unquote(p) for p in path.strip("/").split("/")]
            if parts == ["api", "runs"]:
                body = self._read_body()
                self._send_json({"run_ids": launcher.create_runs(body)}, status=201)
                return
            if parts == ["api", "runs", "unqueue"]:
                self._send_json(launcher.unqueue_runs(self._read_body()))
                return
            if parts == ["api", "runs", "delete"]:
                self._send_json(launcher.delete_runs(self._read_body()))
                return
            if parts == ["api", "runs", "restore"]:
                self._send_json(launcher.restore_runs(self._read_body()))
                return
            if len(parts) == 4 and parts[:2] == ["api", "run"] and parts[3] == "stop":
                self._read_body()
                self._send_json({"status": launcher.stop_run(parts[2])})
                return
            if parts == ["api", "endpoints"]:
                body = self._read_body()
                if not isinstance(body, dict):
                    raise ApiError(400, "Body must be a JSON object")
                self._send_json(store.upsert(body))
                return
            if parts == ["api", "endpoints", "models"]:
                body = self._read_body()
                if not isinstance(body, dict):
                    raise ApiError(400, "Body must be a JSON object")
                if body.get("endpoint") is not None:
                    prof = store.get(str(body["endpoint"]))
                    if prof is None:
                        raise ApiError(404, f"Endpoint '{body['endpoint']}' not found")
                    base_url, api_key = prof["base_url"], prof["api_key"]
                else:
                    base_url, api_key = body.get("base_url"), body.get("api_key")
                    if not isinstance(base_url, str) or not base_url.strip():
                        raise ApiError(400, "Provide 'endpoint' or 'base_url'")
                    if api_key is not None and not isinstance(api_key, str):
                        raise ApiError(400, "'api_key' must be a string")
                try:
                    models = list_models(base_url, api_key or None)
                except Exception as exc:  # noqa: BLE001
                    raise ApiError(502, f"Could not list models: {exc}") from exc
                self._send_json({"models": models})
                return
            if parts == ["api", "endpoints", "model-settings"]:
                body = self._read_body()
                if not isinstance(body, dict):
                    raise ApiError(400, "Body must be a JSON object")
                prof = store.get(str(body.get("endpoint"))) if body.get("endpoint") is not None else None
                if prof is None:
                    raise ApiError(404, f"Endpoint '{body.get('endpoint')}' not found")
                model = body.get("model")
                if model is not None and not isinstance(model, str):
                    raise ApiError(400, "'model' must be a string")
                self._send_json(model_settings_catalog(prof["base_url"], prof["api_key"], model or None, presets))
                return
            if parts == ["api", "model-presets"]:
                self._send_json(presets.upsert(self._read_body()))
                return
            if parts == ["api", "cost-settings"]:
                self._send_json({"settings": store.save_settings(self._read_body())})
                return
            if parts == ["api", "endpoints", "price-suggestions"]:
                # Prices from the bundled LiteLLM snapshot for the models named, to prefill the
                # endpoint's price table. Never fetched over the network.
                from gliderbench.cost import load_price_snapshot, suggest_prices

                body = self._read_body()
                if not isinstance(body, dict):
                    raise ApiError(400, "Body must be a JSON object")
                models = body.get("models")
                if not isinstance(models, list) or not all(isinstance(m, str) for m in models):
                    raise ApiError(400, "'models' must be a list of model ids")
                base_url = body.get("base_url")
                if body.get("endpoint") is not None:
                    prof = store.get(str(body["endpoint"]))
                    if prof is None:
                        raise ApiError(404, f"Endpoint '{body['endpoint']}' not found")
                    base_url = prof["base_url"]
                snap = load_price_snapshot()
                self._send_json(
                    {
                        "prices": suggest_prices(models, base_url if isinstance(base_url, str) else None, snap),
                        "source": snap.get("source"),
                        "snapshot_date": snap.get("snapshot_date"),
                    }
                )
                return
            if parts == ["api", "model-config", "validate"]:
                from gliderbench.model_config import ModelConfigError, normalize_model_config

                body = self._read_body()
                if not isinstance(body, dict):
                    raise ApiError(400, "Body must be a JSON object")
                try:
                    self._send_json({"config": normalize_model_config(body.get("config"))})
                except ModelConfigError as exc:
                    raise ApiError(400, str(exc)) from None
                return
            raise ApiError(404, "Not found")

        def do_GET(self) -> None:
            if not self._guard(need_json=False):
                return
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            if path in ("/", "/index.html"):
                if not (STATIC_DIR / "index.html").is_file():
                    self._send_bytes(_NOT_BUILT_PAGE.encode("utf-8"), _CONTENT_TYPES[".html"], status=503)
                    return
                self._send_static("index.html")
                return
            if path.startswith("/static/"):
                self._send_static(urllib.parse.unquote(path[len("/static/"):]))
                return
            if path == "/brochure" or path.startswith("/brochure/"):
                rel = urllib.parse.unquote(path[len("/brochure"):]).lstrip("/")
                if rel and rel not in {"index.html", "style.css", "app.js", "data.js", "cost_data.js", "img/mc-runs.png"}:
                    self._error(404, "Not found")
                    return
                self._send_file(LANDING_DIR.resolve(), rel or "index.html")
                return

            if path == "/api/health":
                # For the container's health check: answers without touching the disk.
                self._send_json({"status": "ok"})
                return
            if path == "/api/runs":
                runs, queue = launcher.list_runs()
                self._send_json({"runs": runs, "queue": queue, "benchmark_version": BENCHMARK_VERSION})
                return
            if path == "/api/compare":
                self._send_json(build_compare(runs_dir))
                return
            if path == "/api/compare/gliders":
                ids = ",".join(urllib.parse.parse_qs(parsed.query).get("runs") or [])
                try:
                    self._send_json(build_gliders(runs_dir, ids.split(",")))
                except ApiError as exc:
                    self._error(exc.status, exc.message)
                return
            if path == "/api/compare/tracks":
                ids = ",".join(urllib.parse.parse_qs(parsed.query).get("runs") or [])
                try:
                    self._send_json(build_tracks(runs_dir, ids.split(",")))
                except ApiError as exc:
                    self._error(exc.status, exc.message)
                return
            if path == "/api/classes":
                self._send_json(build_classes())
                return
            if path == "/api/endpoints":
                self._send_json({"profiles": store.list_public(), "settings": store.settings()})
                return
            if path == "/api/model-presets":
                self._send_json({"presets": presets.list()})
                return

            parts = [urllib.parse.unquote(p) for p in path.strip("/").split("/")]
            if len(parts) >= 4 and parts[0] == "api" and parts[1] == "run":
                run_id = parts[2]
                action = parts[3]

                if action == "state" and len(parts) == 4:
                    state = build_run_state(runs_dir, run_id)
                    if state is None:
                        self._send_json({"error": f"Run '{run_id}' not found"}, status=404)
                        return
                    self._send_json(state)
                    return

                if action == "paths" and len(parts) == 4:
                    paths = build_paths(runs_dir, run_id)
                    if paths is None:
                        self._send_json({"error": f"Run '{run_id}' not found"}, status=404)
                        return
                    self._send_json(paths)
                    return

                if action == "flight" and len(parts) == 5:
                    try:
                        fidx = int(parts[4])
                    except ValueError:
                        self._send_json({"error": "Invalid flight index"}, status=400)
                        return
                    payload = _load_flight_replay_payload(runs_dir / run_id, fidx)
                    if payload is None:
                        self._send_json({"error": f"Flight #{fidx} not found"}, status=404)
                        return
                    self._send_json(payload)
                    return

                if action == "held-out" and len(parts) == 5:
                    run_dir = resolve_run_dir(runs_dir, run_id)
                    if run_dir is None:
                        self._send_json({"error": f"Run '{run_id}' not found"}, status=404)
                        return
                    if not parts[4].isdecimal():
                        self._send_json({"error": "Invalid seed id"}, status=400)
                        return
                    try:
                        self._send_json(load_held_out_replay(run_dir, int(parts[4])))
                    except HeldOutReplayError as exc:
                        self._send_json({"error": str(exc)}, status=exc.status)
                    return

                if action == "eval-replay" and len(parts) == 5:
                    fname = parts[4]
                    target = (runs_dir / run_id / "eval" / "replays" / fname).resolve()
                    try:
                        target.relative_to((runs_dir / run_id / "eval" / "replays").resolve())
                    except ValueError:
                        self._send_json({"error": "Forbidden"}, status=403)
                        return
                    if not target.exists():
                        self._send_json({"error": "Replay not found"}, status=404)
                        return
                    self._send_bytes(target.read_bytes(), "text/html; charset=utf-8")
                    return

                if action == "stream" and len(parts) == 4:
                    qs = urllib.parse.parse_qs(parsed.query)
                    try:
                        since = max(0, int((qs.get("since") or ["0"])[0]))
                    except ValueError:
                        since = 0
                    self._handle_sse(run_id, since)
                    return

            self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

        # -- static ---------------------------------------------------------

        def _send_static(self, rel: str) -> None:
            self._send_file(STATIC_DIR.resolve(), rel)

        def _send_file(self, root: Path, rel: str) -> None:
            try:
                target = (root / rel).resolve()
                target.relative_to(root)
            except (ValueError, OSError):
                self._error(403, "Forbidden")
                return
            if not target.is_file():
                self._error(404, "Not found")
                return
            ctype = _CONTENT_TYPES.get(target.suffix.lower()) or mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            # Vite content-hashes everything under assets/, so those files never change.
            hashed = root == STATIC_DIR.resolve() and target.parent.name == "assets" and target.parent.parent == root
            self._send_bytes(target.read_bytes(), ctype, cache_control=_IMMUTABLE if hashed else "no-store")

        # -- SSE ------------------------------------------------------------

        def _sse(self, event: str, data: Any) -> None:
            payload = json.dumps(data, separators=(",", ":"))
            self.wfile.write(f"event: {event}\ndata: {payload}\n\n".encode("utf-8"))
            self.wfile.flush()

        def _handle_sse(self, run_id: str, since: int) -> None:
            run_dir = resolve_run_dir(runs_dir, run_id)
            if run_dir is None:
                self._send_json({"error": f"Run '{run_id}' not found"}, status=404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()

            last_meta: str | None = None
            design_fp: Any = None
            flights_fp: Any = None
            transcript_fp: Any = None
            sent = since  # number of messages the client already has
            first = True
            last_write = time.monotonic()

            try:
                while True:
                    wrote = False
                    meta = build_meta(run_dir, run_id)
                    meta_json = json.dumps(meta, separators=(",", ":"))
                    if meta_json != last_meta:
                        self._sse("meta", meta)
                        last_meta = meta_json
                        wrote = True

                    fp = design_fingerprint(run_dir)
                    if first or fp != design_fp:
                        self._sse("design", build_design(run_dir))
                        design_fp = fp
                        wrote = True

                    fp = flights_fingerprint(run_dir)
                    if first or fp != flights_fp:
                        self._sse("flights", build_flights_part(run_dir, run_id))
                        flights_fp = fp
                        wrote = True

                    fp = transcript_fingerprint(run_dir)
                    if first or fp != transcript_fp:
                        transcript_fp = fp
                        msgs = read_messages(run_dir)
                        if len(msgs) < sent and not first:
                            self._sse("messages", {"start": 0, "messages": msgs, "reset": True})
                            sent = len(msgs)
                            wrote = True
                        elif first or len(msgs) > sent:
                            start = min(sent, len(msgs))
                            self._sse("messages", {"start": start, "messages": msgs[start:]})
                            sent = len(msgs)
                            wrote = True
                        elif len(msgs) < sent:
                            sent = len(msgs)
                    first = False

                    now = time.monotonic()
                    if wrote:
                        last_write = now
                    elif now - last_write >= 10.0:
                        self.wfile.write(b": keepalive\n\n")
                        self.wfile.flush()
                        last_write = now
                    time.sleep(0.25)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                return

    return MissionControlHandler


def create_mission_control_server(
    runs_dir: str | Path = "agent_runs",
    host: str = "127.0.0.1",
    port: int = 8770,
    *,
    start_scheduler: bool = True,
    command_factory: CommandFactory | None = None,
    endpoints_path: str | Path | None = None,
) -> MissionControlServer:
    """Create (but do not start serving) a Mission Control server. `port=0` picks a free port."""
    rdir = Path(runs_dir).resolve()
    rdir.mkdir(parents=True, exist_ok=True)
    store = EndpointStore(endpoints_path)
    launcher = RunLauncher(rdir, store, command_factory)
    presets = PresetStore(store.path.parent / "model_presets.json")
    server = MissionControlServer((host, port), _make_handler(rdir, launcher, store, host, presets))
    server.launcher = launcher
    server.endpoint_store = store
    if start_scheduler:
        launcher.start()
    return server


def start_mission_control_background(
    runs_dir: str | Path = "agent_runs", host: str = "127.0.0.1", port: int = 8770, **kwargs: Any
) -> MissionControlServer:
    """Start Mission Control in a daemon thread and return the server handle."""
    server = create_mission_control_server(runs_dir=runs_dir, host=host, port=port, **kwargs)
    t = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.25}, daemon=True)
    t.start()
    return server


def serve_mission_control(runs_dir: str | Path = "agent_runs", host: str = "127.0.0.1", port: int = 8770) -> None:
    """Run Mission Control in the foreground until Ctrl+C. Workers are independent and keep running."""
    server = create_mission_control_server(runs_dir=runs_dir, host=host, port=port)
    print(f"GliderBench Mission Control running at http://{host}:{server.server_address[1]}/ (watching {Path(runs_dir).resolve()})", flush=True)
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        print("\nShutting down Mission Control (running workers are left alone)...", flush=True)
    finally:
        server.server_close()
