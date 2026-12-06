"""Every fixture: bad ones report exactly their expected findings, good ones report nothing."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

from bash32_lint.checker import check_source
from bash32_lint.rules import RULES
from bash32_lint.runner import bash_version

FIXTURES = Path(__file__).parent / "fixtures"
BAD = sorted(FIXTURES.glob("*/bad-*.sh"))
GOOD = sorted(FIXTURES.glob("*/good*.sh"))


def _header(path: Path, key: str) -> str:
    m = re.search(rf"^# {key}: (.*)$", path.read_text(), re.MULTILINE)
    assert m, f"{path} has no {key} header"
    return m.group(1).strip()


def test_every_rule_has_bad_and_good_fixtures() -> None:
    assert {p.parent.name for p in BAD} == set(RULES)
    assert {p.parent.name for p in GOOD} == set(RULES)


@pytest.mark.parametrize("path", BAD, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_bad_fixture_reports_its_rule(path: Path) -> None:
    findings = check_source(path.read_text())
    assert [f"{f.line}:{f.col}" for f in findings] == _header(path, "expect").split()
    assert {f.rule for f in findings} == {path.parent.name}
    assert all(f"before bash {_header(path, 'min-bash')} " in f.message for f in findings)


@pytest.mark.parametrize("path", GOOD, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_good_fixture_reports_nothing(path: Path) -> None:
    assert check_source(path.read_text()) == []


def _local_bashes() -> list[str]:
    seen: dict[str, str] = {}
    for candidate in ("/bin/bash", shutil.which("bash"), "/opt/homebrew/bin/bash", "/usr/local/bin/bash"):
        if candidate and Path(candidate).exists():
            version = bash_version(candidate)
            if version:
                seen.setdefault(version, candidate)
    return sorted(seen.values())


@pytest.mark.parametrize("bash", _local_bashes() or [None])
def test_fixtures_fail_and_pass_where_their_version_says(bash: str | None) -> None:
    if bash is None:
        pytest.skip("no bash on this machine")
    script = Path(__file__).parent / "prove_fixtures.sh"
    done = subprocess.run([bash, str(script), str(FIXTURES)], capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stdout + done.stderr
