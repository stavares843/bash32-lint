"""Run the rules over one script and return its findings, suppressions applied."""

from __future__ import annotations

import bisect
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from bash32_lint.arrays import NonEmptyArrays
from bash32_lint.lexer import COMMAND_PREFIX_WORDS, IDENT, Expansion, Lexed, Token, lex
from bash32_lint.rules import RULES, TRANSFORM_VERSIONS, VARIABLE_VERSIONS

if TYPE_CHECKING:
    from collections.abc import Iterable

_ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(\[[^\]]*\])?\+?=")
_NEGATIVE_ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\[\s*-\s*[0-9$]")
_NEGATIVE_SUBSCRIPT = re.compile(r"\s*-\s*[0-9$]")
_NEGATIVE_LENGTH = re.compile(r":(?![-=+?])[^:]*:\s*-")
_SUPPRESS = re.compile(r"#\s*bash32-ignore\s+([A-Za-z0-9_,\s-]+)")
_NOUNSET_SHEBANG = re.compile(r"#!\S*(?:\s+\S+)*\s+-[A-Za-z]*u")
_PREFIX_WORDS = COMMAND_PREFIX_WORDS | {"-p"}  # time -p
_DECLARE = frozenset({"declare", "typeset", "local", "readonly"})
_ALWAYS_SET_ARRAYS = frozenset({"BASH_SOURCE", "BASH_LINENO", "BASH_VERSINFO", "PIPESTATUS", "GROUPS"})
_DEFAULTING = ("-", "=", "+", ":-", ":=", ":+")
_READ_ARG_OPTIONS = "adinNptu"


class _Report(Protocol):
    def __call__(self, offset: int, rule: str, detail: str = "", version: str = "", fix: str = "") -> None: ...


@dataclass(frozen=True)
class Finding:
    """One construct bash 3.2 does not accept, at a 1-based line and column."""

    line: int
    col: int
    rule: str
    message: str
    fix: str


class _Positions:
    def __init__(self, src: str) -> None:
        self.starts = [0] + [i + 1 for i, c in enumerate(src) if c == "\n"]

    def at(self, offset: int) -> tuple[int, int]:
        line = bisect.bisect_right(self.starts, offset)
        return line, offset - self.starts[line - 1] + 1


def check_source(src: str, ignore: Iterable[str] = ()) -> list[Finding]:
    """Every finding in ``src``, sorted by position, without suppressed or ignored rules."""
    lexed = lex(src)
    positions = _Positions(src)
    raw: list[tuple[int, str, str, str]] = []

    def report(offset: int, rule: str, detail: str = "", version: str = "", fix: str = "") -> None:
        r = RULES[rule]
        text = f"{detail}: " if detail else ""
        message = f"{text}{r.summary} before bash {version or r.version} (macOS /bin/bash is 3.2)"
        raw.append((offset, rule, message, fix or r.fix))

    _check_operators(lexed, report)
    for words in lexed.commands:
        _check_command(words, lexed.functions, report)
    nounset = _enables_nounset(src, lexed)
    _check_expansions(lexed, report, non_empty=NonEmptyArrays(src, lexed) if nounset else None)

    suppressed = _suppressions(lexed, positions, src)
    skip = set(ignore)
    findings: list[Finding] = []
    for offset, rule, message, fix in sorted(raw):
        line, col = positions.at(offset)
        if rule in skip or rule in suppressed.get(line, ()):
            continue
        findings.append(Finding(line, col, rule, message, fix))
    return findings


def _check_operators(lexed: Lexed, report: _Report) -> None:
    for tok in lexed.operators:
        if tok.text == "|&":
            report(tok.start, "pipe-stderr")
        elif tok.text == "&>>":
            report(tok.start, "append-both")
        elif tok.text in (";&", ";;&"):
            report(tok.start, "case-fallthrough", tok.text)


def _command_name(words: list[Token]) -> int:
    """Index of the command name, past reserved words, assignments and ``command``/``builtin``."""
    i = 0
    while i < len(words):
        value = words[i].value
        if (
            value in _PREFIX_WORDS
            or (value is not None and _ASSIGNMENT.match(value))
            or (words[i].value is None and _ASSIGNMENT.match(words[i].text))
            or (value in ("command", "builtin") and i + 1 < len(words) and words[i + 1].value not in ("-v", "-V"))
        ):
            i += 1
        else:
            return i
    return i


def _options(args: list[Token]) -> list[tuple[Token, str]]:
    """The leading option words with their values, up to the first operand or ``--``."""
    opts: list[tuple[Token, str]] = []
    for tok in args:
        value = tok.value
        if value is None or value in {"--", "-", "+"} or not value.startswith(("-", "+")):
            break
        opts.append((tok, value))
    return opts


def _check_command(words: list[Token], functions: set[str], report: _Report) -> None:
    i = _command_name(words)
    for tok in words[:i]:
        if _NEGATIVE_ASSIGNMENT.match(tok.text):
            report(tok.start, "negative-index", tok.text.split("=")[0], "4.3")
    if i >= len(words):
        return
    name = words[i].value
    args = words[i + 1 :]
    if name is None or name in functions:
        return
    if name == "[[" or name in ("[", "test"):
        _check_test_v(words[i:], report)
    elif name in _DECLARE:
        for opt, value in _options(args):
            if "A" in value:
                report(opt.start, "assoc-array", f"{name} {value}")
            if "n" in value and name != "readonly":
                report(opt.start, "nameref", f"{name} {value}")
        for tok in args:
            if _NEGATIVE_ASSIGNMENT.match(tok.text):
                report(tok.start, "negative-index", tok.text.split("=")[0], "4.3")
    elif name in ("mapfile", "readarray", "coproc"):
        report(words[i].start, "coproc" if name == "coproc" else "mapfile", name)
    elif name == "printf":
        _check_printf(args, report)
    elif name == "shopt":
        _check_shopt(args, report)
    elif name == "wait":
        for opt, value in _options(args):
            if "n" in value:
                report(opt.start, "wait-n")
    elif name == "read":
        _check_read(args, report)


def _check_test_v(words: list[Token], report: _Report) -> None:
    before = ("[[", "[", "test", "!", "&&", "||", "(", "-a", "-o")
    for prev, tok in zip(words, words[1:]):
        if tok.value == "-v" and prev.text in before:
            report(tok.start, "test-v", f"{words[0].text} -v")


def _check_printf(args: list[Token], report: _Report) -> None:
    for j, (opt, value) in enumerate(_options(args)):
        if value == "-v" and j + 1 < len(args):
            target = args[j + 1].value
            if target and "[" in target:
                report(args[j + 1].start, "printf-v-array", f"printf -v {target}")
            return
        if value.startswith("-v") and "[" in value:
            report(opt.start, "printf-v-array", f"printf {value}")
            return


def _check_shopt(args: list[Token], report: _Report) -> None:
    opts = _options(args)
    if any("q" in value for _, value in opts):
        return
    for tok in args[len(opts) :]:
        if tok.value in ("globstar", "lastpipe"):
            report(tok.start, tok.value, f"shopt {tok.value}")


def _check_read(args: list[Token], report: _Report) -> None:
    j = 0
    while j < len(args):
        value = args[j].value
        if value is None or not value.startswith("-") or value in {"--", "-"}:
            return
        k = 1
        while k < len(value):
            letter = value[k]
            if letter == "i":
                report(args[j].start, "read-i")
                return
            if letter in _READ_ARG_OPTIONS:
                if k == len(value) - 1:
                    j += 1
                break
            k += 1
        j += 1


def _check_expansions(lexed: Lexed, report: _Report, *, non_empty: NonEmptyArrays | None) -> None:
    for exp in lexed.expansions:
        _check_expansion(exp, report, non_empty=non_empty)
    for arith in lexed.arith_names:
        if arith.name in VARIABLE_VERSIONS:
            report(arith.start, "new-variables", arith.name, VARIABLE_VERSIONS[arith.name])


def _check_expansion(exp: Expansion, report: _Report, *, non_empty: NonEmptyArrays | None) -> None:
    rest = exp.rest
    shown = f"${{{exp.prefix}{exp.name}{'' if exp.subscript is None else f'[{exp.subscript}]'}{rest}}}"
    if exp.name in VARIABLE_VERSIONS and not rest.startswith(_DEFAULTING) and not exp.prefix:
        report(exp.start, "new-variables", exp.name, VARIABLE_VERSIONS[exp.name])
    if not exp.braced:
        return
    if rest[:1] in ("^", ","):
        report(exp.start, "case-modification", shown)
    elif rest[:1] == "@" and rest[1:2] in TRANSFORM_VERSIONS:
        report(exp.start, "param-transform", shown, TRANSFORM_VERSIONS[rest[1:2]])
    if exp.subscript is not None and exp.prefix != "!" and _NEGATIVE_SUBSCRIPT.match(exp.subscript):
        report(exp.start, "negative-index", shown, "4.2")
    if exp.subscript not in ("@", "*") and exp.name not in ("@", "*") and _NEGATIVE_LENGTH.match(rest):
        report(exp.start, "negative-length", shown)
    if (
        non_empty is not None
        and exp.subscript in ("@", "*")
        and not exp.prefix
        and (rest == "" or rest.startswith(("?", ":?")))
        and exp.name not in exp.guarded
        and exp.name not in _ALWAYS_SET_ARRAYS
        and IDENT.fullmatch(exp.name)
        and not non_empty(exp)
    ):
        ref = f"${{{exp.name}[{exp.subscript}]}}"
        fix = (
            f'${{{exp.name}[{exp.subscript}]+"{ref}"}}'
            if exp.alone_in_quotes
            else f"${{{exp.name}[{exp.subscript}]+{ref}}}"
        )
        report(exp.start, "empty-array-nounset", ref, fix=fix)


def _enables_nounset(src: str, lexed: Lexed) -> bool:
    if _NOUNSET_SHEBANG.match(src.split("\n", 1)[0]):
        return True
    for words in lexed.commands:
        i = _command_name(words)
        if i >= len(words) or words[i].value != "set":
            continue
        args = [w.value or "" for w in words[i + 1 :]]
        for j, arg in enumerate(args):
            if arg == "--":
                break
            if arg.startswith("-") and not arg.startswith("--") and "u" in arg.lstrip("-").split("o")[0]:
                return True
            if arg.startswith("-") and "o" in arg and j + 1 < len(args) and args[j + 1] == "nounset":
                return True
    return False


def _suppressions(lexed: Lexed, positions: _Positions, src: str) -> dict[int, set[str]]:
    out: dict[int, set[str]] = {}
    for comment in lexed.comments:
        m = _SUPPRESS.search(comment.text)
        if not m:
            continue
        rules = {r for r in re.split(r"[,\s]+", m.group(1)) if r}
        line, _ = positions.at(comment.start)
        out.setdefault(line, set()).update(rules)
        if not src[positions.starts[line - 1] : comment.start].strip():
            out.setdefault(line + 1, set()).update(rules)
    return out
