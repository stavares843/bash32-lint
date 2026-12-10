"""A bash tokenizer: words, operators, comments, heredocs and expansions, grouped into simple commands.

It does not build a full syntax tree. It knows enough of the grammar to tell code from text: single and
double quotes, ANSI-C strings, comments, heredoc bodies (expanded or literal), command and process
substitutions, arithmetic, ``[[ ]]``, ``case`` patterns and compound array assignments.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_SPECIAL_PARAMS = "@*#?$!-"
_METACHARS = frozenset(" \t\n;&|<>()")
_OPERATORS = (
    ";;&", ";;", ";&", ";", "&&", "&>>", "&>", "&", "||", "|&", "|",
    "<<<", "<<-", "<<", "<&", "<>", "<", ">>", ">&", ">|", ">",
)  # fmt: skip
_REDIRECTS = frozenset({"&>>", "&>", "<<<", "<&", "<>", "<", ">>", ">&", ">|", ">", "<<", "<<-"})
_CASE_ENDS = frozenset({";;", ";&", ";;&"})
# Reserved words after which the next word is still a command name.
COMMAND_PREFIX_WORDS = frozenset({"if", "then", "elif", "else", "do", "while", "until", "!", "{", "}", "time"})
_LOOPS = frozenset({"while", "until", "for", "select"})
_LENGTH = r'"?\$\{#([A-Za-z_][A-Za-z0-9_]*)\[[@*]\]\}"?'
_TEST_NON_EMPTY = re.compile(rf"(?:\[\[|\[|test) {_LENGTH} (?:-gt 0|-ne 0|-ge 1)(?: \]\]| \])?")
_ARITH_NON_EMPTY = re.compile(rf"\(\(\s*{_LENGTH}\s*(?:(?:>|!=)\s*0|>=\s*1)?\s*\)\)")


@dataclass(frozen=True)
class Token:
    """A word or operator. ``value`` is a word's text with quoting removed, or None when it expands."""

    kind: str
    text: str
    start: int
    end: int
    value: str | None = None


@dataclass(frozen=True)
class Expansion:
    """A parameter expansion: ``$name``, ``${name}``, ``${#name}``, ``${name[sub]op...}``."""

    start: int
    end: int
    name: str
    braced: bool
    prefix: str = ""
    subscript: str | None = None
    rest: str = ""
    guarded: frozenset[str] = frozenset()
    alone_in_quotes: bool = False


@dataclass(frozen=True)
class Comment:
    """A comment, from its ``#`` to the end of the line."""

    start: int
    text: str


@dataclass(frozen=True)
class ArithName:
    """A variable named without ``$`` inside arithmetic."""

    start: int
    name: str


@dataclass(frozen=True)
class Block:
    """A compound command, function body or subshell, from its opening word to its closing one.

    ``kind`` is if, then, else, loop, case, group, fn or subshell. A ``then`` block whose ``if`` or ``elif``
    tests that arrays have elements, such as ``[[ ${#a[@]} -gt 0 ]]``, names them in ``non_empty``.
    """

    kind: str
    start: int
    end: int
    non_empty: frozenset[str] = frozenset()


@dataclass
class Lexed:
    """Everything the checks look at, with offsets into the source."""

    commands: list[list[Token]] = field(default_factory=list[list[Token]])
    operators: list[Token] = field(default_factory=list[Token])
    expansions: list[Expansion] = field(default_factory=list[Expansion])
    comments: list[Comment] = field(default_factory=list[Comment])
    arith_names: list[ArithName] = field(default_factory=list[ArithName])
    functions: set[str] = field(default_factory=set[str])
    blocks: list[Block] = field(default_factory=list[Block])


@dataclass
class _Ctx:
    stop: str
    cur: list[Token] = field(default_factory=list[Token])
    cmd_start: bool = True
    parens: int = 0
    dbracket: bool = False
    case: list[str] = field(default_factory=list[str])
    redirect: str = ""
    function_next: bool = False
    last: list[Token] = field(default_factory=list[Token])
    ended: int = 0
    condition_at: int = -1


@dataclass
class _Heredoc:
    delimiter: str
    strip_tabs: bool
    quoted: bool


def lex(src: str) -> Lexed:
    """Tokenize ``src``. Unclosed quotes, substitutions and heredocs run to the end of the input instead of failing."""
    lexer = _Lexer(src)
    lexer.commands("")
    return lexer.out


class _Lexer:
    def __init__(self, src: str) -> None:
        self.src = src
        self.pos: int = 0
        self.end: int = len(src)
        self.out = Lexed()
        self.heredocs: list[_Heredoc] = []
        self.guard: frozenset[str] = frozenset()
        self.in_backtick: int = 0
        self.open_blocks: list[tuple[str, int, frozenset[str]]] = []
        self.function_body_next: bool = False

    def peek(self, offset: int = 0) -> str:
        i = self.pos + offset
        return self.src[i] if i < self.end else ""

    def _open(self, kind: str, start: int, non_empty: frozenset[str] = frozenset()) -> None:
        self.open_blocks.append((kind, start, non_empty))

    def _close(self, *kinds: str) -> None:
        if self.open_blocks and self.open_blocks[-1][0] in kinds:
            kind, start, non_empty = self.open_blocks.pop()
            self.out.blocks.append(Block(kind, start, self.pos, non_empty))

    def commands(self, stop: str) -> None:
        """Lex commands until ``stop`` closes the current level, or to the end of the input."""
        ctx = _Ctx(stop)
        depth = len(self.open_blocks)
        if stop:
            self._open("subshell", self.pos)
        try:
            self._commands(ctx, stop)
        finally:
            while len(self.open_blocks) > depth:
                self._close(self.open_blocks[-1][0])

    def _commands(self, ctx: _Ctx, stop: str) -> None:
        while self.pos < self.end:
            before = self.pos
            c = self.src[self.pos]
            if c == "`" and self.in_backtick:
                # Inside backticks the first unescaped backtick closes every level opened since.
                if stop == "`":
                    self.pos += 1
                break
            if c in " \t":
                self.pos += 1
            elif c == "\\" and self.peek(1) == "\n":
                self.pos += 2
            elif c == "\n":
                self.pos += 1
                if not ctx.dbracket:
                    self._end_command(ctx)
                self._read_heredocs()
            elif c == "#":
                self._comment()
            elif stop and c == stop and self._closes(ctx):
                self.pos += 1
                break
            elif c in "()" or (c in ";&|<>" and not (c in "<>" and self.peek(1) == "(")):
                self._operator(ctx)
            else:
                self._word(ctx)
            if self.pos == before:
                raise RuntimeError(f"lexer made no progress at offset {before}")
        self._end_command(ctx)

    def _closes(self, ctx: _Ctx) -> bool:
        return ctx.parens == 0 and not ctx.dbracket and not (ctx.case and ctx.case[-1] == "pattern")

    def _end_command(self, ctx: _Ctx) -> None:
        if ctx.cur:
            self.out.commands.append(ctx.cur)
            ctx.last = ctx.cur
            ctx.ended += 1
            ctx.cur = []
        ctx.cmd_start = True
        ctx.redirect = ""

    def _comment(self) -> None:
        eol = self.src.find("\n", self.pos, self.end)
        eol = self.end if eol < 0 else eol
        self.out.comments.append(Comment(self.pos, self.src[self.pos : eol]))
        self.pos = eol

    def _operator(self, ctx: _Ctx) -> None:
        start = self.pos
        c = self.src[start]
        if c == "(" and self.peek(1) == "(" and not ctx.dbracket and self._arith_command(ctx):
            self.pos += 2
            self._arith()
            ctx.cur.append(Token("arith", self.src[start : self.pos], start, self.pos))
            ctx.cmd_start = False
            return
        op = c if c in "()" else next(o for o in _OPERATORS if self.src.startswith(o, start))
        self.pos += len(op)
        tok = Token("op", op, start, self.pos)
        self.out.operators.append(tok)
        if ctx.dbracket:
            ctx.cur.append(tok)
            return
        if op in "()":
            self._paren(ctx, op)
            return
        if op in _REDIRECTS:
            ctx.redirect = op
            return
        if op in _CASE_ENDS and ctx.case and ctx.case[-1] == "body":
            ctx.case[-1] = "pattern"
        self._end_command(ctx)

    def _arith_command(self, ctx: _Ctx) -> bool:
        return ctx.cmd_start or bool(ctx.cur and ctx.cur[-1].value == "for")

    def _paren(self, ctx: _Ctx, op: str) -> None:
        if ctx.case and ctx.case[-1] == "pattern":
            if op == ")":
                ctx.case[-1] = "body"
                ctx.cmd_start = True
            return
        if op == "(" and ctx.cur and not ctx.cmd_start and self._next_nonblank() == ")":
            name = ctx.cur[-1].value
            if name:
                self.out.functions.add(name)
                self.function_body_next = True
            self.pos = self.src.index(")", self.pos) + 1
            self._end_command(ctx)
            return
        if op == "(":
            ctx.parens += 1
            self._open("subshell", self.pos - 1)
        elif ctx.parens:
            ctx.parens -= 1
            self._close("subshell")
        self._end_command(ctx)

    def _next_nonblank(self) -> str:
        i = self.pos
        while i < self.end and self.src[i] in " \t":
            i += 1
        return self.src[i] if i < self.end else ""

    def _word(self, ctx: _Ctx) -> None:
        start = self.pos
        regex = ctx.dbracket and bool(ctx.cur) and ctx.cur[-1].text == "=~"
        value = self._scan_word(regex=regex)
        tok = Token("word", self.src[start : self.pos], start, self.pos, value)
        if value is not None and value.isdigit() and self.peek() in ("<", ">"):
            return
        if ctx.redirect:
            if ctx.redirect in ("<<", "<<-"):
                self._queue_heredoc(tok.text, strip_tabs=ctx.redirect == "<<-")
            ctx.redirect = ""
            return
        if self._case_word(ctx, value, start):
            return
        body_next, self.function_body_next = self.function_body_next, False
        if body_next and value == "{":
            self._open("fn", start)
        elif ctx.cmd_start and value is not None:
            self._structure(ctx, value, start)
        if ctx.function_next:
            ctx.function_next = False
            if value:
                self.out.functions.add(value)
                self.function_body_next = True
        if ctx.cmd_start:
            if value == "[[":
                ctx.dbracket = True
            elif value == "function":
                ctx.function_next = True
        elif ctx.dbracket and value == "]]":
            ctx.dbracket = False
        ctx.cur.append(tok)
        ctx.cmd_start = ctx.cmd_start and value in COMMAND_PREFIX_WORDS

    def _case_word(self, ctx: _Ctx, value: str | None, start: int) -> bool:
        state = ctx.case[-1] if ctx.case else ""
        if state == "subject":
            ctx.case[-1] = "in"
            return True
        if state == "in":
            ctx.case[-1] = "pattern"
            return True
        if state == "pattern":
            if value == "esac":
                ctx.case.pop()
                self._close("case")
                ctx.cmd_start = False
            return True
        if ctx.cmd_start and value == "esac" and ctx.case:
            ctx.case.pop()
            self._close("case")
            self._end_command(ctx)
            ctx.cmd_start = False
            return True
        if ctx.cmd_start and value == "case":
            self._end_command(ctx)
            ctx.case.append("subject")
            self._open("case", start)
            return True
        return False

    def _structure(self, ctx: _Ctx, word: str, start: int) -> None:
        if word == "if":
            self._open("if", start)
            ctx.condition_at = ctx.ended
        elif word == "elif":
            self._close("then")
            ctx.condition_at = ctx.ended
        elif word == "then":
            single = ctx.ended == ctx.condition_at + 1
            self._open("then", start, _non_empty_tested(ctx.last) if single else frozenset())
        elif word == "else":
            self._close("then")
            self._open("else", start)
        elif word == "fi":
            self._close("then", "else")
            self._close("if")
        elif word in _LOOPS:
            self._open("loop", start)
        elif word == "done":
            self._close("loop")
        elif word == "{":
            self._open("group", start)
        elif word == "}":
            self._close("group", "fn")

    def _scan_word(self, *, regex: bool = False) -> str | None:
        """Advance over one word. Returns its unquoted text, or None when it holds an expansion."""
        start = self.pos
        parts: list[str] = []
        dynamic = False
        depth = 0
        while self._more():
            c = self.src[self.pos]
            nxt = self.peek(1)
            if c == "\\":
                if nxt != "\n":
                    parts.append(nxt)
                self.pos += 2
            elif c == "'":
                close = self._find("'", self.pos + 1)
                parts.append(self.src[self.pos + 1 : close])
                self.pos = close + 1
            elif c == '"':
                dynamic |= self._dq(parts)
            elif c == "$" and nxt == "'":
                self._ansi_c()
                dynamic = True
            elif c == "$" and nxt == '"':
                self.pos += 1
                dynamic |= self._dq(parts)
            elif c == "$":
                if self._dollar(quoted=False):
                    dynamic = True
                else:
                    parts.append(c)
                    self.pos += 1
            elif c == "`":
                self._backtick()
                dynamic = True
            elif c in "<>" and nxt == "(" and self.pos == start:
                self.pos += 2
                self.commands(")")
                dynamic = True
            elif c == "=" and nxt == "(" and IDENT.fullmatch(self.src[start : self.pos].rstrip("+")):
                self.pos += 2
                self._array_elements()
                dynamic = True
            elif c in "@!+*?" and nxt == "(" and not regex:
                parts.append(self._balanced_parens())
            elif regex and c in "()|<>" and (c != ")" or depth):
                depth += {"(": 1, ")": -1}.get(c, 0)
                parts.append(c)
                self.pos += 1
            elif c in _METACHARS:
                break
            else:
                parts.append(c)
                self.pos += 1
        return None if dynamic else "".join(parts)

    def _more(self) -> bool:
        """True while input is left and the next character does not close an enclosing backtick."""
        return self.pos < self.end and not (self.in_backtick and self.src[self.pos] == "`")

    def _find(self, char: str, start: int) -> int:
        i = self.src.find(char, start, self.end)
        return self.end - 1 if i < 0 else i

    def _ansi_c(self) -> None:
        self.pos += 2
        while self.pos < self.end and self.src[self.pos] != "'":
            self.pos += 2 if self.src[self.pos] == "\\" else 1
        self.pos += 1

    def _balanced_parens(self) -> str:
        start = self.pos
        self.pos += 2
        depth = 1
        while self.pos < self.end and depth:
            c = self.src[self.pos]
            if c == "\\":
                self.pos += 1
            elif c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
            self.pos += 1
        return self.src[start : self.pos]

    def _array_elements(self) -> None:
        while self._more():
            c = self.src[self.pos]
            if c in " \t\n":
                self.pos += 1
            elif c == "#":
                self._comment()
            elif c == ")":
                self.pos += 1
                return
            else:
                before = self.pos
                self._scan_word()
                if self.pos == before:
                    self.pos += 1

    def _dq(self, parts: list[str]) -> bool:
        """Advance over a double-quoted string. Returns True when it holds an expansion."""
        open_quote = self.pos
        self.pos += 1
        dynamic = False
        while self._more():
            c = self.src[self.pos]
            if c == '"':
                self.pos += 1
                break
            if c == "\\":
                nxt = self.peek(1)
                if nxt in ("$", "`", '"', "\\"):
                    parts.append(nxt)
                elif nxt != "\n":
                    parts.append(c + nxt)
                self.pos += 2
            elif c == "$" and self._dollar(quoted=True, open_quote=open_quote):
                dynamic = True
            elif c == "`":
                self._backtick()
                dynamic = True
            else:
                parts.append(c)
                self.pos += 1
        return dynamic

    def _backtick(self) -> None:
        self.pos += 1
        self.in_backtick += 1
        self.commands("`")
        self.in_backtick -= 1

    def _escape_or_expansion(self, *, quoted: bool) -> bool:
        """Advance over a backslash escape, an expansion or a backtick substitution. False when none starts here."""
        c = self.src[self.pos]
        if c == "\\":
            self.pos += 2
        elif c == "$":
            if not self._dollar(quoted=quoted):
                self.pos += 1
        elif c == "`":
            self._backtick()
        else:
            return False
        return True

    def _dollar(self, *, quoted: bool, open_quote: int = -1) -> bool:
        """Advance over an expansion starting at ``$``. Returns False when the ``$`` is literal."""
        start = self.pos
        nxt = self.peek(1)
        if nxt == "(":
            if self.peek(2) == "(":
                self.pos += 3
                self._arith()
            else:
                self.pos += 2
                self.commands(")")
            return True
        if nxt == "{":
            self._brace(quoted=quoted, open_quote=open_quote)
            return True
        if nxt == "[":
            self.pos = self._find("]", self.pos) + 1
            return True
        m = IDENT.match(self.src, start + 1, self.end)
        if m:
            name, self.pos = m.group(), m.end()
        elif nxt and (nxt.isdigit() or nxt in _SPECIAL_PARAMS):
            name, self.pos = nxt, start + 2
        else:
            return False
        self.out.expansions.append(Expansion(start, self.pos, name, braced=False, guarded=self.guard))
        return True

    def _brace(self, *, quoted: bool, open_quote: int) -> None:
        start = self.pos
        self.pos += 2
        prefix = ""
        if self.peek() in ("#", "!") and self.peek(1) not in ("}", ""):
            prefix = self.peek()
            self.pos += 1
        m = IDENT.match(self.src, self.pos, self.end)
        if m:
            name = m.group()
            self.pos = m.end()
        elif self.peek().isdigit():
            digits = re.compile(r"[0-9]+").match(self.src, self.pos, self.end)
            name = digits.group() if digits else ""
            self.pos += len(name)
        elif self.peek() and self.peek() in _SPECIAL_PARAMS:
            name = self.peek()
            self.pos += 1
        else:
            name = ""
        subscript = None
        if self.peek() == "[":
            sub_start = self.pos + 1
            self._subscript()
            subscript = self.src[sub_start : self.pos - 1]
        rest_start = self.pos
        outer = self.guard
        rest = self.src[rest_start : rest_start + 2]
        if subscript in ("@", "*") and not prefix and (rest[:1] == "+" or rest == ":+"):
            self.guard = outer | {name}
        self._brace_rest(quoted=quoted)
        self.guard = outer
        alone = open_quote == start - 1 and self.peek() == '"'
        self.out.expansions.append(
            Expansion(
                start,
                self.pos,
                name,
                braced=True,
                prefix=prefix,
                subscript=subscript,
                rest=self.src[rest_start : self.pos - 1],
                guarded=outer,
                alone_in_quotes=alone,
            )
        )

    def _subscript(self) -> None:
        self.pos += 1
        depth = 0
        while self._more():
            c = self.src[self.pos]
            if self._escape_or_expansion(quoted=True):
                continue
            if c == "[":
                depth += 1
                self.pos += 1
            elif c == "]":
                self.pos += 1
                if not depth:
                    return
                depth -= 1
            else:
                self.pos += 1

    def _brace_rest(self, *, quoted: bool) -> None:
        while self._more():
            c = self.src[self.pos]
            if c == "}":
                self.pos += 1
                return
            if self._escape_or_expansion(quoted=quoted):
                continue
            if c == "'" and not quoted:
                self.pos = self._find("'", self.pos + 1) + 1
            elif c == '"':
                self._dq([])
            else:
                self.pos += 1

    def _arith(self) -> None:
        depth = 0
        while self._more():
            c = self.src[self.pos]
            if c == ")" and not depth and self.peek(1) == ")":
                self.pos += 2
                return
            if self._escape_or_expansion(quoted=True):
                continue
            if c == '"':
                self._dq([])
            elif c.isdigit():
                m = re.compile(r"[0-9A-Za-z_#@]+").match(self.src, self.pos, self.end)
                self.pos = m.end() if m else self.pos + 1
            elif c.isalpha() or c == "_":
                m = IDENT.match(self.src, self.pos, self.end)
                name = m.group() if m else c
                self.out.arith_names.append(ArithName(self.pos, name))
                self.pos += len(name)
            else:
                depth += {"(": 1, ")": -1}.get(c, 0)
                self.pos += 1

    def _queue_heredoc(self, text: str, *, strip_tabs: bool) -> None:
        quoted = any(q in text for q in "'\"\\")
        delimiter = text.replace("'", "").replace('"', "").replace("\\", "")
        self.heredocs.append(_Heredoc(delimiter, strip_tabs, quoted))

    def _read_heredocs(self) -> None:
        pending, self.heredocs = self.heredocs, []
        for doc in pending:
            body_start = self.pos
            body_end = self.pos
            while self.pos < self.end:
                eol = self.src.find("\n", self.pos, self.end)
                eol = self.end if eol < 0 else eol
                line = self.src[self.pos : eol]
                body_end = self.pos
                self.pos = min(eol + 1, self.end)
                if (line.lstrip("\t") if doc.strip_tabs else line) == doc.delimiter:
                    break
                body_end = self.pos
            if not doc.quoted:
                self._heredoc_body(body_start, body_end)

    def _heredoc_body(self, start: int, end: int) -> None:
        saved_pos, saved_end = self.pos, self.end
        self.pos, self.end = start, end
        while self._more():
            if not self._escape_or_expansion(quoted=True):
                self.pos += 1
        self.pos, self.end = saved_pos, saved_end


def _non_empty_tested(condition: list[Token]) -> frozenset[str]:
    """The array an ``if`` condition such as ``[[ ${#a[@]} -gt 0 ]]`` or ``(( ${#a[@]} ))`` proves has elements."""
    words = [t.text for t in condition]
    if words[:1] in (["if"], ["elif"]):
        words = words[1:]
    m = _TEST_NON_EMPTY.fullmatch(" ".join(words)) or (len(words) == 1 and _ARITH_NON_EMPTY.fullmatch(words[0]))
    return frozenset({m.group(1)}) if m else frozenset()
