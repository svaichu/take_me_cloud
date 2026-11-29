"""Google Colab VM helpers for take-me-cloud."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import os
import re
import shlex
import subprocess
import sys

from take_me_cloud.history import (
	build_bash_history_script,
	config_path,
	load_bash_history_commands,
	read_config,
	string_list,
)


@dataclass(frozen=True, slots=True)
class ColabConfig:
	"""The 'Colab' section of the user's config file."""

	host: str | None
	env_vars: list[str]
	commands: list[str]


def load_colab_config() -> ColabConfig:
	"""Read the 'Colab' section. Missing keys are left empty."""

	section = read_config().get("Colab") or {}
	if not isinstance(section, dict):
		raise ValueError(f"'Colab' in {config_path()} must be a mapping.")

	host = section.get("host")
	if host is not None and not isinstance(host, str):
		raise ValueError(f"'Colab.host' in {config_path()} must be a string.")

	env_vars = string_list(section.get("env"), "Colab.env")
	# The names end up in shell and sed expressions on the VM.
	invalid = [name for name in env_vars if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name)]
	if invalid:
		raise ValueError(
			f"'Colab.env' in {config_path()} must list variable names only, "
			f"{len(invalid)} entries are not valid names."
		)

	return ColabConfig(host, env_vars, string_list(section.get("commands"), "Colab.commands"))


def build_env_script(env: Mapping[str, str]) -> list[str]:
	"""Build shell lines that export the variables from the remote ~/.bashrc."""

	if not env:
		return []

	lines = [
		'touch "$HOME/.bashrc"',
		'chmod 600 "$HOME/.bashrc"',
		'if [ -n "$(tail -c 1 "$HOME/.bashrc")" ]; then echo >> "$HOME/.bashrc"; fi',
	]
	for name, value in env.items():
		export_line = f"export {name}={shlex.quote(value)}"
		lines.append(f'sed -i \'/^export {name}=/d\' "$HOME/.bashrc"')
		lines.append(f"printf '%s\\n' {shlex.quote(export_line)} >> \"$HOME/.bashrc\"")
	return lines


def build_colab_setup_script(
	history_commands: list[str], env: Mapping[str, str], commands: list[str]
) -> str:
	"""Build the bash script that sets up a running Colab VM."""

	# The function wrapper makes bash read the whole script before running it,
	# so no command can consume the rest of it from stdin.
	return "\n".join(
		[
			"main() {",
			"set -eo pipefail",
			*build_env_script(env),
			build_bash_history_script(history_commands),
			*commands,
			"}",
			"main </dev/null",
			"",
		]
	)


def setup_colab(host: str | None = None) -> None:
	"""Set up a running Colab VM over SSH as described in the config file.

	Exports the 'Colab.env' variables, seeds the bash history, and runs 'Colab.commands'.
	"""

	config = load_colab_config()
	host = host or config.host
	if not host:
		raise ValueError(
			f"No Colab host. Pass one with --colab HOST or set 'Colab.host' in {config_path()}."
		)

	env = {name: os.environ[name] for name in config.env_vars if os.environ.get(name)}
	for name in config.env_vars:
		if name not in env:
			print(f"take-me-cloud: {name} is not set locally, skipping it.", file=sys.stderr)

	history_commands = load_bash_history_commands()
	for key, values in [
		("bash_history", history_commands),
		("Colab.env", config.env_vars),
		("Colab.commands", config.commands),
	]:
		if not values:
			print(f"take-me-cloud: no '{key}' entries in the config file.", file=sys.stderr)

	script = build_colab_setup_script(history_commands, env, config.commands)
	result = subprocess.run(["ssh", "--", host, "bash", "-s"], input=script, text=True)
	if result.returncode != 0:
		raise RuntimeError(
			f"Setup on '{host}' failed with exit code {result.returncode}. "
			f"Check that the Colab VM is running and 'ssh {host}' works."
		)
