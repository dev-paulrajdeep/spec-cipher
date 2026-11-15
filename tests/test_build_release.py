from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

from speccipher.cli.manage import _parser as release_cli_parser

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def build_release_script() -> ModuleType:
    script_path = REPO_ROOT / "scripts" / "build_release.py"
    spec = importlib.util.spec_from_file_location("speccipher_build_release", script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("release_id", ["", "..", "../escape", r"C:\escape", "release/child"])
def test_builder_rejects_invalid_release_ids_before_creating_data(
    build_release_script: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, release_id: str
) -> None:
    monkeypatch.setattr(build_release_script, "PROJECT_ROOT", tmp_path)

    with pytest.raises(ValueError, match="Invalid release ID"):
        build_release_script.build_release(release_id)

    assert not (tmp_path / "data").exists()


def test_builder_preserves_existing_staging_directory(
    build_release_script: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(build_release_script, "PROJECT_ROOT", tmp_path)
    staging_dir = tmp_path / "data" / "staging" / "release-1"
    staging_dir.mkdir(parents=True)
    marker = staging_dir / "keep-me.txt"
    marker.write_text("staged data", encoding="utf-8")

    with pytest.raises(FileExistsError, match="refusing to remove or overwrite"):
        build_release_script.build_release("release-1")

    assert marker.read_text(encoding="utf-8") == "staged data"


def test_builder_returns_existing_published_release_without_modifying_it(
    build_release_script: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(build_release_script, "PROJECT_ROOT", tmp_path)
    published_dir = tmp_path / "data" / "releases" / "release-1"
    published_dir.mkdir(parents=True)
    marker = published_dir / "keep-me.txt"
    marker.write_text("published data", encoding="utf-8")

    result = build_release_script.build_release("release-1")

    assert result == published_dir
    assert marker.read_text(encoding="utf-8") == "published data"
    assert not (tmp_path / "data" / "staging" / "release-1").exists()
    assert "already published" in capsys.readouterr().out


def test_builder_cli_matches_documented_options_and_rejects_force(
    build_release_script: ModuleType,
) -> None:
    args = build_release_script._build_parser().parse_args(
        ["--release-id", "release-1", "--batch-size", "4", "--device", "cpu"]
    )

    assert (args.release_id, args.batch_size, args.device) == ("release-1", 4, "cpu")
    with pytest.raises(SystemExit):
        build_release_script._build_parser().parse_args(["--force"])


def test_documented_rollback_command_requires_a_release_id() -> None:
    args = release_cli_parser().parse_args(["release", "rollback", "release-1"])

    assert args.command == "release"
    assert args.release_command == "rollback"
    assert args.release_id == "release-1"
