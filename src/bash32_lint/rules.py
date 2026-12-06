"""The rules: what each one finds, the first bash that accepts it, and where that version comes from."""

from __future__ import annotations

from dataclasses import dataclass

NEWS = "https://git.savannah.gnu.org/cgit/bash.git/plain/NEWS"
CHANGES = "https://git.savannah.gnu.org/cgit/bash.git/plain/CHANGES"


@dataclass(frozen=True)
class Rule:
    """One rule. ``version`` is the first bash release where the construct works."""

    id: str
    version: str
    summary: str
    fix: str
    source: str


RULES: dict[str, Rule] = {
    rule.id: rule
    for rule in (
        Rule(
            "empty-array-nounset",
            "4.4",
            "expanding an empty array is an unbound variable error under set -u",
            '${arr[@]+"${arr[@]}"}',
            "CHANGES, bash-4.4-rc2 3.a",
        ),
        Rule(
            "assoc-array",
            "4.0",
            "associative arrays do not exist",
            "two indexed arrays of keys and values, or a case statement",
            "NEWS, bash-4.0",
        ),
        Rule(
            "mapfile",
            "4.0",
            "mapfile/readarray do not exist",
            'while IFS= read -r line; do arr+=("$line"); done < file',
            "NEWS, bash-4.0",
        ),
        Rule(
            "case-modification",
            "4.0",
            "${var,,} and ${var^^} are a bad substitution, and on an array element are silently ignored,",
            "$(printf '%s' \"$var\" | tr '[:upper:]' '[:lower:]')",
            "NEWS, bash-4.0",
        ),
        Rule("pipe-stderr", "4.0", "|& is a syntax error", "cmd 2>&1 | other", "NEWS, bash-4.0"),
        Rule("append-both", "4.0", "&>> is a syntax error", "cmd >>file 2>&1", "NEWS, bash-4.0"),
        Rule(
            "coproc",
            "4.0",
            "coproc is not a keyword",
            "a background job talking through mkfifo pipes",
            "NEWS, bash-4.0",
        ),
        Rule(
            "nameref",
            "4.3",
            "declare -n / local -n namerefs do not exist",
            'printf -v "$name" %s "$value" to assign, eval after validating the name to read',
            "NEWS, bash-4.3",
        ),
        Rule(
            "param-transform",
            "4.4",
            "${var@op} is a bad substitution, and on an array element is silently ignored,",
            "printf '%q' \"$var\" for @Q, tr for @U/@L/@u",
            "NEWS, bash-4.4 (@Q @E @P @A @a), bash-5.1 (@U @u @L @K), bash-5.2 (@k)",
        ),
        Rule(
            "printf-v-array",
            "4.1",
            "printf -v cannot assign an array element",
            "printf -v tmp ...; arr[i]=$tmp",
            "NEWS, bash-4.1",
        ),
        Rule(
            "negative-index",
            "4.2",
            "negative array subscripts are a bad array subscript",
            '"${arr[@]: -1}" for the last element, arr[${#arr[@]}-1]=x to assign',
            "NEWS, bash-4.2 (reading), bash-4.3 (assigning)",
        ),
        Rule(
            "negative-length",
            "4.2",
            "a negative ${var:offset:length} length is a substring expression < 0 error",
            "${var:offset:${#var}-offset-n} to drop the last n characters",
            "NEWS, bash-4.2",
        ),
        Rule(
            "globstar",
            "4.0",
            "shopt globstar does not exist, so ** matches like *",
            "find . -name '*.txt'",
            "NEWS, bash-4.0",
        ),
        Rule(
            "lastpipe",
            "4.2",
            "shopt lastpipe does not exist, so the last pipeline command runs in a subshell",
            "while read -r x; do ...; done < <(cmd)",
            "NEWS, bash-4.2",
        ),
        Rule("wait-n", "4.3", "wait -n is an invalid option", 'wait "$pid" for each job in turn', "NEWS, bash-4.3"),
        Rule(
            "new-variables",
            "5.0",
            "the variable is not set, so it expands to nothing (or fails under set -u)",
            "$(date +%s) for EPOCHSECONDS, $RANDOM or od -An -N4 -tu4 /dev/urandom for SRANDOM",
            "NEWS, bash-5.0 (EPOCHSECONDS, EPOCHREALTIME), bash-5.1 (SRANDOM)",
        ),
        Rule(
            "read-i",
            "4.0",
            "read -i is an invalid option",
            'read -r -p "prompt [default]: " reply; reply=${reply:-default}',
            "NEWS, bash-4.0",
        ),
        Rule(
            "case-fallthrough",
            "4.0",
            "the ;& and ;;& case terminators are a syntax error",
            "repeat the commands in each branch, or use if/elif",
            "NEWS, bash-4.0",
        ),
        Rule(
            "test-v",
            "4.2",
            "the -v test operator does not exist",
            '[ -n "${var+set}" ]',
            "NEWS, bash-4.2",
        ),
    )
}

TRANSFORM_VERSIONS = {
    "Q": "4.4",
    "E": "4.4",
    "P": "4.4",
    "A": "4.4",
    "a": "4.4",
    "U": "5.1",
    "u": "5.1",
    "L": "5.1",
    "K": "5.1",
    "k": "5.2",
}
VARIABLE_VERSIONS = {"EPOCHSECONDS": "5.0", "EPOCHREALTIME": "5.0", "SRANDOM": "5.1"}
