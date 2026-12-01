"""The bash script that prepares a new machine, shared by every provider.

It seeds the bash history, exports tokens, optionally clones a repository with
VS Code settings, runs the configured setup commands and installs VS Code
extensions where a VS Code server is present.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
import os
import shlex
import sys

from take_me_cloud.config import Config


HEREDOC_END = "TAKE_ME_CLOUD_EOF"


@dataclass(frozen=True)
class Repo:
	url: str
	directory: str


@dataclass(frozen=True)
class SetupPlan:
	"""Everything the setup script does on one machine."""

	workdir: str
	history: tuple[str, ...] = ()
	env: Mapping[str, str] = field(default_factory=dict)
	persist_env_in_bashrc: bool = False
	repo: Repo | None = None
	vscode_settings: str | None = None
	setup_commands: tuple[str, ...] = ()
	vscode_extensions: tuple[str, ...] = ()


def local_env(names: Iterable[str]) -> dict[str, str]:
	"""Values of the named variables in this shell; warns about the unset ones."""

	env = {}
	for name in names:
		value = os.environ.get(name)
		if value:
			env[name] = value
		else:
			print(f"take-me-cloud: {name} is not set locally, skipping it.", file=sys.stderr)
	return env


def make_plan(
	config: Config,
	*,
	workdir: str,
	repo: str | None,
	persist_env_in_bashrc: bool,
	vscode_extensions: Iterable[str] = (),
) -> SetupPlan:
	"""Read every local input up front, so a bad path fails before any machine changes."""

	cloned = None
	settings = None
	if repo:
		url, directory = config.repo_url(repo)
		cloned = Repo(url=url, directory=directory)
		settings = config.vscode_settings()
	return SetupPlan(
		workdir=workdir,
		history=tuple(config.bash_history_commands()),
		env=local_env(config.env),
		persist_env_in_bashrc=persist_env_in_bashrc,
		repo=cloned,
		vscode_settings=settings,
		setup_commands=config.setup_commands,
		vscode_extensions=tuple(vscode_extensions),
	)


def _heredoc(body: str) -> list[str]:
	if any(line == HEREDOC_END for line in body.splitlines()):
		raise ValueError(f"Text passed to the machine may not contain a line '{HEREDOC_END}'.")
	return [*body.rstrip("\n").splitlines(), HEREDOC_END]


def history_lines(commands: Iterable[str]) -> list[str]:
	"""Append the commands missing from the bash history file.

	The file is the HISTFILE of an interactive shell (Colab changes it), else ~/.bash_history.
	"""

	commands = list(commands)
	if not commands:
		return []
	return [
		'history_file="$(bash -ic \'printf "\\n%s" "$HISTFILE"\' </dev/null 2>/dev/null | tail -n 1)" || true',
		'history_file="${history_file:-$HOME/.bash_history}"',
		'touch "$history_file"',
		'if [ -n "$(tail -c 1 "$history_file")" ]; then echo >> "$history_file"; fi',
		"while IFS= read -r line; do",
		'  grep -qxF -e "$line" "$history_file" || printf \'%s\\n\' "$line" >> "$history_file"',
		f"done <<'{HEREDOC_END}'",
		*_heredoc("\n".join(commands)),
	]


def env_lines(env: Mapping[str, str], persist_in_bashrc: bool) -> list[str]:
	"""Export the variables for the rest of the script, and optionally from ~/.bashrc."""

	lines = [f"export {name}={shlex.quote(value)}" for name, value in env.items()]
	if not env or not persist_in_bashrc:
		return lines
	lines += [
		'touch "$HOME/.bashrc"',
		'chmod 600 "$HOME/.bashrc"',
		'if [ -n "$(tail -c 1 "$HOME/.bashrc")" ]; then echo >> "$HOME/.bashrc"; fi',
	]
	for name, value in env.items():
		export_line = f"export {name}={shlex.quote(value)}"
		lines.append(f"sed -i '/^export {name}=/d' \"$HOME/.bashrc\"")
		lines.append(f"printf '%s\\n' {shlex.quote(export_line)} >> \"$HOME/.bashrc\"")
	return lines


# Answers git's credential request with GH_TOKEN when it is set, so private
# repositories clone without writing the token into .git/config.
_GIT_CREDENTIAL_HELPER = (
	'!f() { test -n "$GH_TOKEN" && echo username=x-access-token && echo "password=$GH_TOKEN"; }; f'
)


def repo_lines(repo: Repo, workdir: str, vscode_settings: str | None) -> list[str]:
	target = f"{workdir}/{repo.directory}"
	quoted = shlex.quote(target) if not workdir.startswith("$") else f'"{target}"'
	lines = [
		f"if [ -d {quoted}/.git ]; then",
		f"  echo {shlex.quote(f'{repo.directory} is already cloned.')}",
		"else",
		"  GIT_TERMINAL_PROMPT=0 git -c credential.helper= "
		f"-c credential.helper={shlex.quote(_GIT_CREDENTIAL_HELPER)} "
		f"clone {shlex.quote(repo.url)} {quoted}",
		"fi",
	]
	if vscode_settings is not None:
		lines += [
			f"mkdir -p {quoted}/.vscode",
			f"cat > {quoted}/.vscode/settings.json <<'{HEREDOC_END}'",
			*_heredoc(vscode_settings),
		]
	return lines


def vscode_extension_lines(extensions: Iterable[str]) -> list[str]:
	extensions = list(extensions)
	if not extensions:
		return []
	names = " ".join(shlex.quote(extension) for extension in extensions)
	return [
		"vscode_cli=''",
		"for candidate in code-server code; do",
		'  if command -v "$candidate" >/dev/null 2>&1; then vscode_cli="$candidate"; break; fi',
		"done",
		'if [ -n "$vscode_cli" ]; then',
		f"  for extension in {names}; do",
		'    "$vscode_cli" --install-extension "$extension" || echo "Could not install $extension." >&2',
		"  done",
		"else",
		"  echo 'No VS Code server found; skipping extensions. They install when you first connect.' >&2",
		"fi",
	]


def build_script(plan: SetupPlan) -> str:
	"""The whole setup as one bash script, safe to feed to `bash -s`."""

	workdir = plan.workdir
	body = [
		"set -eo pipefail",
		*env_lines(plan.env, plan.persist_env_in_bashrc),
		*history_lines(plan.history),
	]
	if plan.repo is not None:
		body += repo_lines(plan.repo, workdir, plan.vscode_settings)
	for command in plan.setup_commands:
		body += [f"echo {shlex.quote(f'+ {command}')}", command]
	body += vscode_extension_lines(plan.vscode_extensions)

	# The function wrapper makes bash read the whole script before running it,
	# so no installer can consume the rest of it from stdin.
	return "\n".join(["main() {", *body, "}", "main </dev/null", ""])
