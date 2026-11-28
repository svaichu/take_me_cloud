"""Config location and bash history helpers shared by all VM types.

Keep this module free of lightning_sdk imports: --help and --colab must not load it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

import yaml


CONFIG_FILENAME = "take_me_cloud_config.yaml"


def config_path() -> Path:
	return Path.home() / ".config" / CONFIG_FILENAME


def load_bash_history_commands() -> list[str]:
	"""Read the 'bash_history' list from the user's config file.

	Returns an empty list when there is no config file or no such key.
	"""

	path = config_path()
	if not path.exists():
		return []
	try:
		config = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
	except yaml.YAMLError as exc:
		raise ValueError(f"Config file {path} is not valid YAML: {exc}") from exc

	commands = config.get("bash_history") or []
	if not isinstance(commands, list) or not all(isinstance(command, str) for command in commands):
		raise ValueError(
			f"'bash_history' in {path} must be a list of commands. "
			"Quote any command that contains ': '."
		)
	return [command for command in commands if command.strip()]


def build_bash_history_script(commands: Iterable[str]) -> str:
	"""Build a shell script that appends the commands missing from the bash history file.

	The file is the HISTFILE of an interactive shell (Colab changes it), else ~/.bash_history.
	"""

	return "\n".join(
		[
			'history_file="$(bash -ic \'printf "\\n%s" "$HISTFILE"\' </dev/null 2>/dev/null | tail -n 1)" || true',
			'history_file="${history_file:-$HOME/.bash_history}"',
			'touch "$history_file"',
			'if [ -n "$(tail -c 1 "$history_file")" ]; then echo >> "$history_file"; fi',
			"while IFS= read -r line; do",
			'  grep -qxF -e "$line" "$history_file" || printf \'%s\\n\' "$line" >> "$history_file"',
			"done <<'TAKE_ME_CLOUD_EOF'",
			*commands,
			"TAKE_ME_CLOUD_EOF",
		]
	)
