# bash32-lint

Find the bash constructs that break on macOS's `/bin/bash` 3.2, before a Mac
user runs your script. A static check with a real tokenizer, and an optional
run under a real bash 3.2.

![Terminal animation of bash32-lint running](https://raw.githubusercontent.com/stavares843/bash32-lint/main/docs/bash32-lint.gif)

```
$ bash32-lint check deploy.sh
deploy.sh:4:9: assoc-array declare -A: associative arrays do not exist before bash 4.0 (macOS /bin/bash is 3.2)
    fix: two indexed arrays of keys and values, or a case statement
deploy.sh:5:6: case-modification ${1,,}: ${var,,} and ${var^^} are a bad substitution, and on an array element are silently ignored, before bash 4.0 (macOS /bin/bash is 3.2)
    fix: $(printf '%s' "$var" | tr '[:upper:]' '[:lower:]')
deploy.sh:6:11: empty-array-nounset ${extra_flags[@]}: expanding an empty array is an unbound variable error under set -u before bash 4.4 (macOS /bin/bash is 3.2)
    fix: ${extra_flags[@]+"${extra_flags[@]}"}
deploy.sh:6:41: pipe-stderr |& is a syntax error before bash 4.0 (macOS /bin/bash is 3.2)
    fix: cmd 2>&1 | other
4 finding(s)
```

## Why

macOS still ships bash 3.2.57 as `/bin/bash`, the last release under GPLv2.
Every `#!/bin/bash` script on a Mac runs under it, and so does
`#!/usr/bin/env bash` unless the user has installed a newer bash and put it
first on `PATH`. Linux CI runs bash 5, so a script that passes CI can fail on
the first Mac that runs it.

Some of the failures are loud: `|&`, `&>>`, `;&` and `[[ -v x ]]` are syntax
errors. Bash runs every command before them, then exits with status 2 when it
reaches that line (or the function, loop or `if` that holds it), so the script
stops halfway. Some fail only their own command, and without `set -e` the
script carries on: `declare -A`, `mapfile`, `${var,,}`. The worst ones are
quiet or conditional:

- `"${args[@]}"` of an empty array under `set -u` aborts with
  `args[@]: unbound variable` on every bash before 4.4, but only on the run
  where the array happens to be empty.
- `${arr[0],,}` and `${arr[@]@Q}` are not errors on 3.2: the modifier is
  silently dropped and the value comes through unchanged.
- `$EPOCHSECONDS` and `$SRANDOM` are just unset, so they expand to nothing.
- `shopt -s globstar` fails, the script carries on, and `**` matches like `*`.

## Install

```sh
pipx install bash32-lint     # or: pip install bash32-lint
uvx bash32-lint check .      # run without installing
```

Python 3.9 or later, no dependencies. The `run` command also needs a bash 3.2:
`/bin/bash` on a Mac, or Docker for the `bash:3.2` image elsewhere.

## Usage

```sh
bash32-lint check scripts/ install.sh      # exit 1 on findings, 0 when clean, 2 on a usage error
bash32-lint check --ignore test-v,wait-n .
bash32-lint check --format github .        # GitHub annotations instead of text
bash32-lint rules                          # the rules and their versions
```

`check` takes files and directories. A file named on the command line is
always checked, unless its shebang names another shell (zsh, ksh, fish, dash
and so on). In a directory it checks `*.sh`, `*.bash` and files whose shebang
runs `bash` or `sh`, and skips `.git`, `node_modules` and virtualenvs.

### Suppressing a finding

A `# bash32-ignore <rule>[,<rule>...]` comment silences those rules on its own
line, or, when the comment is alone on its line, on the next one:

```bash
declare -A cache  # bash32-ignore assoc-array
# bash32-ignore mapfile
mapfile -t lines < "$file"   # guarded by a version check above
```

A function you define yourself with the name of a missing builtin, such as a
`mapfile` shim, turns that command's rule off for the file.

### Running under a real bash 3.2

```sh
bash32-lint run tests/run.sh --verbose     # run a script (and its arguments) under bash 3.2
bash32-lint run --syntax-only *.sh         # only parse each file with bash -n
bash32-lint run --docker tests/run.sh      # use the container even on a Mac
```

It uses the first bash 3.2 it finds: `--bash PATH`, then `$BASH32`, then
`/bin/bash`, then `bash` on `PATH`. Without one it runs
`docker run --rm -v "$PWD:$PWD" -w "$PWD" bash:3.2 bash ...`, so the script must
be under the current directory (`--image` picks another image). The exit
status is the script's. Docker is never needed for `check`.

## GitHub Action

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
- uses: stavares843/bash32-lint@<commit-sha> # v0.1.0
  with:
    paths: scripts install.sh   # space-separated, default "."
    ignore: ""                  # comma-separated rule ids
    run: tests/run.sh           # optional: also run this under bash 3.2
```

Findings appear as annotations on the pull request. `run` uses `/bin/bash` on
macOS runners and the `bash:3.2` image on Linux runners. The action needs
`python3` on the runner, which GitHub's Linux and macOS images have.

## pre-commit

```yaml
repos:
  - repo: https://github.com/stavares843/bash32-lint
    rev: v0.1.0
    hooks:
      - id: bash32-lint
      - id: bash32-syntax   # optional: bash -n under a real bash 3.2 (a Mac, or Docker)
```

## Rules

The version is the first bash release where the construct works. Each one was
checked against bash's [NEWS](https://git.savannah.gnu.org/cgit/bash.git/plain/NEWS)
and [CHANGES](https://git.savannah.gnu.org/cgit/bash.git/plain/CHANGES) files,
and CI proves it: every bad fixture runs under the official `bash:3.2` to
`bash:5.3` images and must fail on each version before its own and pass from it
on.

| Rule | Finds | On bash 3.2 | Works from | Source |
| --- | --- | --- | --- | --- |
| `empty-array-nounset` | `"${arr[@]}"`, `${arr[*]}` with `set -u` in the file | `arr[@]: unbound variable` when empty | 4.4 | CHANGES, bash-4.4-rc2, 3.a |
| `assoc-array` | `declare -A`, `local -A`, `typeset -A`, `readonly -A` | invalid option | 4.0 | NEWS, bash-4.0 |
| `mapfile` | `mapfile`, `readarray` | command not found | 4.0 | NEWS, bash-4.0 |
| `case-modification` | `${v,,}` `${v,}` `${v^^}` `${v^}` | bad substitution; ignored on `${a[i],,}` | 4.0 | NEWS, bash-4.0 |
| `pipe-stderr` | `cmd \|& other` | syntax error | 4.0 | NEWS, bash-4.0 |
| `append-both` | `cmd &>> file` | syntax error | 4.0 | NEWS, bash-4.0 |
| `coproc` | `coproc` | command not found | 4.0 | NEWS, bash-4.0 |
| `nameref` | `declare -n`, `local -n`, `typeset -n` | invalid option | 4.3 | NEWS, bash-4.3 |
| `param-transform` | `${v@Q}` `@E` `@P` `@A` `@a` / `@U` `@u` `@L` `@K` / `@k` | bad substitution; ignored on `${a[@]@Q}` | 4.4 / 5.1 / 5.2 | NEWS, bash-4.4, bash-5.1, bash-5.2 |
| `printf-v-array` | `printf -v 'arr[i]'` | not a valid identifier | 4.1 | NEWS, bash-4.1 |
| `negative-index` | `${arr[-1]}` / `arr[-1]=x` | bad array subscript | 4.2 / 4.3 | NEWS, bash-4.2, bash-4.3 |
| `negative-length` | `${v:0:-1}`, `${a[0]:1: -2}` | `substring expression < 0` | 4.2 | NEWS, bash-4.2 |
| `globstar` | `shopt -s globstar` | invalid option name, `**` acts as `*` | 4.0 | NEWS, bash-4.0 |
| `lastpipe` | `shopt -s lastpipe` | invalid option name | 4.2 | NEWS, bash-4.2 |
| `wait-n` | `wait -n` | invalid option | 4.3 | NEWS, bash-4.3 |
| `new-variables` | `$EPOCHSECONDS`, `$EPOCHREALTIME` / `$SRANDOM`, also in `$(( ))` | unset: empty, or unbound under `set -u` | 5.0 / 5.1 | NEWS, bash-5.0, bash-5.1 |
| `read-i` | `read -i default` | invalid option | 4.0 | NEWS, bash-4.0 |
| `case-fallthrough` | `;&` and `;;&` | syntax error | 4.0 | NEWS, bash-4.0 |
| `test-v` | `[[ -v x ]]`, `[ -v x ]`, `test -v x` | syntax error in `[[`, unary operator expected in `[` | 4.2 | NEWS, bash-4.2 |

What is not reported, because bash 3.2 handles it: `"$@"` and `"$*"` with no
arguments, `${#arr[@]}` of an empty array, `${arr[@]:-}`, `${arr[@]+...}`,
`${!arr[@]}`, `${arr[@]: -1}`, `&>`, `shopt -q globstar`, and any of the above
inside single quotes, comments, quoted heredocs (`<<'EOF'`) or escaped with a
backslash. An unquoted heredoc body is expanded by bash, so it is checked. An
expansion with a default, such as `${EPOCHSECONDS:-$(date +%s)}`, is not
reported.

`empty-array-nounset` also leaves out an array that cannot be empty where it is
expanded:

- every assignment to it in the file has an element that is always a word, such
  as `args=(--verbose "$dir")`, one of them runs earlier in a block that also
  holds the expansion (not after `&&` or `||`, in a pipe, or inside a `case`),
  and the name appears nowhere else, so no `unset`, `read -a`,
  `mapfile`, `args=()` or `args=($x)`;
- the expansion is in the `then` branch of `if [[ ${#args[@]} -gt 0 ]]` (or
  `-ne 0`, `-ge 1`, `[ ... ]`, `(( ${#args[@]} ))`) and nothing assigns or names
  the array between the test and the expansion.

Anything else is still reported, including an early exit such as
`(( ${#args[@]} == 0 )) && continue`. A function called between the test and the
expansion that empties a global array is not seen.

## Why Python

The check has to tell code from text: `${v,,}` inside single quotes, a comment,
a quoted heredoc or `$'...'` is fine, and the same characters in an unquoted
heredoc or inside `$( ... )` nested in double quotes are not. That takes a
tokenizer that tracks quoting, heredocs, `case` patterns (whose `)` is not the
end of a `$( )`), `[[ ]]`, arithmetic and command substitution. A grep, awk or
bash scanner gets these wrong; a real tokenizer is easier to write and test in
a general-purpose language.

Between Go and Python, Python has the least install friction for shell users:
`pipx install` or `uvx` with no compiler, the `python3` that the Xcode Command
Line Tools put on every developer Mac (3.9) is enough, pre-commit installs
`language: python` hooks on its own, and the Action installs into a venv with
the runner's `python3`. Go would need a Go toolchain for `go install` and for
pre-commit's `golang` hooks, or per-platform release binaries. The package has
no runtime dependencies.

## Limits

- It tokenizes; it does not build a full syntax tree or follow control flow. It
  cannot know whether an array is empty, so every unguarded `${arr[@]}` in a
  file that enables `set -u` anywhere is reported. Guard it, or suppress the
  line.
- `set -u` is detected per file: from a `set -u`, `set -o nounset` or a
  `#!/bin/bash -u` shebang. A library sourced by a script that sets it is not
  known to run under it.
- It does not follow `source`, or look inside strings passed to `eval`,
  `bash -c` or `sh -c`. Backtick substitutions are scanned approximately.
- Options and command names built at run time (`declare "$flags" x`,
  `"$cmd" -n`) are not seen. Aliases are not expanded.
- The rule list covers the common breakages, not every bash 4+ feature. Not
  checked yet: `{fd}>` named file descriptors (4.1), `declare -l`/`-u` (4.0),
  `declare -g` (4.2), `read -N` (4.1), `$BASHPID` (4.0), `\u` escapes in
  `$'...'` (4.2), and a `**` glob without the `shopt` line in the same file.
- `run --docker` mounts only the current directory, and the container has the
  `bash:3.2` image's busybox tools, not macOS's BSD ones. It proves the bash, not
  the rest of the Mac.

## Development

```sh
uv sync
uv run ruff check && uv run ruff format --check
uv run pyright
uv run pytest
bash tests/prove_fixtures.sh                     # every fixture under the bash running it
docker run --rm -v "$PWD:/work" -w /work bash:4.3 bash tests/prove_fixtures.sh
```

`tests/fixtures/<rule>/` holds `bad-*.sh` files, each with a `# min-bash:`
version and the `# expect:` line:column of its findings, and a `good.sh` with
look-alikes that must not be reported: the same text in quotes, comments and
quoted heredocs, and the bash 3.2 way to do the same thing. `prove_fixtures.sh`
runs them all under the bash that runs it: on a Mac, the tests run it with
`/bin/bash` 3.2, and CI runs it in the `bash:3.2` to `bash:5.3` images.

## License

MIT
