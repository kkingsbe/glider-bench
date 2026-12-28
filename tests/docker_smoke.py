"""Smoke test of the Docker Compose stack, end to end. Needs Docker with Compose v2.

    python tests/docker_smoke.py [--keep]

Builds the app image from this checkout and a sandbox image from its sandbox.Dockerfile, starts
the stack under its own project name with its own data folder and a free port, points it at a
stub model server on this machine, and runs one agent run through Mission Control's API. The run
calls run_python, which must run in a sibling sandbox container that can read and write the
workspace. Passes when the run completes with the docker sandbox, nothing denied, the design
submitted, and (on Linux) the files owned by the user the app runs as.

Standard library only, so it runs from any Python 3.11+ without the project installed.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from stub_openai_server import StubServer  # noqa: E402

RUN_NAME = "docker-smoke"
TERMINAL = ("completed", "failed", "stopped", "interrupted")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def api(port: int, method: str, path: str, body: dict | None = None) -> object:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, method=method)
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            return json.loads(res.read())
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"{method} {path} -> {exc.code}: {exc.read().decode(errors='replace')}") from None


def wait_for(what: str, check, timeout: float, every: float = 3.0):
    deadline = time.monotonic() + timeout
    while True:
        result = check()
        if result:
            return result
        if time.monotonic() > deadline:
            raise SystemExit(f"Timed out after {timeout:.0f} s waiting for {what}")
        time.sleep(every)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--keep", action="store_true", help="Leave the stack and its data folder in place afterwards.")
    args = ap.parse_args()

    project = f"gbsmoke{uuid.uuid4().hex[:6]}"
    work = ROOT / ".docker_smoke" / project
    data = work / "data"
    data.mkdir(parents=True)
    port = free_port()
    env = dict(os.environ)
    env.update(
        GLIDERBENCH_BIND="127.0.0.1",
        GLIDERBENCH_DEFAULT_BASE_URL="http://host.docker.internal:8888/v1",
        GLIDERBENCH_PUBLIC_URL="",
        COMPOSE_PROFILES="",
        GLIDERBENCH_PORT=str(port),
        GLIDERBENCH_DATA=str(data),
        # Tag the app image built here on its own, so a pulled release under :latest is left alone.
        GLIDERBENCH_VERSION=project,
        # Always the sandbox Dockerfile of this checkout, never a published image.
        GLIDERBENCH_SANDBOX_IMAGE=f"gliderbench-analysis:{project}",
    )
    if hasattr(os, "getuid"):
        env.update(PUID=str(os.getuid()), PGID=str(os.getgid()))
    compose = ["docker", "compose", "-p", project, "-f", str(ROOT / "compose.yaml")]

    def logs() -> str:
        return subprocess.run([*compose, "logs", "--no-color", "app"], env=env, capture_output=True, text=True).stdout

    # On Linux the container reaches the host through the bridge, so listen beyond loopback;
    # Docker Desktop forwards host.docker.internal to this machine's loopback.
    stub_host = "0.0.0.0" if sys.platform.startswith("linux") else "127.0.0.1"
    stub = StubServer(script="python", port=0, delay=0.0, host=stub_host).start()
    ok = False
    try:
        print(f"[smoke] building and starting {project} on port {port}", flush=True)
        subprocess.run([*compose, "up", "-d", "--build", "--wait", "--wait-timeout", "300"], env=env, check=True)

        for path in ("/", "/brochure/", "/brochure/img/mc-runs.png", "/static/licenses.md"):
            with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=15) as response:
                assert response.status == 200 and response.read(), path
        # A fresh image has no private split. On-demand initialization must survive
        # another CLI invocation in the container and stay on the data mount.
        seeds = [*compose, "exec", "-T", "--user", f"{env.get('PUID', '1000')}:{env.get('PGID', '1000')}",
                 "app", "gliderbench", "private-seeds"]
        assert subprocess.run([*seeds, "status"], env=env, capture_output=True).returncode == 1
        subprocess.run([*seeds, "init"], env=env, check=True)
        assert (data / "evaluator" / "private_test_seeds.json").is_file()
        subprocess.run([*seeds, "status"], env=env, check=True)

        outcome = wait_for(
            "the sandbox image",
            lambda: next((ln for ln in logs().splitlines() if "Sandbox image" in ln and ("present" in ln or "pulled" in ln or "built" in ln or "unavailable" in ln)), None),
            timeout=900,
        )
        print(f"[smoke] {outcome.strip()}", flush=True)
        if "unavailable" in outcome:
            raise SystemExit("The app could not get its sandbox image")

        public = api(port, "GET", "/api/endpoints")["profiles"]
        assert public[0]["base_url"] == "http://host.docker.internal:8888/v1", public
        api(port, "POST", "/api/endpoints", {"name": "stub", "base_url": f"http://host.docker.internal:{stub.port}/v1"})
        api(port, "POST", "/api/runs", {"endpoint": "stub", "mode": "iterative", "max_turns": 5, "name": RUN_NAME})

        def finished():
            runs = api(port, "GET", "/api/runs")
            runs = runs.get("runs", runs) if isinstance(runs, dict) else runs
            run = next((r for r in runs if r.get("run_id") == RUN_NAME), None)
            return run if run and run.get("status") in TERMINAL else None

        run = wait_for("the run to finish", finished, timeout=900, every=5.0)
        run_dir = data / "runs" / RUN_NAME
        print(f"[smoke] run {run['status']}", flush=True)
        if run["status"] != "completed":
            print((run_dir / "run.log").read_text(encoding="utf-8", errors="replace")[-4000:])
            raise SystemExit(f"Run ended {run['status']}: {run.get('error')}")

        summary = json.loads((run_dir / "run_summary.json").read_text(encoding="utf-8"))
        integrity = summary.get("integrity") or {}
        problems = []
        if integrity.get("python_sandbox") != "docker":
            problems.append(f"python_sandbox is {integrity.get('python_sandbox')!r}, not 'docker'")
        for key in ("sandbox_denials", "ledger_tamper_events", "rejected_tool_calls"):
            if integrity.get(key):
                problems.append(f"{key} = {integrity[key]}")
        if not run.get("submitted"):
            problems.append("the design was not submitted")
        check = run_dir / "workspace" / "sandbox_check.txt"
        if not check.is_file() or not check.read_text().startswith("ok "):
            problems.append("the sandbox did not write sandbox_check.txt into the workspace")
        elif hasattr(os, "getuid") and check.stat().st_uid != os.getuid():
            problems.append(f"sandbox_check.txt is owned by uid {check.stat().st_uid}, not {os.getuid()}")
        if problems:
            raise SystemExit("Smoke test failed:\n  " + "\n  ".join(problems))
        ok = True
        print("[smoke] passed: run completed in the docker sandbox, workspace readable and writable", flush=True)
        return 0
    finally:
        stub.stop()
        if not ok:
            print("----- app logs -----\n" + logs()[-8000:], flush=True)
        if not args.keep:
            subprocess.run([*compose, "down", "--volumes", "--remove-orphans"], env=env, capture_output=True)
            for image in (env["GLIDERBENCH_SANDBOX_IMAGE"], f"ghcr.io/kkingsbe/glider-bench:{project}"):
                subprocess.run(["docker", "image", "rm", "-f", image], capture_output=True)
            shutil.rmtree(work, ignore_errors=True)
            try:
                work.parent.rmdir()  # only if no other smoke test is using it
            except OSError:
                pass


if __name__ == "__main__":
    raise SystemExit(main())
