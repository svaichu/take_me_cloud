"""Config file and bash history helpers shared by all VM types.

Keep this module free of lightning_sdk imports: --help and --colab must not load it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable

import yaml


CONFIG_FILENAME = "take_me_cloud_config.yaml"


def config_path() -> Path:
	return Path.home() / ".config" / CONFIG_FILENAME


def read_config() -> dict[str, Any]:
	"""Read the whole user config file. Returns an empty mapping when there is none."""

	path = config_path()
	if not path.exists():
		return {}
	try:
		config = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
	except yaml.YAMLError as exc:
		raise ValueError(f"Config file {path} is not valid YAML: {exc}") from exc

	if not isinstance(config, dict):
		raise ValueError(f"Config file {path} must be a mapping of keys to values.")
	return config


def string_list(value: object, key: str) -> list[str]:
	"""Check that a config value is a list of strings and drop the blank ones."""

	items = value or []
	if not isinstance(items, list) or not all(isinstance(item, str) for item in items):
		raise ValueError(
			f"'{key}' in {config_path()} must be a list of strings. "
			"Quote any entry that contains ': '."
		)
	return [item for item in items if item.strip()]


def load_bash_history_commands() -> list[str]:
	"""Read the 'bash_history' list from the user's config file.

	Returns an empty list when there is no config file or no such key.
	"""

	return string_list(read_config().get("bash_history"), "bash_history")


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
