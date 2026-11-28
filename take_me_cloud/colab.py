"""Google Colab VM helpers for take-me-cloud."""

from __future__ import annotations

from collections.abc import Mapping
import os
import shlex
import subprocess
import sys

from take_me_cloud.history import build_bash_history_script, load_bash_history_commands


DEFAULT_COLAB_HOST = "colab"
COLAB_ENV_VARS = ["GH_TOKEN", "HF_TOKEN"]
COLAB_INSTALL_COMMANDS = [
	"curl -fsSL https://chatgpt.com/codex/install.sh | CODEX_NON_INTERACTIVE=1 sh",
	"curl -fsSL https://pixi.sh/install.sh | sh",
]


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


def build_colab_setup_script(history_commands: list[str], env: Mapping[str, str]) -> str:
	"""Build the bash script that sets up a running Colab VM."""

	# The function wrapper makes bash read the whole script before running it,
	# so no installer can consume the rest of it from stdin.
	return "\n".join(
		[
			"main() {",
			"set -eo pipefail",
			*build_env_script(env),
			build_bash_history_script(history_commands),
			*COLAB_INSTALL_COMMANDS,
			"}",
			"main </dev/null",
			"",
		]
	)


def setup_colab(host: str = DEFAULT_COLAB_HOST) -> None:
	"""Set tokens, seed bash history, and install tools on a running Colab VM over SSH."""

	env = {name: os.environ[name] for name in COLAB_ENV_VARS if os.environ.get(name)}
	for name in COLAB_ENV_VARS:
		if name not in env:
			print(f"take-me-cloud: {name} is not set locally, skipping it.", file=sys.stderr)

	history_commands = load_bash_history_commands()
	if not history_commands:
		print("take-me-cloud: no 'bash_history' commands in the config file.", file=sys.stderr)

	script = build_colab_setup_script(history_commands, env)
	result = subprocess.run(["ssh", "--", host, "bash", "-s"], input=script, text=True)
	if result.returncode != 0:
		raise RuntimeError(
			f"Setup on '{host}' failed with exit code {result.returncode}. "
			f"Check that the Colab VM is running and 'ssh {host}' works."
		)
