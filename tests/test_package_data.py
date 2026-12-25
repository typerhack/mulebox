"""The released wheel holds every folder of the dashboard's build.

The PyPI wheel takes only the build folders listed in pyproject.toml's package data, while
`mulebox setup` sends every file; 1.57.2 went to PyPI without `app/icons/`, so its pages named
tab icons it did not have. The build's folders are the build's own (`assets/`, `fonts/`, see
web/vite.config.ts) and every folder of web/public/, which Vite copies as it is.
"""

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_every_folder_of_the_dashboard_build_goes_into_the_wheel():
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    listed = set(config["tool"]["setuptools"]["package-data"]["mulebox.dashboard"])
    public = ROOT / "web" / "public"
    folders = {"assets", "fonts"} | {path.name for path in public.iterdir() if path.is_dir()}
    assert "icons" in folders
    assert {f"app/{name}/*" for name in folders} | {"app/*"} <= listed
    for name in folders:  # a folder inside one of them would need its own line
        source = public / name
        assert not source.is_dir() or not any(path.is_dir() for path in source.iterdir()), name


def test_the_skill_and_every_guide_topic_go_into_the_wheel():
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    listed = config["tool"]["setuptools"]["package-data"]["mulebox.client"]
    client = ROOT / "mulebox" / "client"
    sent = {path for pattern in listed for path in client.glob(pattern)}
    assert {path for path in (client / "skill").rglob("*") if path.is_file()} <= sent
