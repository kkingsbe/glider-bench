"""Verify the sdist and UI-enabled wheel produced by `uv build` in dist/."""

import tarfile
import zipfile
from pathlib import Path, PurePosixPath


ROOT = Path(__file__).resolve().parents[1]


def check_files(names: set[str], required: set[str]) -> None:
    missing = required - names
    if missing:
        raise SystemExit(f"Missing distribution files: {sorted(missing)}")
    for name in names:
        path = PurePosixPath(name)
        if path.name in {"private_test_seeds.json", "endpoints.json", "model_presets.json", ".env"} or (
            set(path.parts) & {".gliderbench", ".evaluator", ".mc_sandbox", "agent_runs", "node_modules"}
        ) or (path.name.startswith(".env.") and path.name != ".env.example"):
            raise SystemExit(f"Local state in distribution: {name}")


def main() -> None:
    dist = ROOT / "dist"
    (wheel,) = dist.glob("*.whl")
    (source,) = dist.glob("*.tar.gz")
    with tarfile.open(source) as archive:
        names = {m.name.split("/", 1)[1] for m in archive if m.isfile()}
        check_files(names, {
            "LICENSE", "THIRD_PARTY_NOTICES.md", "tests/stub_openai_server.py",
            "examples/reference_chuck_v2.yaml", "docs/design-v2/design.yaml",
            "frontend/vite.config.ts", "landing/index.html", "tools/landing_cost_data.py",
        })
    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())
        info = next(n.removesuffix("/METADATA") for n in names if n.endswith(".dist-info/METADATA"))
        assets = ROOT / "src/gliderbench/mission_control/static"
        check_files(names, {
            f"{info}/licenses/LICENSE", f"{info}/licenses/THIRD_PARTY_NOTICES.md",
            "gliderbench/sandbox.Dockerfile", "gliderbench/data/class_references.json",
            "gliderbench/data/model_prices.json", "gliderbench/starter_v2.yaml",
            "gliderbench/starter_chuck_v2.yaml", "gliderbench/starter_foamie_v2.yaml",
            "gliderbench/starter_printed_v2.yaml",
            "gliderbench/mission_control/static/index.html", "gliderbench/mission_control/static/licenses.md",
            "gliderbench/mission_control/static/brochure/index.html",
            *(p.relative_to(ROOT / "src").as_posix() for p in assets.rglob("*") if p.is_file()),
        })
    print(f"Checked {source.name} and {wheel.name}")


if __name__ == "__main__":
    main()
