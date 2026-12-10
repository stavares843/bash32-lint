"""Which ``"${arr[@]}"`` expansions cannot meet an empty array, so ``set -u`` cannot abort them on bash 3.2.

Two cases are recognised, and anything else is left to the rule:

- every assignment to the array in the file gives it at least one element that always expands to a word,
  such as ``arr=(a "$b")``; one of them runs before the use, in a block that also holds the use, and not
  after ``&&``, ``||`` or in a pipe; and the name appears nowhere else (no ``unset``, ``read -a``,
  ``mapfile``, ``arr=()``, ``arr=($x)``);
- the use is in the ``then`` branch of an ``if [[ ${#arr[@]} -gt 0 ]]``, and the array is not assigned or
  named between the test and the use.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from bash32_lint.lexer import Expansion, Lexed

_ARRAY_ASSIGNMENT = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)(\+?)=\((.*)\)", re.DOTALL)
_ELEMENT = re.compile(r"""(?:'[^']*'|"(?:[^"\\]|\\.)*"|\\.|[^\s'"\\])+""")
_QUOTED = re.compile(r"""'[^']*'|"(?:[^"\\]|\\.)*\"""")


@dataclass(frozen=True)
class _Assignment:
    start: int
    append: bool
    certain: bool
    unconditional: bool


def _always_a_word(element: str) -> bool:
    if "$" in element and "@" in element:
        return False  # "$@" and "${a[@]}" can expand to nothing
    unquoted = _QUOTED.sub("", element)
    if any(c in unquoted for c in "*?["):
        return False  # a glob can expand to nothing under nullglob
    return unquoted != element or "$" not in unquoted


def _has_a_certain_element(inner: str) -> bool:
    if "$(" in inner or "`" in inner or "#" in inner:
        return False
    return any(_always_a_word(e) for e in _ELEMENT.findall(inner))


class NonEmptyArrays:
    """Answers, for one script, whether an array expansion is known to have elements."""

    def __init__(self, src: str, lexed: Lexed) -> None:
        """Collect every compound array assignment in ``src``."""
        self.src = src
        self.lexed = lexed
        self.assignments: dict[str, list[_Assignment]] = {}
        for words in lexed.commands:
            for tok in words:
                m = _ARRAY_ASSIGNMENT.fullmatch(tok.text)
                if m and tok.kind == "word":
                    self.assignments.setdefault(m.group(1), []).append(
                        _Assignment(
                            tok.start,
                            m.group(2) == "+",
                            _has_a_certain_element(m.group(3)),
                            self._unconditional(words[0].start, words[-1].end),
                        )
                    )
        self.mentions: dict[str, list[int]] = {}

    def __call__(self, exp: Expansion) -> bool:
        """True when ``exp`` cannot meet an empty array."""
        return self._always_assigned(exp) or self._tested_non_empty(exp)

    def _always_assigned(self, exp: Expansion) -> bool:
        assignments = self.assignments.get(exp.name, [])
        if self._other_mentions(exp.name) or not all(a.certain or a.append for a in assignments):
            return False
        return any(
            a.certain and a.unconditional and a.start < exp.start and self._runs_before(a.start, exp.start)
            for a in assignments
        )

    def _tested_non_empty(self, exp: Expansion) -> bool:
        between = self._other_mentions(exp.name) + [a.start for a in self.assignments.get(exp.name, []) if not a.append]
        return any(
            b.kind == "then"
            and exp.name in b.non_empty
            and b.start < exp.start < b.end
            and not any(b.start < m < exp.start for m in between)
            for b in self.lexed.blocks
        )

    def _runs_before(self, assigned: int, used: int) -> bool:
        # A case is one block for all its branches, so an assignment in one branch says nothing about another.
        return all(
            b.kind != "case" and b.start <= used < b.end for b in self.lexed.blocks if b.start <= assigned < b.end
        )

    def _unconditional(self, start: int, end: int) -> bool:
        before = re.sub(r"(?:\s|\\\n)+$", "", self.src[:start])
        after = self.src[end:].lstrip(" \t")
        if before.endswith(("&&", "||", "|", "!")):
            return False
        return not (after.startswith("|") and not after.startswith("||")) and not (
            after.startswith("&") and not after.startswith(("&&", "&>"))
        )

    def _other_mentions(self, name: str) -> list[int]:
        if name not in self.mentions:
            self.mentions[name] = self._find_other_mentions(name)
        return self.mentions[name]

    def _find_other_mentions(self, name: str) -> list[int]:
        known = {a.start for a in self.assignments.get(name, [])}
        for exp in self.lexed.expansions:
            if exp.name == name:
                known.add(exp.start + (2 if exp.braced else 1) + len(exp.prefix))
        comments = [(c.start, c.start + len(c.text)) for c in self.lexed.comments]
        return [
            m.start()
            for m in re.finditer(rf"(?<![A-Za-z0-9_]){re.escape(name)}(?![A-Za-z0-9_])", self.src)
            if m.start() not in known and not any(s <= m.start() < e for s, e in comments)
        ]
