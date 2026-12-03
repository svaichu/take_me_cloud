"""The bash script that prepares a new machine, shared by every provider.

It seeds the bash history, exports tokens, optionally clones a repository (with
`vscode_settings` as its .vscode/settings.json), runs the configured setup
commands and installs the VS Code extensions for VS Code Remote-SSH.
Every step comes from the config file; a step with nothing configured is left out.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
import os
import re
import shlex
import shutil
import subprocess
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
	# Commit of the local VS Code, so the extensions match it; None means the latest stable release.
	vscode_commit: str | None = None


def local_vscode_commit() -> str | None:
	"""The commit of the VS Code installed on this computer (`code --version`, second line), if any."""

	code = shutil.which("code")
	if code is None:
		return None
	try:
		lines = subprocess.run(
			[code, "--version"], capture_output=True, text=True, timeout=30, check=False
		).stdout.splitlines()
	except (OSError, subprocess.SubprocessError):
		return None
	commit = lines[1].strip() if len(lines) > 1 else ""
	return commit if re.fullmatch(r"[0-9a-f]{40}", commit) else None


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
	"""Read every local input up front, so a bad value fails before any machine changes."""

	cloned = None
	settings = None
	if repo:
		url, directory = config.repo_url(repo)
		cloned = Repo(url=url, directory=directory)
		settings = config.vscode_settings_text()
	vscode_extensions = tuple(vscode_extensions)
	return SetupPlan(
		workdir=workdir,
		history=config.bash_history,
		env=local_env(config.env),
		persist_env_in_bashrc=persist_env_in_bashrc,
		repo=cloned,
		vscode_settings=settings,
		setup_commands=config.setup_commands,
		vscode_extensions=vscode_extensions,
		vscode_commit=local_vscode_commit() if vscode_extensions else None,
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


# Where VS Code Remote-SSH's server keeps extensions; every server version reads them from here.
VSCODE_EXTENSIONS_DIR = "$HOME/.vscode-server/extensions"


def vscode_server_url(commit: str | None) -> str:
	"""Download URL of the VS Code server; `$vscode_arch` (x64 or arm64) is filled in on the machine."""

	release = f"commit:{commit}" if commit else "latest"
	return f"https://update.code.visualstudio.com/{release}/server-linux-$vscode_arch/stable"


def vscode_extension_lines(extensions: Iterable[str], commit: str | None = None) -> list[str]:
	"""Install the extensions into ~/.vscode-server/extensions, so Remote-SSH finds them on connect.

	VS Code only installs a workspace's recommended extensions after asking, so they are
	installed here instead: with a VS Code server downloaded for the purpose (matching the
	local VS Code when `commit` is known), which is deleted afterwards. The download is skipped
	when every extension is already installed. A failure warns and never stops the setup.
	"""

	extensions = list(extensions)
	if not extensions:
		return []
	names = " ".join(shlex.quote(extension) for extension in extensions)
	return [
		f'vscode_extensions_dir="{VSCODE_EXTENSIONS_DIR}"',
		"vscode_missing=''",
		f"for extension in {names}; do",
		'  id="$(printf %s "$extension" | tr "[:upper:]" "[:lower:]")"',
		'  if ! compgen -G "$vscode_extensions_dir/$id-[0-9]*" >/dev/null; then vscode_missing="$vscode_missing $extension"; fi',
		"done",
		'case "$(uname -m)" in',
		"  x86_64|amd64) vscode_arch=x64 ;;",
		"  aarch64|arm64) vscode_arch=arm64 ;;",
		"  *) vscode_arch='' ;;",
		"esac",
		'if [ -z "$vscode_missing" ]; then',
		"  echo 'VS Code extensions are already installed.'",
		'elif [ -z "$vscode_arch" ]; then',
		'  echo "No VS Code server for $(uname -m); skipping VS Code extensions." >&2',
		"else",
		"  echo 'Installing VS Code extensions...'",
		'  vscode_server="$(mktemp -d)"',
		f'  if curl -fsSL "{vscode_server_url(commit)}" | tar -xz -C "$vscode_server" --strip-components 1; then',
		"    for extension in $vscode_missing; do",
		'      "$vscode_server/bin/code-server" --extensions-dir "$vscode_extensions_dir" --install-extension "$extension" \\',
		'        || echo "Could not install VS Code extension $extension." >&2',
		"    done",
		"  else",
		"    echo 'Could not download the VS Code server; skipping VS Code extensions.' >&2",
		"  fi",
		'  rm -rf "$vscode_server"',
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
	body += vscode_extension_lines(plan.vscode_extensions, plan.vscode_commit)

	# The function wrapper makes bash read the whole script before running it,
	# so no installer can consume the rest of it from stdin.
	return "\n".join(["main() {", *body, "}", "main </dev/null", ""])
