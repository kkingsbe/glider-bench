"""Pieces of the compose stack that run without Docker: sandbox path mapping, image ensure, defaults."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from gliderbench import sandbox
from gliderbench.mission_control import endpoints


@pytest.fixture
def mounts(monkeypatch):
    """Pretend to run in a container with the given (container path, host path) mounts."""

    def use(*pairs: tuple[str, str]) -> None:
        ordered = tuple(sorted(pairs, key=lambda p: len(p[0]), reverse=True))
        monkeypatch.setattr(sandbox, "_host_mounts", lambda: ordered)

    return use


def test_dockerfile_is_packaged_and_has_no_build_context():
    assert sandbox.DOCKERFILE.startswith("#") and "FROM python:" in sandbox.DOCKERFILE
    instructions = [line.split()[0] for line in sandbox.DOCKERFILE.splitlines() if line.strip() and not line.startswith("#")]
    assert "COPY" not in instructions and "ADD" not in instructions  # built from stdin
    assert "USER 65534:65534" in sandbox.DOCKERFILE


def test_outside_a_container_the_workspace_is_mounted_as_is(monkeypatch, tmp_path):
    monkeypatch.setattr(sandbox, "_host_mounts", lambda: ())
    assert sandbox._workspace_mount_args(tmp_path) == ["-v", f"{tmp_path}:/work"]


def test_linux_host_path(mounts):
    mounts(("/data", "/home/me/gliderbench/data"), ("/var/run/docker.sock", "/var/run/docker.sock"))
    ws = Path("/data/runs/r1/workspace")
    assert sandbox._host_path(ws) == "/home/me/gliderbench/data/runs/r1/workspace"
    assert sandbox._workspace_mount_args(ws) == ["--mount", "type=bind,source=/home/me/gliderbench/data/runs/r1/workspace,target=/work"]


def test_windows_host_path_keeps_backslashes(mounts):
    mounts(("/data", "C:\\Users\\me\\glider-bench\\data"))
    assert sandbox._host_path(Path("/data/runs/r1/workspace")) == "C:\\Users\\me\\glider-bench\\data\\runs\\r1\\workspace"
    assert sandbox._host_path(Path("/data")) == "C:\\Users\\me\\glider-bench\\data"


def test_longest_mount_wins_and_prefixes_must_be_whole_components(mounts):
    mounts(("/data", "/srv/data"), ("/data/runs", "/fast/runs"))
    assert sandbox._host_path(Path("/data/runs/r1")) == "/fast/runs/r1"
    assert sandbox._host_path(Path("/data/home")) == "/srv/data/home"
    assert sandbox._host_path(Path("/database/x")) is None


def test_workspace_off_every_mount_is_refused(mounts):
    mounts(("/data", "/srv/data"))
    with pytest.raises(sandbox.SandboxUnavailable, match="not on a mounted volume"):
        sandbox._workspace_mount_args(Path("/tmp/elsewhere/workspace"))


def test_path_map_override(monkeypatch):
    sandbox._host_mounts.cache_clear()
    monkeypatch.setenv(sandbox.PATH_MAP_ENV, "/data=/srv/data; /cache/=/srv/cache ;broken")
    try:
        assert sandbox._host_mounts() == (("/cache", "/srv/cache"), ("/data", "/srv/data"))
    finally:
        sandbox._host_mounts.cache_clear()


def test_ensure_keeps_a_present_image(monkeypatch):
    monkeypatch.setattr(sandbox, "docker_image_available", _Available(True))
    assert sandbox.ensure_docker_image("img:1") == "present"


def test_ensure_pulls_then_falls_back_to_building(monkeypatch):
    calls: list[list[str]] = []
    available = _Available(False)
    monkeypatch.setattr(sandbox, "docker_image_available", available)
    monkeypatch.setattr(sandbox.shutil, "which", lambda _: "/usr/bin/docker")

    def run_quiet(cmd, **_):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 1, "", "denied")

    built: list[str] = []
    monkeypatch.setattr(sandbox, "_run_quiet", run_quiet)
    monkeypatch.setattr(sandbox, "build_docker_image", lambda image: built.append(image))
    assert sandbox.ensure_docker_image("ghcr.io/x/analysis:1") == "built"
    assert calls == [["docker", "pull", "--quiet", "ghcr.io/x/analysis:1"]]
    assert built == ["ghcr.io/x/analysis:1"]

    available.value = False
    monkeypatch.setattr(sandbox, "_run_quiet", lambda cmd, **_: (available.set(True), subprocess.CompletedProcess(cmd, 0, "", ""))[1])
    assert sandbox.ensure_docker_image("ghcr.io/x/analysis:1") == "pulled"


def test_auto_falls_back_to_jail_when_mounts_cannot_be_read(monkeypatch):
    monkeypatch.setattr(sandbox, "docker_image_available", _Available(True))

    def unreadable():
        raise sandbox.SandboxUnavailable("no socket")

    monkeypatch.setattr(sandbox, "_host_mounts", unreadable)
    assert sandbox.resolve_backend("auto") == "jail"
    with pytest.raises(sandbox.SandboxUnavailable):
        sandbox.resolve_backend("docker")


def test_default_endpoint_follows_the_environment(monkeypatch, tmp_path):
    store = endpoints.EndpointStore(tmp_path / "endpoints.json")
    monkeypatch.delenv(endpoints.DEFAULT_BASE_URL_ENV, raising=False)
    assert store.list_public()[0]["base_url"] == "http://localhost:8888/v1"
    monkeypatch.setenv(endpoints.DEFAULT_BASE_URL_ENV, "http://host.docker.internal:8888/v1")
    assert store.list_public()[0]["base_url"] == "http://host.docker.internal:8888/v1"


class _Available:
    """Stands in for the lru-cached docker_image_available (it has cache_clear)."""

    def __init__(self, value: bool) -> None:
        self.value = value

    def __call__(self, image: str = "") -> bool:
        return self.value

    def set(self, value: bool) -> None:
        self.value = value

    def cache_clear(self) -> None:
        pass
