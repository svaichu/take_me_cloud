"""Config location and bash history helpers shared by all VM types.

Keep this module free of lightning_sdk imports: --help and --colab must not load it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable

import yaml


CONFIG_FILENAME = "take_me_cloud_config.yaml"
DEFAULT_BASH_HISTORY_PATH = Path(__file__).resolve().parent / "bash_history"


def config_path() -> Path:
	return Path.home() / ".config" / CONFIG_FILENAME


def load_bash_history_commands() -> list[str]:
	"""Read the commands to add to a VM's ~/.bash_history.

	Uses the 'bash_history_file' config key when set, otherwise the packaged file.
	Blank lines and lines starting with '#' are skipped.
	"""

	config: dict[str, Any] = {}
	if config_path().exists():
		with config_path().open("r", encoding="utf-8") as handle:
			config = yaml.safe_load(handle) or {}

	history_path = DEFAULT_BASH_HISTORY_PATH
	history_path_str = config.get("bash_history_file")
	if history_path_str:
		history_path = Path(history_path_str).expanduser()
		if not history_path.is_absolute():
			history_path = Path.home() / ".config" / history_path
	if not history_path.exists():
		raise FileNotFoundError(
			f"bash history file not found at {history_path}. "
			"Update 'bash_history_file' in the config file."
		)

	lines = history_path.read_text(encoding="utf-8").splitlines()
	return [line for line in lines if line.strip() and not line.lstrip().startswith("#")]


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
