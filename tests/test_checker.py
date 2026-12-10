"""Rule variants and the tokenizer's view of quotes, comments, heredocs and substitutions."""

from __future__ import annotations

import random

import pytest
from conftest import FIXTURES

from bash32_lint.checker import check_source
from bash32_lint.lexer import lex


def rules(src: str) -> list[str]:
    return [f.rule for f in check_source(src)]


@pytest.mark.parametrize(
    ("src", "expected"),
    [
        ("typeset -A m", ["assoc-array"]),
        ("f() { local -gA m; }", ["assoc-array"]),
        ("readonly -A m=([a]=1)", ["assoc-array"]),
        ("builtin declare -A m", ["assoc-array"]),
        ("X=1 declare -rA m", ["assoc-array"]),
        ("declare -nA x", ["assoc-array", "nameref"]),
        ("f() { local -n ref=$1; }", ["nameref"]),
        ("readonly -n x", []),
        ("export -n x", []),
        ("command readarray -t x < f", ["mapfile"]),
        ("if mapfile -t x < f; then :; fi", ["mapfile"]),
        ("x=$(readarray -t y)", ["mapfile"]),
        ("x=`mapfile -t y`", ["mapfile"]),
        ('echo "`mapfile x`"', ["mapfile"]),
        ("cat <(mapfile -t y)", ["mapfile"]),
        ("printf -va[0] %s x", ["printf-v-array"]),
        ('printf -v "a[$i]" %s x', []),
        ("printf -v name %s x", []),
        ("shopt -su globstar", ["globstar"]),
        ("shopt -s nullglob lastpipe", ["lastpipe"]),
        ("shopt -q globstar", []),
        ("wait -fn", ["wait-n"]),
        ('wait "$pid"', []),
        ("read -ei default x", ["read-i"]),
        ('read -p "-i" x', []),
        ("read -rp prompt -i d x", ["read-i"]),
        ("[[ ! -v x ]]", ["test-v"]),
        ("[[ -n $a && -v b ]]", ["test-v"]),
        ("[[ $a == -v ]]", []),
        ("test -v x", ["test-v"]),
        ("[ $a = -v ]", []),
        ("echo ${v^}", ["case-modification"]),
        ("echo ${v,}", ["case-modification"]),
        ("echo ${v//,/.}", []),
        ("echo ${v@E}", ["param-transform"]),
        ("echo ${!prefix@}", []),
        ('echo "${@}" "$@"', []),
        ("echo ${a[ -1 ]}", ["negative-index"]),
        ("echo ${a[-$n]}", ["negative-index"]),
        ("echo ${a[i-1]} ${a[@]: -2}", []),
        ("echo ${v:0:-1} ${v:1:- 2}", ["negative-length", "negative-length"]),
        ('echo "${a[@]:0:-1}" "${@:1:-1}"', []),
        ("a[-2]+=x", ["negative-index"]),
        ("echo $EPOCHREALTIME", ["new-variables"]),
        ("echo ${EPOCHSECONDS:=0}", []),
        ("(( x = SRANDOM ))", ["new-variables"]),
        ("for (( i = 0; i < SRANDOM; i++ )); do :; done", ["new-variables"]),
        ("echo $(( 0x1F + SRANDOMX ))", []),
        ("cmd |& tee log", ["pipe-stderr"]),
        ("cmd 2>&1 | tee log", []),
        ("cmd &>>log", ["append-both"]),
        ("cmd &>log", []),
    ],
)
def test_variants(src: str, expected: list[str]) -> None:
    assert rules(src) == expected


@pytest.mark.parametrize(
    "src",
    [
        "echo 'declare -A m; ${v,,} |& &>> ;;&' # mapfile ${v@Q}",
        'echo "declare -A |& mapfile \\${v,,} \\$SRANDOM"',
        "echo $'${v,,} \\' mapfile'",
        "echo a#b mapfile",
        "cat <<'EOF'\n${v,,} |& \"${a[@]}\"\nmapfile\nEOF\n",
        'cat <<"EOF"\n${v^^}\nEOF\n',
        "cat <<\\EOF\n${v^^}\nEOF\n",
        "cat <<-'EOF'\n\t${v^^}\n\tEOF\necho ok\n",
        "cat <<EOF\nmapfile |& declare -A ;;&\nEOF\n",
        'case "$x" in\n  mapfile|coproc) echo hi ;;\n  *) : ;;\nesac\n',
        "x=$(case $y in a) echo 1 ;; esac)\n",
        "[[ $x =~ ^(a|b)$ ]] && echo ok\n",
        "arr=(mapfile '${v,,}' # comment |&\n  coproc)\n",
        "echo ${a[@]} ${b[*]}",
        "mapfile() { :; }\nmapfile -t x",
        "function coproc { :; }\ncoproc x",
    ],
)
def test_text_that_only_looks_like_code(src: str) -> None:
    assert rules(src) == []


def test_unquoted_heredoc_body_is_expanded() -> None:
    src = "cat <<EOF\n${v,,} $SRANDOM\nEOF\n${v^^}\n"
    assert [(f.line, f.col, f.rule) for f in check_source(src)] == [
        (2, 1, "case-modification"),
        (2, 8, "new-variables"),
        (4, 1, "case-modification"),
    ]


def test_heredoc_inside_command_substitution() -> None:
    src = "x=$(cat <<'EOF'\n${v,,})\nEOF\n)\ny=${v^^}\n"
    assert [(f.line, f.rule) for f in check_source(src)] == [(5, "case-modification")]


def test_empty_array_needs_nounset() -> None:
    assert rules('a=()\necho "${a[@]}"') == []
    assert rules('set -o nounset\necho "${a[@]}"') == ["empty-array-nounset"]
    assert rules('#!/bin/bash -eu\necho "${a[@]}"') == ["empty-array-nounset"]
    assert rules('set -euo pipefail\necho "${a[*]}"') == ["empty-array-nounset"]
    assert rules('set -- -u\necho "${a[@]}"') == []


def test_empty_array_guards_and_fixes() -> None:
    src = 'set -u\nf ${a[@]+"${a[@]}"} ${b[@]:+"${b[@]}"} "${c[@]:-}" "${#d[@]}" "${!e[@]}" "${PIPESTATUS[@]}"'
    assert rules(src) == []
    alone, inside, bare = check_source('set -u\nf "${a[@]}" "x ${b[@]} y" ${c[*]}')
    assert alone.fix == '${a[@]+"${a[@]}"}'
    assert inside.fix == "${b[@]+${b[@]}}"
    assert bare.fix == "${c[*]+${c[*]}}"


def flagged(src: str, name: str) -> bool:
    return any(f.rule == "empty-array-nounset" and f"${{{name}[" in f.message for f in check_source("set -u\n" + src))


def test_array_that_always_has_elements_is_not_reported() -> None:
    for src in (
        'a=(x "$y")\nf "${a[@]}"',
        'a=("$@" x)\nf "${a[*]}"',
        'a=(x)\na+=($y)\nf "${a[@]}"',
        'f() {\n  local a=(x)\n  g "${a[@]}"\n}',
        'if c; then a=(x); f "${a[@]}"; fi',
        'a=(x)\nf() { g "${a[@]}"; }',
        'a=(x)\nv=$(f "${a[@]}")',
    ):
        assert not flagged(src, "a"), src


def test_array_that_can_be_empty_is_still_reported() -> None:
    for src in (
        'a=()\nf "${a[@]}"',
        'a=(x)\na=()\nf "${a[@]}"',
        'a=($x)\nf "${a[@]}"',
        'a=(*.txt)\nf "${a[@]}"',
        'a=("$@")\nf "${a[@]}"',
        'a=("${b[@]}")\nf "${a[@]}"',
        'a=($(cmd) x)\nf "${a[@]}"',
        'a=(x)\nunset a\nf "${a[@]}"',
        'a=(x)\nread -ra a\nf "${a[@]}"',
        'f "${a[@]}"\na=(x)',
        'f() { g "${a[@]}"; }\na=(x)',
        'c && a=(x)\nf "${a[@]}"',
        'c ||\n  a=(x)\nf "${a[@]}"',
        'a=(x) | cat\nf "${a[@]}"',
        'a=(x) &\nf "${a[@]}"',
        '(a=(x))\nf "${a[@]}"',
        'v=$(a=(x))\nf "${a[@]}"',
        'if c; then a=(x); fi\nf "${a[@]}"',
        'if c; then a=(x); else f "${a[@]}"; fi',
        'case $v in y) a=(x) ;; *) f "${a[@]}" ;; esac',
        'g() { local a=(x); }\nf "${a[@]}"',
    ):
        assert flagged(src, "a"), src


def test_use_after_a_length_test_is_not_reported() -> None:
    for test in ("[[ ${#a[@]} -gt 0 ]]", '[ "${#a[@]}" -ne 0 ]', "(( ${#a[@]} ))", "(( ${#a[*]} >= 1 ))"):
        assert not flagged(f'a=()\nif {test}; then\n  f "${{a[@]}}"\nfi', "a"), test
    assert not flagged('if c; then :; elif [[ ${#a[@]} -gt 0 ]]; then f "${a[@]}"; fi', "a")


def test_use_the_length_test_does_not_cover_is_still_reported() -> None:
    for src in (
        'if [[ ${#a[@]} -gt 0 ]]; then :; else f "${a[@]}"; fi',
        'if [[ ${#a[@]} -gt 0 ]]; then :; fi\nf "${a[@]}"',
        'if [[ ${#a[@]} -gt 0 ]]; then a=(); f "${a[@]}"; fi',
        'if [[ ${#a[@]} -gt 0 ]]; then unset a; f "${a[@]}"; fi',
        'if [[ ${#b[@]} -gt 0 ]]; then f "${a[@]}"; fi',
        'if [[ ${#a[@]} -gt 0 ]] || c; then f "${a[@]}"; fi',
        'if [[ ${#a[@]} -eq 0 ]]; then f "${a[@]}"; fi',
        'if [[ ${#a[@]} -gt 0 ]]; then :; elif c; then f "${a[@]}"; fi',
    ):
        assert flagged(src, "a"), src


def test_guard_covers_only_its_own_array() -> None:
    assert rules('set -u\nf ${a[@]+"${a[@]}" "${b[@]}"}') == ["empty-array-nounset"]


def test_suppression_on_the_line_and_the_line_above() -> None:
    src = (
        "declare -A m # bash32-ignore assoc-array\n"
        "# bash32-ignore mapfile, coproc\n"
        "mapfile x; coproc y\n"
        "mapfile z\n"
        "declare -A n # bash32-ignore mapfile\n"
        "echo '# bash32-ignore case-modification' ${v,,}\n"
    )
    assert [(f.line, f.rule) for f in check_source(src)] == [
        (4, "mapfile"),
        (5, "assoc-array"),
        (6, "case-modification"),
    ]


def test_ignore_argument_skips_a_rule() -> None:
    assert [f.rule for f in check_source("declare -A m; mapfile x", ignore=["mapfile"])] == ["assoc-array"]


def test_columns_count_from_one_on_every_line() -> None:
    finding = check_source("echo ok\n  x=${v^^}\n")[0]
    assert (finding.line, finding.col) == (2, 5)


def test_every_prefix_of_every_fixture_tokenizes() -> None:
    nasty = 'x=$( ( `a\n"${b[\n<<E\n${c,,\n((1+\n[[ (a ) <( >( @(x|y '
    for path in sorted(FIXTURES.glob("*/*.sh")):
        src = path.read_text() + nasty
        for end in range(len(src) + 1):
            check_source(src[:end])


def test_a_backtick_closes_a_substitution_opened_inside_it() -> None:
    # bash -n accepts this: the backtick ends the command before the $( is parsed.
    src = 'x=`echo "$("`\nmapfile y\n'
    assert [(f.line, f.rule) for f in check_source(src)] == [(2, "mapfile")]


@pytest.mark.parametrize("src", ["`(($(`", "&`(($(`", ' |"esac`$(`>', "`${x[`", "`a=(`", "`$((`", "`<<E\n`\n"])
def test_malformed_backticks_terminate(src: str) -> None:
    lex(src)


def test_random_metacharacter_soup_terminates() -> None:
    pieces = [*"`$()\"'{}[]\\\n ;&|<>#x=", "$(", "${", "<<", "EOF", "case ", " in ", "esac", "[[ ", " ]]", "((", "))"]
    rng = random.Random(32)  # noqa: S311 - a fixed seed keeps the cases the same on every run
    for _ in range(500):
        lex("".join(rng.choice(pieces) for _ in range(rng.randint(1, 16))))
