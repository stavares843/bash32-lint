"""Run scripts under a real bash 3.2: a local binary when there is one, otherwise the bash:3.2 image."""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

DEFAULT_IMAGE = "bash:3.2"
_VERSION_PROBE = 'echo "${BASH_VERSINFO[0]}.${BASH_VERSINFO[1]}"'


class RunnerError(Exception):
    """No bash 3.2 to run with, or a script the container cannot see."""


def bash_version(path: str) -> str | None:
    """The ``major.minor`` of the bash at ``path``, or None when it does not run as bash."""
    try:
        done = subprocess.run(  # noqa: S603
            [path, "-c", _VERSION_PROBE], capture_output=True, text=True, timeout=10, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    out = done.stdout.strip()
    return out if done.returncode == 0 and out else None


def find_local_bash32(explicit: str | None, env: Mapping[str, str]) -> str | None:
    """A local bash 3.2: ``explicit``, then ``$BASH32``, then /bin/bash, then ``bash`` on PATH."""
    if explicit:
        if bash_version(explicit) != "3.2":
            raise RunnerError(f"{explicit} is not bash 3.2")
        return explicit
    candidates = [env.get("BASH32", ""), "/bin/bash", shutil.which("bash") or ""]
    for candidate in candidates:
        if candidate and bash_version(candidate) == "3.2":
            return candidate
    return None


def docker_command(image: str, cwd: Path, bash_args: Sequence[str], *, tty: bool, user: str | None) -> list[str]:
    """``docker run`` with the working directory mounted at the same path, running ``bash bash_args``."""
    cmd = ["docker", "run", "--rm", "-i"]
    if tty:
        cmd.append("-t")
    if user:
        cmd += ["--user", user]
    cmd += ["-v", f"{cwd}:{cwd}", "-w", str(cwd), image, "bash", *bash_args]
    return cmd


@dataclass(frozen=True)
class Target:
    """Where to run: an explicit binary, or the container image, from a working directory."""

    cwd: Path
    env: Mapping[str, str]
    bash: str | None = None
    use_docker: bool = False
    image: str = DEFAULT_IMAGE

    def local(self) -> str | None:
        """The local bash 3.2 to use, or None to use the container."""
        return None if self.use_docker else find_local_bash32(self.bash, self.env)

    def container(self, files: Sequence[str]) -> None:
        """Check the container can run: docker is installed and the files are under the mount."""
        if not shutil.which("docker"):
            raise RunnerError("no local bash 3.2 (set BASH32 or pass --bash) and docker is not on PATH")
        for name in files:
            if not (self.cwd / name).resolve().is_relative_to(self.cwd):
                raise RunnerError(f"{name} is outside {self.cwd}, which is all the container sees")


def build_command(script: str, args: Sequence[str], target: Target) -> list[str]:
    """The command running ``script args`` under bash 3.2."""
    local = target.local()
    if local:
        return [local, script, *args]
    target.container([script])
    user = f"{os.getuid()}:{os.getgid()}" if hasattr(os, "getuid") else None
    tty = os.isatty(0) and os.isatty(1)
    return docker_command(target.image, target.cwd, [script, *args], tty=tty, user=user)


def syntax_commands(files: Sequence[str], target: Target) -> list[list[str]]:
    """One ``bash -n`` command per file, or a single container checking them all."""
    local = target.local()
    if local:
        return [[local, "-n", name] for name in files]
    target.container(files)
    loop = 'rc=0; for f in "$@"; do bash -n "$f" || rc=1; done; exit "$rc"'
    return [docker_command(target.image, target.cwd, ["-c", loop, "bash", *files], tty=False, user=None)]
