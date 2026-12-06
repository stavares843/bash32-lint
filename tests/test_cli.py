"""The command line: exit codes, output formats, file discovery and the rules list."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from bash32_lint.cli import main
from bash32_lint.rules import RULES

if TYPE_CHECKING:
    import pytest

FIXTURES = Path(__file__).parent / "fixtures"


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def test_findings_exit_1_with_file_line_col_rule_and_fix(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    script = write(tmp_path / "a.sh", "echo ok\ndeclare -A m\n")
    assert main(["check", str(script)]) == 1
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith(f"{script}:2:9: assoc-array declare -A: ")
    assert "before bash 4.0" in out[0]
    assert out[1].startswith("    fix: ")


def test_clean_script_exits_0(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["check", str(write(tmp_path / "a.sh", "echo ok\n"))]) == 0
    assert capsys.readouterr().out == ""


def test_github_format_writes_annotations(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    script = write(tmp_path / "a.sh", "x=${v,,}\n")
    assert main(["check", "--format", "github", str(script)]) == 1
    line = capsys.readouterr().out.strip()
    assert line.startswith("::error file=")
    assert ",line=1,col=3,title=bash32-lint case-modification::" in line


def test_ignore_skips_rules_and_rejects_unknown_ones(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    script = write(tmp_path / "a.sh", "declare -A m; mapfile x\n")
    assert main(["check", "--ignore", "assoc-array,mapfile", str(script)]) == 0
    assert main(["check", "--ignore", "no-such-rule", str(script)]) == 2
    assert "unknown rule" in capsys.readouterr().err


def test_directory_walk_picks_shell_scripts_only(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bad = "mapfile x\n"
    write(tmp_path / "a.sh", bad)
    write(tmp_path / "b.bash", bad)
    write(tmp_path / "bin" / "tool", "#!/usr/bin/env bash\n" + bad)
    write(tmp_path / "bin" / "zsh-tool.sh", "#!/bin/zsh\n" + bad)
    write(tmp_path / "notes.txt", bad)
    write(tmp_path / ".git" / "hook.sh", bad)
    assert main(["check", str(tmp_path)]) == 1
    paths = {line.split(":")[0] for line in capsys.readouterr().out.splitlines() if not line.startswith(" ")}
    assert paths == {str(tmp_path / "a.sh"), str(tmp_path / "b.bash"), str(tmp_path / "bin" / "tool")}


def test_file_named_explicitly_is_checked_without_extension(tmp_path: Path) -> None:
    assert main(["check", str(write(tmp_path / "script", "coproc x\n"))]) == 1


def test_missing_path_exits_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["check", str(tmp_path / "missing.sh")]) == 2
    assert "no such file or directory" in capsys.readouterr().err


def test_rules_lists_every_rule_with_its_version(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["rules"]) == 0
    out = capsys.readouterr().out
    for rule in RULES.values():
        assert rule.id in out
        assert f"bash {rule.version}+" in out


def test_fixture_directory_reports_every_bad_file(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["check", str(FIXTURES)]) == 1
    out = capsys.readouterr().out
    reported = {line.split(":")[0] for line in out.splitlines() if not line.startswith(" ")}
    assert reported == {str(p) for p in FIXTURES.glob("*/bad-*.sh")}
