"""The ``bash32-lint`` command line: ``check``, ``run`` and ``rules``."""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from bash32_lint import __version__
from bash32_lint.checker import Finding, check_source
from bash32_lint.rules import RULES
from bash32_lint.runner import DEFAULT_IMAGE, RunnerError, Target, build_command, syntax_commands

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

_SHEBANG = re.compile(r"#!\s*(\S+)(?:\s+(\S+))?")
_OTHER_SHELLS = frozenset({"zsh", "ksh", "mksh", "fish", "dash", "ash", "csh", "tcsh"})
_SKIP_DIRS = frozenset({".git", ".hg", ".svn", "node_modules", ".venv", "venv", "__pycache__"})


def _interpreter(head: str) -> str | None:
    m = _SHEBANG.match(head)
    if not m:
        return None
    program = Path(m.group(1)).name
    return Path(m.group(2)).name if program == "env" and m.group(2) else program


def _wanted(path: Path, *, explicit: bool) -> bool:
    try:
        with path.open(encoding="utf-8", errors="replace") as f:
            head = f.readline()
    except OSError:
        return False
    shell = _interpreter(head)
    if shell in _OTHER_SHELLS:
        return False
    return explicit or path.suffix in (".sh", ".bash") or shell in ("bash", "sh")


def iter_scripts(paths: Sequence[str]) -> Iterator[Path]:
    """The scripts to check: each file named, and the shell scripts under each directory."""
    for name in paths:
        path = Path(name)
        if path.is_dir():
            for root, dirs, files in os.walk(path):
                dirs[:] = sorted(d for d in dirs if d not in _SKIP_DIRS)
                for file in sorted(files):
                    candidate = Path(root) / file
                    if _wanted(candidate, explicit=False):
                        yield candidate
        elif _wanted(path, explicit=True):
            yield path


def _escape(text: str, *, prop: bool = False) -> str:
    text = text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    return text.replace(":", "%3A").replace(",", "%2C") if prop else text


def format_finding(path: Path, finding: Finding, fmt: str) -> str:
    """One finding as text (``file:line:col: rule message`` plus the fix) or a GitHub annotation."""
    if fmt == "github":
        props = f"file={_escape(str(path), prop=True)},line={finding.line},col={finding.col}"
        title = _escape(f"bash32-lint {finding.rule}", prop=True)
        return f"::error {props},title={title}::{_escape(finding.message)}. Fix: {_escape(finding.fix)}"
    return f"{path}:{finding.line}:{finding.col}: {finding.rule} {finding.message}\n    fix: {finding.fix}"


def _check(args: argparse.Namespace) -> int:
    ignore = {r for chunk in args.ignore for r in chunk.split(",") if r}
    unknown = ignore - RULES.keys()
    if unknown:
        print(f"bash32-lint: unknown rule(s): {', '.join(sorted(unknown))}", file=sys.stderr)
        return 2
    missing = [name for name in args.paths if not Path(name).exists()]
    if missing:
        print(f"bash32-lint: no such file or directory: {', '.join(missing)}", file=sys.stderr)
        return 2
    total = 0
    for path in iter_scripts(args.paths):
        try:
            src = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            print(f"bash32-lint: {path}: {exc.strerror}", file=sys.stderr)
            return 2
        for finding in check_source(src, ignore):
            print(format_finding(path, finding, args.format))
            total += 1
    if total and args.format == "text":
        sys.stdout.flush()
        print(f"{total} finding(s)", file=sys.stderr)
    return 1 if total else 0


def _run(args: argparse.Namespace) -> int:
    target = Target(Path.cwd().resolve(), os.environ, args.bash, args.docker, args.image)
    try:
        if args.syntax_only:
            commands = syntax_commands([args.script, *args.args], target)
        else:
            commands = [build_command(args.script, args.args, target)]
    except RunnerError as exc:
        print(f"bash32-lint: {exc}", file=sys.stderr)
        return 2
    rc = 0
    for cmd in commands:
        rc = max(rc, subprocess.run(cmd, check=False).returncode)  # noqa: S603
    return rc


def _rules(_: argparse.Namespace) -> int:
    for rule in RULES.values():
        print(f"{rule.id:<20} bash {rule.version}+  {rule.summary}")
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="bash32-lint", description=__doc__)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("check", help="statically scan scripts for constructs bash 3.2 rejects")
    check.add_argument("paths", nargs="+", help="scripts, or directories to search for *.sh, *.bash and bash shebangs")
    check.add_argument("--ignore", action="append", default=[], metavar="RULE[,RULE]", help="skip these rules")
    check.add_argument("--format", choices=("text", "github"), default="text")
    check.set_defaults(func=_check)

    run = sub.add_parser("run", help="run a script under a real bash 3.2 (local binary, else the bash:3.2 image)")
    run.add_argument("--bash", help="path to a bash 3.2 binary (default: $BASH32, /bin/bash, bash on PATH)")
    run.add_argument("--docker", action="store_true", help="always use the container, even with a local bash 3.2")
    run.add_argument("--image", default=DEFAULT_IMAGE, help=f"container image (default: {DEFAULT_IMAGE})")
    run.add_argument("--syntax-only", action="store_true", help="only parse each file with bash -n")
    run.add_argument("script")
    run.add_argument("args", nargs=argparse.REMAINDER)
    run.set_defaults(func=_run)

    rules = sub.add_parser("rules", help="list the rules")
    rules.set_defaults(func=_rules)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run on ``argv`` (default ``sys.argv[1:]``) and return the exit status instead of exiting.

    ``check`` returns 1 on findings and 2 on an unknown rule or a missing or unreadable file; ``run`` returns the
    script's status, or 2 when no bash 3.2 can run it. A malformed command line still exits 2 through argparse.
    """
    args = _build_parser().parse_args(argv)
    return args.func(args)
