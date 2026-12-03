"""User configuration, read from ~/.config/take_me_cloud_config.yaml.

The file is optional: every key has a default. Keep this module free of
provider SDK imports so `--help` and `--version` stay fast.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
from typing import Any
import re

import yaml


CONFIG_FILENAME = "take_me_cloud_config.yaml"
_REPO_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
PACKAGE_DIR = Path(__file__).resolve().parent

DEFAULT_ENV_VARS = ("GH_TOKEN", "HF_TOKEN")
DEFAULT_SETUP_COMMANDS = (
	"curl -fsSL https://chatgpt.com/codex/install.sh | CODEX_NON_INTERACTIVE=1 sh",
	"curl -fsSL https://pixi.sh/install.sh | sh",
)
DEFAULT_VSCODE_EXTENSIONS = (
	"ms-python.python",
	"lfs.vscode-emacs-friendly",
	"ms-toolsai.jupyter",
)
DEFAULT_LIGHTNING_MACHINE = "CPU"


class ConfigError(ValueError):
	"""The config file is missing a value or has one of the wrong type."""


def config_path() -> Path:
	return Path.home() / ".config" / CONFIG_FILENAME


@dataclass(frozen=True)
class LightningTeamspace:
	name: str
	machine: str | None = None


@dataclass(frozen=True)
class LightningConfig:
	machine: str = DEFAULT_LIGHTNING_MACHINE
	cloud: str | None = None
	teamspaces: tuple[LightningTeamspace, ...] = ()
	vscode_extensions: tuple[str, ...] = DEFAULT_VSCODE_EXTENSIONS

	def machine_for(self, teamspace: str) -> str:
		for entry in self.teamspaces:
			if entry.name == teamspace and entry.machine:
				return entry.machine
		return self.machine


@dataclass(frozen=True)
class ColabConfig:
	gpu: str | None = None
	tpu: str | None = None
	high_mem: bool = False


@dataclass(frozen=True)
class Config:
	github_user: str | None = None
	env: tuple[str, ...] = DEFAULT_ENV_VARS
	setup_commands: tuple[str, ...] = DEFAULT_SETUP_COMMANDS
	bash_history_file: Path = PACKAGE_DIR / "bash_history"
	# Commands written inline under 'bash_history'; they take precedence over the file.
	bash_history: tuple[str, ...] | None = None
	vscode_settings_json: Path = PACKAGE_DIR / "vscode_settings.json"
	# Settings written inline under 'vscode_settings'; they take precedence over the file.
	vscode_settings_inline: dict[str, Any] | None = None
	lightning: LightningConfig = field(default_factory=LightningConfig)
	colab: ColabConfig = field(default_factory=ColabConfig)

	def bash_history_commands(self) -> list[str]:
		"""Commands to add to a new machine's bash history; blank lines and # comments are skipped."""

		if self.bash_history is not None:
			return [line for line in self.bash_history if line.strip()]
		if not self.bash_history_file.exists():
			raise ConfigError(
				f"bash history file not found at {self.bash_history_file}. "
				"Update 'bash_history_file' in the config file."
			)
		lines = self.bash_history_file.read_text(encoding="utf-8").splitlines()
		return [line for line in lines if line.strip() and not line.lstrip().startswith("#")]

	def vscode_settings(self) -> str:
		if self.vscode_settings_inline is not None:
			return json.dumps(self.vscode_settings_inline, indent=4) + "\n"
		if not self.vscode_settings_json.exists():
			raise ConfigError(
				f"VS Code settings file not found at {self.vscode_settings_json}. "
				"Update 'vscode_settings_json' in the config file."
			)
		return self.vscode_settings_json.read_text(encoding="utf-8")

	def repo_url(self, repo: str) -> tuple[str, str]:
		"""Return (clone URL, directory name) for 'owner/name', a bare 'name', or a full URL."""

		repo = repo.strip().removesuffix("/")
		if "://" in repo or repo.startswith("git@"):
			name = repo.rsplit("/", 1)[-1].rsplit(":", 1)[-1].removesuffix(".git")
			if not _REPO_NAME.fullmatch(name):
				raise ConfigError(f"Could not read a repository name from '{repo}'.")
			return repo, name
		if "/" not in repo:
			if not self.github_user:
				raise ConfigError(
					f"'{repo}' has no owner. Pass OWNER/{repo} or set 'github_user' in the config file."
				)
			repo = f"{self.github_user}/{repo}"
		owner, _, name = repo.partition("/")
		name = name.removesuffix(".git")
		if not _REPO_NAME.fullmatch(owner) or not _REPO_NAME.fullmatch(name):
			raise ConfigError(f"Invalid repository '{repo}'. Expected OWNER/NAME.")
		return f"https://github.com/{owner}/{name}.git", name


def _path(value: Any, key: str) -> Path:
	if not isinstance(value, str) or not value:
		raise ConfigError(f"'{key}' must be a path.")
	path = Path(value).expanduser()
	# Relative paths start at ~/.config, next to the config file.
	return path if path.is_absolute() else config_path().parent / path


def _str_list(value: Any, key: str) -> tuple[str, ...]:
	if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
		raise ConfigError(f"'{key}' must be a list of strings.")
	return tuple(value)


def _optional_str(value: Any, key: str) -> str | None:
	if value is None:
		return None
	if not isinstance(value, (str, int)):
		raise ConfigError(f"'{key}' must be a string.")
	return str(value)


def _section(raw: dict[str, Any], key: str) -> dict[str, Any]:
	section = raw.get(key) or {}
	if not isinstance(section, dict):
		raise ConfigError(f"'{key}' must be a mapping.")
	return section


def _lightning(raw: dict[str, Any]) -> LightningConfig:
	section = _section(raw, "lightning")
	teamspaces = []
	for entry in section.get("teamspaces") or []:
		if isinstance(entry, str):
			entry = {"name": entry}
		if not isinstance(entry, dict) or not isinstance(entry.get("name"), str) or "/" not in entry["name"]:
			raise ConfigError("Each entry in 'lightning.teamspaces' needs a 'name' of the form OWNER/TEAMSPACE.")
		teamspaces.append(
			LightningTeamspace(name=entry["name"], machine=_optional_str(entry.get("machine"), "machine"))
		)

	kwargs: dict[str, Any] = {"teamspaces": tuple(teamspaces)}
	if "machine" in section:
		kwargs["machine"] = _optional_str(section["machine"], "lightning.machine") or DEFAULT_LIGHTNING_MACHINE
	if "cloud" in section:
		kwargs["cloud"] = _optional_str(section["cloud"], "lightning.cloud")
	if "vscode_extensions" in section:
		kwargs["vscode_extensions"] = _str_list(section["vscode_extensions"] or [], "lightning.vscode_extensions")
	return LightningConfig(**kwargs)


def _colab(raw: dict[str, Any]) -> ColabConfig:
	section = _section(raw, "colab")
	gpu = _optional_str(section.get("gpu"), "colab.gpu")
	tpu = _optional_str(section.get("tpu"), "colab.tpu")
	if gpu and tpu:
		raise ConfigError("Set only one of 'colab.gpu' and 'colab.tpu'.")
	return ColabConfig(gpu=gpu, tpu=tpu, high_mem=bool(section.get("high_mem", False)))


def parse_config(raw: Any) -> Config:
	if raw is None:
		raw = {}
	if not isinstance(raw, dict):
		raise ConfigError("The config file must be a YAML mapping.")
	if "Lightning AI" in raw:
		raise ConfigError(
			"The 'Lightning AI' section is from take-me-cloud 0.2. Rename it to 'lightning', "
			"'machine_default' to 'machine', 'cloud_provider' to 'cloud' and 'teamspace' to 'teamspaces' "
			"(see the README)."
		)

	kwargs: dict[str, Any] = {"lightning": _lightning(raw), "colab": _colab(raw)}
	if "github_user" in raw:
		kwargs["github_user"] = _optional_str(raw["github_user"], "github_user")
	if "env" in raw:
		kwargs["env"] = _str_list(raw["env"] or [], "env")
	if "setup_commands" in raw:
		kwargs["setup_commands"] = _str_list(raw["setup_commands"] or [], "setup_commands")
	if "bash_history" in raw:
		kwargs["bash_history"] = _str_list(raw["bash_history"] or [], "bash_history")
	if raw.get("bash_history_file"):
		kwargs["bash_history_file"] = _path(raw["bash_history_file"], "bash_history_file")
	if raw.get("vscode_settings_json"):
		kwargs["vscode_settings_json"] = _path(raw["vscode_settings_json"], "vscode_settings_json")
	if "vscode_settings" in raw:
		inline = raw["vscode_settings"]
		if not isinstance(inline, dict):
			raise ConfigError("'vscode_settings' must be a mapping of VS Code settings.")
		kwargs["vscode_settings_inline"] = inline
	return Config(**kwargs)


def load_config() -> Config:
	path = config_path()
	if not path.exists():
		return Config()
	try:
		raw = yaml.safe_load(path.read_text(encoding="utf-8"))
	except yaml.YAMLError as exc:
		raise ConfigError(f"{path} is not valid YAML: {exc}") from exc
	return parse_config(raw)
