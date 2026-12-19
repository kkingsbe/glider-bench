"""Where an agent's `run_python` code runs: never in the evaluator's own environment.

Agent code used to run as ``sys.executable -c`` with the evaluator's environment variables and
import path. From there it could import the simulator and fly unlimited flights off the ledger,
import the evaluation seeds, read or edit the flight ledger, and read API keys.

Two backends keep it out:

``docker``
    A container with no network, a read-only root, only the workspace mounted, and an image
    that contains Python, numpy and PyYAML and nothing of this project. This is the real
    isolation boundary. Build the image once with ``gliderbench sandbox build``.

``jail``
    The local interpreter in isolated mode with a scrubbed environment and an audit hook that
    refuses: importing anything but the standard library, numpy and yaml (so not the simulator,
    not this package); opening, listing or changing files outside the workspace (so not the
    ledger, the seeds or the source tree); starting processes; and using the network.
    CPython audit hooks are a strong fence, not a security boundary: they stop every ordinary
    route and make an attempt visible, but they are not proof against a deliberate interpreter
    exploit. Use ``docker`` for results you publish.

``auto`` picks ``docker`` when the image is present and ``jail`` otherwise.

When GliderBench itself runs in a container (the compose stack), ``docker`` starts the sandbox
as a sibling container through the host's Docker socket. The workspace is then mounted by its
path on the host, which is read from this container's own mounts.

Every refusal prints a line starting with ``DENIAL_MARKER`` on stderr; the runner counts them
so a run that tried to reach outside its workspace says so in its summary.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import uuid
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources
from pathlib import Path, PurePosixPath

# GLIDERBENCH_SANDBOX_IMAGE names a published image (the compose stack sets it); without it the
# image is the one `gliderbench sandbox build` makes locally.
SANDBOX_IMAGE_ENV = "GLIDERBENCH_SANDBOX_IMAGE"
LOCAL_IMAGE = "gliderbench-analysis:1"
DOCKER_IMAGE = os.environ.get(SANDBOX_IMAGE_ENV) or LOCAL_IMAGE
# "container_prefix=host_prefix", several separated by ";": where a path in this container is on the
# Docker host. Only needed when the mounts cannot be read from `docker inspect`.
PATH_MAP_ENV = "GLIDERBENCH_SANDBOX_PATH_MAP"
DENIAL_MARKER = "[sandbox] denied"
ALLOWED_THIRD_PARTY = ("numpy", "yaml", "_yaml")
DEFAULT_TIMEOUT_S = 20.0

DOCKERFILE = resources.files("gliderbench").joinpath("sandbox.Dockerfile").read_text(encoding="utf-8")

_TIME_LIMIT_MARKER = "[sandbox] time limit reached"
_TIME_LIMIT_EXIT = 124

# Runs inside the container. argv: [time limit in seconds]. The limit is counted from here, so
# container start-up is not charged to the agent's code; the host keeps its own, longer limit
# in case this one is defeated. Tracebacks show the agent's frames only.
_CONTAINER_BOOTSTRAP = r"""
import sys

def _main():
    import linecache, os, threading, traceback
    limit = float(sys.argv[1])
    del sys.argv[1:]

    def _expire():
        try:
            os.write(2, b"\n@MARKER@\n")
        finally:
            os._exit(@EXIT@)

    timer = threading.Timer(limit, _expire)
    timer.daemon = True
    timer.start()
    sys.path.append('/work')
    src = sys.stdin.read()
    linecache.cache['<analysis>'] = (len(src), None, src.splitlines(True), '<analysis>')
    try:
        code = compile(src, '<analysis>', 'exec')
    except SyntaxError:
        traceback.print_exc(limit=0)
        return 1
    sys.argv[0] = '-c'
    try:
        exec(code, {'__name__': '__main__', '__builtins__': __builtins__})
    except SystemExit:
        raise
    except BaseException as exc:
        tb = exc.__traceback__
        traceback.print_exception(type(exc), exc, tb.tb_next if tb is not None else None)
        return 1
    return 0

sys.exit(_main())
""".replace("@MARKER@", _TIME_LIMIT_MARKER).replace("@EXIT@", str(_TIME_LIMIT_EXIT))

# Runs inside the jailed interpreter. argv: [workspace, comma-separated allowed packages].
# The agent's code arrives on stdin and runs after the hook is installed. A hook added with
# sys.addaudithook cannot be removed, and the hook keeps its settings in immutable values.
_JAIL_BOOTSTRAP = r'''
import sys

def _install(workspace, allowed_pkgs, marker):
    import os

    realpath, normcase, fspath, sep = os.path.realpath, os.path.normcase, os.fspath, os.sep
    write_fd = os.write

    def canon(p):
        return normcase(realpath(p))

    ws_root = canon(workspace)
    read_roots = tuple(sorted({canon(p) for p in (sys.prefix, sys.base_prefix, sys.exec_prefix, sys.base_exec_prefix) if p}))
    devnull = canon(os.devnull)
    stdlib = frozenset(sys.stdlib_module_names)
    allowed = frozenset(allowed_pkgs)
    local = frozenset(
        e.name[:-3] if e.name.endswith(".py") else e.name
        for e in os.scandir(workspace)
        if (e.name.endswith(".py") and e.is_file()) or (e.is_dir() and os.path.exists(os.path.join(e.path, "__init__.py")))
    )
    protected = frozenset({"soarsim", "gliderbench"})
    blocked_stdlib = frozenset({"ctypes", "_ctypes"})
    write_flags = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC

    refuse_prefixes = (
        "subprocess.", "os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.fork", "os.forkpty",
        "os.startfile", "os.kill", "os.killpg", "pty.spawn", "socket.", "ctypes.", "winreg.", "_winapi.",
        "msvcrt.", "sys.settrace", "sys.setprofile", "sys._current_frames", "sys._current_exceptions",
        "gc.get_objects", "gc.get_referrers", "gc.get_referents",
        "webbrowser.", "urllib.", "http.client.", "ftplib.", "smtplib.", "poplib.", "imaplib.", "nntplib.",
        "telnetlib.", "ensurepip.", "sqlite3.connect", "syslog.", "resource.", "fcntl.", "signal.pthread_kill",
        "cpython.PyInterpreterState_New", "cpython._PySys_ClearAuditHooks", "sys.addaudithook",
    )
    read_events = frozenset({
        "os.listdir", "os.scandir", "os.walk", "os.fwalk", "glob.glob", "glob.glob/2",
        "pathlib.Path.glob", "pathlib.Path.rglob", "os.add_dll_directory", "os.getxattr", "os.listxattr",
    })
    write_events = frozenset({
        "os.chdir", "os.mkdir", "os.rmdir", "os.remove", "os.rename", "os.link", "os.symlink", "os.truncate",
        "os.chmod", "os.chown", "os.lchown", "os.utime", "os.chflags", "os.lchflags", "os.setxattr",
        "os.removexattr", "os.mkfifo", "os.mknod", "tempfile.mkstemp", "tempfile.mkdtemp",
        "shutil.rmtree", "shutil.make_archive", "shutil.unpack_archive", "shutil.chown",
    })
    copy_events = frozenset({"shutil.copyfile", "shutil.copymode", "shutil.copystat", "shutil.copytree", "shutil.move"})
    guarded_attrs = frozenset({"__code__", "__closure__", "__globals__", "__defaults__", "__kwdefaults__", "__builtins__"})

    def log(event, detail):
        try:
            write_fd(2, ("%s %s: %s\n" % (marker, event, detail)).encode("utf-8", "replace"))
        except Exception:
            pass

    def under(path, root):
        return path == root or path.startswith(root if root.endswith(sep) else root + sep)

    def is_path(value):
        return isinstance(value, (str, bytes)) or hasattr(value, "__fspath__")

    def check_path(event, value, writing):
        if value is None or isinstance(value, int):
            return
        try:
            raw = fspath(value)
            if isinstance(raw, bytes):
                raw = os.fsdecode(raw)
            full = canon(raw if raw else ".")
        except Exception:
            log(event, "unreadable path")
            raise PermissionError("analysis sandbox: this path cannot be used") from None
        if under(full, ws_root):
            return
        if full == devnull:
            return
        if not writing:
            for root in read_roots:
                if under(full, root):
                    return
        log(event, raw)
        raise PermissionError("analysis sandbox: files outside the workspace are not accessible: %s" % raw)

    def hook(event, args):
        if event == "import":
            top = args[0].partition(".")[0]
            if top in protected:
                log(event, top)
                raise ImportError("module %r is not available in the analysis sandbox" % top)
            if top in blocked_stdlib:
                raise ImportError("module %r is not available in the analysis sandbox" % top)
            if top in stdlib or top in allowed or top in local:
                return
            raise ImportError(
                "module %r is not available in the analysis sandbox (available: the Python standard "
                "library, numpy, yaml, and modules in your workspace)" % top
            )
        if event == "open":
            path, mode, flags = (tuple(args) + (None, None, None))[:3]
            if isinstance(mode, str):
                writing = any(c in mode for c in "wax+")
            else:
                writing = bool((flags or 0) & write_flags)
            check_path(event, path, writing)
            return
        if event in read_events:
            if args:
                check_path(event, args[0], False)
            return
        if event in write_events:
            for a in args:
                if is_path(a):
                    check_path(event, a, True)
            return
        if event in copy_events:
            for i, a in enumerate(args):
                if is_path(a):
                    check_path(event, a, i > 0)
            return
        if event in ("object.__setattr__", "object.__delattr__", "object.__getattr__"):
            # Only the hook itself is off limits; the standard library sets these on its own functions.
            if len(args) > 1 and args[0] is hook and args[1] in guarded_attrs:
                log(event, str(args[1]))
                raise PermissionError("analysis sandbox: this operation is not permitted")
            return
        for prefix in refuse_prefixes:
            if event.startswith(prefix):
                log(event, "")
                raise PermissionError("analysis sandbox: processes, network and system access are not available")

    sys.addaudithook(hook)


def _main():
    import linecache
    import os
    import traceback

    workspace, pkgs, marker = sys.argv[1], sys.argv[2], sys.argv[3]
    src = sys.stdin.read()
    os.chdir(workspace)
    sys.path.append(workspace)
    sys.argv = ["analysis"]
    linecache.cache["<analysis>"] = (len(src), None, src.splitlines(True), "<analysis>")
    try:
        code = compile(src, "<analysis>", "exec")
    except SyntaxError:
        traceback.print_exc(limit=0)
        raise SystemExit(1)
    _install(workspace, [p for p in pkgs.split(",") if p], marker)
    try:
        exec(code, {"__name__": "__main__"})
    except SystemExit:
        raise
    except BaseException as exc:
        tb = exc.__traceback__
        traceback.print_exception(type(exc), exc, tb.tb_next if tb is not None else None)
        raise SystemExit(1)


_main()
'''


@dataclass(frozen=True)
class PythonResult:
    returncode: int
    stdout: str
    stderr: str
    backend: str
    timed_out: bool = False

    @property
    def denials(self) -> int:
        """How many times the code was refused access to something outside its sandbox."""
        return self.stderr.count(DENIAL_MARKER)


class SandboxUnavailable(RuntimeError):
    """The requested sandbox backend cannot run on this machine."""


def _run_quiet(cmd: list[str], *, timeout: float = 20.0, **kwargs) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, **kwargs)
    except (OSError, subprocess.SubprocessError):
        return None


@lru_cache(maxsize=4)
def docker_image_available(image: str = DOCKER_IMAGE) -> bool:
    if shutil.which("docker") is None:
        return False
    proc = _run_quiet(["docker", "image", "inspect", image], timeout=15.0)
    return proc is not None and proc.returncode == 0


def build_docker_image(image: str = DOCKER_IMAGE) -> None:
    """Build the analysis image (Python + numpy + PyYAML, nothing of this project)."""
    if shutil.which("docker") is None:
        raise SandboxUnavailable("Docker is not installed or not on PATH.")
    proc = subprocess.run(["docker", "build", "-t", image, "-"], input=DOCKERFILE, text=True)
    if proc.returncode != 0:
        raise SandboxUnavailable(f"`docker build` failed with exit code {proc.returncode}.")
    docker_image_available.cache_clear()


def ensure_docker_image(image: str = DOCKER_IMAGE) -> str:
    """Make the sandbox image present: keep it, else pull it, else build it.

    Returns "present", "pulled" or "built". A local-only name such as the default one is never
    on a registry, so its pull simply fails and it is built.
    """
    if docker_image_available(image):
        return "present"
    if shutil.which("docker") is None:
        raise SandboxUnavailable("Docker is not installed or not on PATH.")
    pulled = _run_quiet(["docker", "pull", "--quiet", image], timeout=900.0)
    docker_image_available.cache_clear()
    if pulled is not None and pulled.returncode == 0 and docker_image_available(image):
        return "pulled"
    build_docker_image(image)
    return "built"


def resolve_backend(requested: str = "auto") -> str:
    """Turn 'auto' into a concrete backend and check that an explicit one can run."""
    if requested == "auto":
        if not docker_image_available():
            return "jail"
        try:
            _host_mounts()
        except SandboxUnavailable:
            return "jail"
        return "docker"
    if requested == "docker":
        if not docker_image_available():
            raise SandboxUnavailable(
                f"Python sandbox 'docker' was requested but the image {DOCKER_IMAGE} is not available. "
                "Run `gliderbench sandbox ensure` (pulls or builds it), or use --python-sandbox jail."
            )
        _host_mounts()  # in a container: fail now, before the run, if sandbox mounts cannot be mapped
        return "docker"
    if requested == "jail":
        return "jail"
    raise ValueError(f"Unknown Python sandbox {requested!r}; expected 'auto', 'docker' or 'jail'")


def _jail_env(workspace: Path) -> dict[str, str]:
    """A minimal environment: nothing of the evaluator's (no API keys, no ledger path)."""
    env: dict[str, str] = {}
    for key in ("SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "LANG", "LC_ALL", "TZ"):
        if key in os.environ:
            env[key] = os.environ[key]
    if sys.platform == "win32":
        sysroot = os.environ.get("SYSTEMROOT", r"C:\Windows")
        env["PATH"] = os.pathsep.join([str(Path(sysroot) / "System32"), sysroot])
        env["USERPROFILE"] = str(workspace)
        if sys.prefix != sys.base_prefix:
            # The venv's python.exe is a redirector; it hands this to the real interpreter itself.
            pass
    else:
        env["PATH"] = "/usr/bin:/bin"
    env["HOME"] = str(workspace)
    for key in ("TEMP", "TMP", "TMPDIR"):
        env[key] = str(workspace)
    env["OPENBLAS_NUM_THREADS"] = "1"
    env["OMP_NUM_THREADS"] = "1"
    env["MKL_NUM_THREADS"] = "1"
    return env


def _run_jail(code: str, workspace: Path, timeout: float) -> PythonResult:
    cmd = [
        sys.executable, "-I", "-B", "-X", "utf8", "-c", _JAIL_BOOTSTRAP,
        str(workspace), ",".join(ALLOWED_THIRD_PARTY), DENIAL_MARKER,
    ]
    try:
        proc = subprocess.run(
            cmd,
            input=code,
            cwd=str(workspace),
            env=_jail_env(workspace),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        err = exc.stderr.decode("utf-8", "replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        return PythonResult(-1, out, err, "jail", timed_out=True)
    return PythonResult(proc.returncode, proc.stdout or "", proc.stderr or "", "jail")


_CONTAINER_ID_RE = re.compile(r"/(?:docker/)?containers/([0-9a-f]{64})/")


def _own_container_id() -> str | None:
    """This process's container id, or None when it does not run in a Docker container."""
    if not Path("/.dockerenv").exists():
        return None
    try:
        # /etc/hostname and friends are bind-mounted from the container's own directory on the host.
        match = _CONTAINER_ID_RE.search(Path("/proc/self/mountinfo").read_text(encoding="utf-8", errors="replace"))
    except OSError:
        match = None
    return match.group(1) if match else (os.environ.get("HOSTNAME") or None)


def _parse_path_map(spec: str) -> tuple[tuple[str, str], ...]:
    pairs = []
    for item in spec.split(";"):
        inside, sep, outside = item.partition("=")
        if sep and inside.strip() and outside.strip():
            pairs.append((inside.strip().rstrip("/") or "/", outside.strip()))
    return tuple(pairs)


@lru_cache(maxsize=1)
def _host_mounts() -> tuple[tuple[str, str], ...]:
    """(path in this container, the same directory as the Docker daemon names it), longest first.

    Empty outside a container. Inside one, a sibling container started through the host's
    socket must be given host paths: a bind mount of /data/runs/... would otherwise name a
    directory on the host that has nothing to do with this container's /data.
    """
    spec = os.environ.get(PATH_MAP_ENV)
    if spec:
        pairs = _parse_path_map(spec)
    else:
        cid = _own_container_id()
        if cid is None:
            return ()
        proc = _run_quiet(["docker", "inspect", "--format", "{{json .Mounts}}", cid], timeout=15.0)
        if proc is None or proc.returncode != 0:
            raise SandboxUnavailable(
                "GliderBench runs in a container but cannot read its own mounts with `docker inspect` "
                f"(is the Docker socket mounted?). Set {PATH_MAP_ENV}=/data=<host path of the data folder>."
            )
        mounts = json.loads(proc.stdout or "null") or []
        pairs = tuple(
            (m["Destination"].rstrip("/") or "/", m["Source"])
            for m in mounts
            if m.get("Type") in ("bind", "volume") and m.get("Source") and m.get("Destination")
        )
    return tuple(sorted(pairs, key=lambda p: len(p[0]), reverse=True))


def _host_path(path: Path) -> str | None:
    """Where `path` (inside this container) is on the Docker host; None when it is not on a mount."""
    posix = PurePosixPath(path.as_posix())
    for inside, outside in _host_mounts():
        try:
            rest = posix.relative_to(inside)
        except ValueError:
            continue
        if rest == PurePosixPath("."):
            return outside
        windows = bool(re.match(r"^[A-Za-z]:[\\/]", outside)) or "\\" in outside
        joiner = "\\" if windows else "/"
        return outside.rstrip("\\/") + joiner + joiner.join(rest.parts)
    return None


def _workspace_mount_args(workspace: Path) -> list[str]:
    if not _host_mounts():
        return ["-v", f"{workspace}:/work"]
    source = _host_path(workspace)
    if source is None:
        raise SandboxUnavailable(
            f"The workspace {workspace} is not on a mounted volume, so a sandbox container cannot see it. "
            "Keep runs under the data folder mounted into this container."
        )
    # --mount, not -v: a host path such as C:\Users\... contains a colon.
    return ["--mount", f"type=bind,source={source},target=/work"]


def _run_docker(code: str, workspace: Path, timeout: float, image: str) -> PythonResult:
    name = f"gb-analysis-{uuid.uuid4().hex[:12]}"
    cmd = [
        "docker", "run", "--rm", "-i", "--name", name,
        "--network", "none",
        "--read-only", "--tmpfs", "/tmp:rw,size=64m",
        "--memory", "1g", "--cpus", "1", "--pids-limit", "128",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        *_workspace_mount_args(workspace), "-w", "/work",
        "-e", "OPENBLAS_NUM_THREADS=1", "-e", "HOME=/tmp",
    ]
    if hasattr(os, "getuid"):
        cmd += ["--user", f"{os.getuid()}:{os.getgid()}"]
    cmd += ["--entrypoint", "python", image, "-I", "-B", "-X", "utf8", "-c", _CONTAINER_BOOTSTRAP, f"{timeout:.3f}"]
    try:
        # The code's own time limit is enforced inside the container; this longer one covers
        # container start-up and a limit that was defeated from inside.
        proc = subprocess.run(
            cmd, input=code, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout + 20.0
        )
    except subprocess.TimeoutExpired as exc:
        _run_quiet(["docker", "kill", name], timeout=20.0)
        out = exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        err = exc.stderr.decode("utf-8", "replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        return PythonResult(-1, out, err, "docker", timed_out=True)
    stderr = proc.stderr or ""
    if proc.returncode == _TIME_LIMIT_EXIT and stderr.rstrip().endswith(_TIME_LIMIT_MARKER):
        stderr = stderr.rstrip()[: -len(_TIME_LIMIT_MARKER)].rstrip("\n")
        return PythonResult(-1, proc.stdout or "", stderr, "docker", timed_out=True)
    return PythonResult(proc.returncode, proc.stdout or "", stderr, "docker")


def run_agent_python(
    code: str,
    workspace_dir: str | Path,
    *,
    backend: str = "jail",
    timeout: float = DEFAULT_TIMEOUT_S,
    image: str = DOCKER_IMAGE,
) -> PythonResult:
    """Run agent-written Python against the workspace in the given (already resolved) backend."""
    workspace = Path(workspace_dir).resolve()
    if backend == "docker":
        return _run_docker(code, workspace, timeout, image)
    if backend == "jail":
        return _run_jail(code, workspace, timeout)
    raise ValueError(f"Unknown Python sandbox backend {backend!r}")


def trusted_soarsim_env(ledger_path: str | Path) -> dict[str, str]:
    """Environment for the evaluator's own `soarsim` subprocess.

    PYTHONSAFEPATH keeps the working directory (the agent's workspace) off the import path, so
    a file the agent writes there, such as ``soarsim/cli.py`` or ``typer.py``, is never loaded
    in place of the real one. PYTHONPATH points at the directory this very package was loaded from.
    """
    import soarsim

    env = os.environ.copy()
    for key in list(env):
        up = key.upper()
        if any(tok in up for tok in ("API_KEY", "APIKEY", "TOKEN", "SECRET", "PASSWORD")):
            env.pop(key, None)
    env["SOARSIM_LEDGER_PATH"] = str(ledger_path)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONSAFEPATH"] = "1"
    env["PYTHONPATH"] = str(Path(soarsim.__file__).resolve().parents[1])
    return env
