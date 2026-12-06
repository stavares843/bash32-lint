"""The dynamic run: finding a bash 3.2, the container command, and real runs where bash 3.2 exists."""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from bash32_lint import runner
from bash32_lint.cli import main
from bash32_lint.runner import (
    RunnerError,
    Target,
    build_command,
    docker_command,
    find_local_bash32,
    syntax_commands,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

FIXTURES = Path(__file__).parent / "fixtures"
LOCAL_32 = find_local_bash32(None, os.environ)


def fake_bash(tmp_path: Path, version: str) -> str:
    path = tmp_path / f"bash-{version}"
    path.write_text(f"#!/bin/sh\necho {version}\n")
    path.chmod(0o755)
    return str(path)


def test_explicit_bash_must_be_32(tmp_path: Path) -> None:
    assert find_local_bash32(fake_bash(tmp_path, "3.2"), {}) == str(tmp_path / "bash-3.2")
    with pytest.raises(RunnerError, match=r"is not bash 3\.2"):
        find_local_bash32(fake_bash(tmp_path, "5.2"), {})


def test_bash32_variable_is_tried_before_the_system_bash(tmp_path: Path) -> None:
    fake = fake_bash(tmp_path, "3.2")
    assert find_local_bash32(None, {"BASH32": fake}) == fake


def test_docker_command_mounts_the_working_directory() -> None:
    cwd = Path("/work/repo")
    assert docker_command("bash:3.2", cwd, ["t.sh", "x"], tty=False, user="1:2") == [
        "docker", "run", "--rm", "-i", "--user", "1:2",
        "-v", "/work/repo:/work/repo", "-w", "/work/repo", "bash:3.2", "bash", "t.sh", "x",
    ]  # fmt: skip


def no_local_bash(_explicit: str | None, _env: Mapping[str, str]) -> None:
    return None


def which_anything(name: str) -> str:
    return f"/usr/bin/{name}"


def which_nothing(_name: str) -> None:
    return None


def test_falls_back_to_docker_without_a_local_bash32(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(runner, "find_local_bash32", no_local_bash)
    monkeypatch.setattr(runner.shutil, "which", which_anything)
    cmd = build_command("t.sh", ["a"], Target(tmp_path, {}))
    assert cmd[:2] == ["docker", "run"]
    assert cmd[-4:] == ["bash:3.2", "bash", "t.sh", "a"]


def test_docker_refuses_a_script_outside_the_mount(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(runner.shutil, "which", which_anything)
    with pytest.raises(RunnerError, match="outside"):
        build_command("../t.sh", [], Target(tmp_path, {}, use_docker=True))


def test_no_bash32_and_no_docker_is_an_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(runner, "find_local_bash32", no_local_bash)
    monkeypatch.setattr(runner.shutil, "which", which_nothing)
    with pytest.raises(RunnerError, match="docker is not on PATH"):
        syntax_commands(["t.sh"], Target(tmp_path, {}))


def test_run_without_any_bash32_exits_2(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(runner, "find_local_bash32", no_local_bash)
    monkeypatch.setattr(runner.shutil, "which", which_nothing)
    assert main(["run", "t.sh"]) == 2
    assert "no local bash 3.2" in capsys.readouterr().err


needs_local_32 = pytest.mark.skipif(LOCAL_32 is None, reason="no local bash 3.2")


@needs_local_32
def test_run_fails_a_bad_fixture_and_passes_a_good_one(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(FIXTURES / "mapfile")
    assert main(["run", "bad-mapfile.sh"]) != 0
    assert main(["run", "good.sh"]) == 0


@needs_local_32
def test_syntax_only_catches_parse_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(FIXTURES)
    assert main(["run", "--syntax-only", "pipe-stderr/bad-pipe.sh", "pipe-stderr/good.sh"]) != 0
    assert main(["run", "--syntax-only", "pipe-stderr/good.sh", "mapfile/bad-mapfile.sh"]) == 0
