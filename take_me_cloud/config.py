"""User configuration, read from ~/.config/take_me_cloud_config.yaml.

Only what the file sets is used: there are no built-in defaults. A key that is
left out means "nothing" (no tokens, no setup commands, no history, ...), and
an unknown key is an error, so a typo is never silently ignored. Keep this
module free of provider SDK imports so `--help` and `--version` stay fast.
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

_TOP_LEVEL_KEYS = {
	"github_user",
	"env",
	"setup_commands",
	"bash_history",
	"vscode_settings",
	"vscode_extensions",
	"lightning",
	"colab",
}
_LIGHTNING_KEYS = {"machine", "cloud", "teamspaces", "vscode_extensions"}
_COLAB_KEYS = {"gpu", "tpu", "high_mem", "vscode_extensions"}


class ConfigError(ValueError):
	"""The config file has an unknown key, or a value of the wrong type."""


def config_path() -> Path:
	return Path.home() / ".config" / CONFIG_FILENAME


@dataclass(frozen=True)
class LightningTeamspace:
	name: str
	machine: str | None = None


@dataclass(frozen=True)
class LightningConfig:
	machine: str | None = None
	cloud: str | None = None
	teamspaces: tuple[LightningTeamspace, ...] = ()
	# None: use the top-level `vscode_extensions`. A list, even an empty one, replaces it.
	vscode_extensions: tuple[str, ...] | None = None

	def machine_for(self, teamspace: str) -> str | None:
		"""The teamspace's own machine, else `lightning.machine`, else None."""

		for entry in self.teamspaces:
			if entry.name == teamspace and entry.machine:
				return entry.machine
		return self.machine


@dataclass(frozen=True)
class ColabConfig:
	gpu: str | None = None
	tpu: str | None = None
	high_mem: bool = False
	# None: use the top-level `vscode_extensions`. A list, even an empty one, replaces it.
	vscode_extensions: tuple[str, ...] | None = None


@dataclass(frozen=True)
class Config:
	github_user: str | None = None
	env: tuple[str, ...] = ()
	setup_commands: tuple[str, ...] = ()
	bash_history: tuple[str, ...] = ()
	vscode_settings: dict[str, Any] | None = None
	vscode_extensions: tuple[str, ...] = ()
	lightning: LightningConfig = field(default_factory=LightningConfig)
	colab: ColabConfig = field(default_factory=ColabConfig)

	def vscode_settings_text(self) -> str | None:
		"""`vscode_settings` as the text of a .vscode/settings.json, or None when it is not set."""

		if self.vscode_settings is None:
			return None
		return json.dumps(self.vscode_settings, indent=4) + "\n"

	def vscode_extensions_for(self, cloud: str) -> tuple[str, ...]:
		"""The cloud's own `vscode_extensions` when its section sets the key, else the top-level list."""

		own = {"lightning": self.lightning, "colab": self.colab}[cloud].vscode_extensions
		return self.vscode_extensions if own is None else own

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


def _check_keys(section: dict[str, Any], allowed: set[str], where: str) -> None:
	unknown = sorted(str(key) for key in section if key not in allowed)
	if unknown:
		raise ConfigError(
			f"Unknown key{'s' if len(unknown) > 1 else ''} {', '.join(repr(key) for key in unknown)} {where}. "
			f"Allowed: {', '.join(sorted(allowed))}."
		)


def _str_list(value: Any, key: str) -> tuple[str, ...]:
	if value is None:
		return ()
	if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
		raise ConfigError(f"'{key}' must be a list of strings.")
	return tuple(item for item in value if item.strip())


def _optional_str(value: Any, key: str) -> str | None:
	if value is None:
		return None
	if not isinstance(value, (str, int)):
		raise ConfigError(f"'{key}' must be a string.")
	return str(value) or None


def _bool(value: Any, key: str) -> bool:
	if value is None:
		return False
	if not isinstance(value, bool):
		raise ConfigError(f"'{key}' must be true or false.")
	return value


def _section(raw: dict[str, Any], key: str, allowed: set[str]) -> dict[str, Any]:
	section = raw.get(key)
	if section is None:
		return {}
	if not isinstance(section, dict):
		raise ConfigError(f"'{key}' must be a mapping.")
	_check_keys(section, allowed, f"in '{key}'")
	return section


def _extensions_override(section: dict[str, Any], name: str) -> tuple[str, ...] | None:
	if "vscode_extensions" not in section:
		return None
	return _str_list(section["vscode_extensions"], f"{name}.vscode_extensions")


def _lightning(raw: dict[str, Any]) -> LightningConfig:
	section = _section(raw, "lightning", _LIGHTNING_KEYS)
	teamspaces = []
	for entry in section.get("teamspaces") or []:
		if isinstance(entry, str):
			entry = {"name": entry}
		if not isinstance(entry, dict) or not isinstance(entry.get("name"), str) or "/" not in entry["name"]:
			raise ConfigError("Each entry in 'lightning.teamspaces' needs a 'name' of the form OWNER/TEAMSPACE.")
		_check_keys(entry, {"name", "machine"}, "in a 'lightning.teamspaces' entry")
		teamspaces.append(
			LightningTeamspace(name=entry["name"], machine=_optional_str(entry.get("machine"), "machine"))
		)
	return LightningConfig(
		machine=_optional_str(section.get("machine"), "lightning.machine"),
		cloud=_optional_str(section.get("cloud"), "lightning.cloud"),
		teamspaces=tuple(teamspaces),
		vscode_extensions=_extensions_override(section, "lightning"),
	)


def _colab(raw: dict[str, Any]) -> ColabConfig:
	section = _section(raw, "colab", _COLAB_KEYS)
	gpu = _optional_str(section.get("gpu"), "colab.gpu")
	tpu = _optional_str(section.get("tpu"), "colab.tpu")
	if gpu and tpu:
		raise ConfigError("Set only one of 'colab.gpu' and 'colab.tpu'.")
	return ColabConfig(
		gpu=gpu,
		tpu=tpu,
		high_mem=_bool(section.get("high_mem"), "colab.high_mem"),
		vscode_extensions=_extensions_override(section, "colab"),
	)


def parse_config(raw: Any) -> Config:
	if raw is None:
		raw = {}
	if not isinstance(raw, dict):
		raise ConfigError("The config file must be a YAML mapping.")
	_check_keys(raw, _TOP_LEVEL_KEYS, "at the top level of the config file")

	settings = raw.get("vscode_settings")
	if settings is not None and not isinstance(settings, dict):
		raise ConfigError("'vscode_settings' must be a mapping of VS Code settings.")
	return Config(
		github_user=_optional_str(raw.get("github_user"), "github_user"),
		env=_str_list(raw.get("env"), "env"),
		setup_commands=_str_list(raw.get("setup_commands"), "setup_commands"),
		bash_history=_str_list(raw.get("bash_history"), "bash_history"),
		vscode_settings=settings,
		vscode_extensions=_str_list(raw.get("vscode_extensions"), "vscode_extensions"),
		lightning=_lightning(raw),
		colab=_colab(raw),
	)


def load_config() -> Config:
	"""The config file's values; an empty Config when the file does not exist."""

	path = config_path()
	if not path.exists():
		return Config()
	try:
		raw = yaml.safe_load(path.read_text(encoding="utf-8"))
	except yaml.YAMLError as exc:
		raise ConfigError(f"{path} is not valid YAML: {exc}") from exc
	try:
		return parse_config(raw)
	except ConfigError as exc:
		raise ConfigError(f"{path}: {exc}") from exc


CONFIG_TEMPLATE = """\
# take-me-cloud configuration. Only what is set here is used: a key that is left
# out (or commented out) means "nothing", and an unknown key is an error.
# Every key: https://github.com/svaichu/take_me_cloud/blob/main/docs/configuration.md

# Owner of a repository given as just NAME, as in `take-me-cloud colab go my-project`.
# github_user: your-github-name

# Local variables passed to every new machine. Names only: the values come from your shell.
env:
  - GH_TOKEN          # also lets --clone fetch private GitHub repositories
  - HF_TOKEN

# Added to the bash history of every new machine (Ctrl+R). Quote a command with ": " or " #".
bash_history:
  - nvidia-smi
  # - uv sync

# Run on every new machine, in order. The setup stops at the first failure.
setup_commands:
  - curl -LsSf https://astral.sh/uv/install.sh | sh
  # - curl -fsSL https://pixi.sh/install.sh | sh

# Written as .vscode/settings.json into a repository cloned with --clone or go.
# vscode_settings:
#   editor.formatOnSave: true

# VS Code extensions installed on every machine, ready for VS Code Remote-SSH.
vscode_extensions:
  - ms-python.python
  # - ms-toolsai.jupyter

colab:
  # gpu: T4             # T4, L4, G4, H100 or A100; or tpu: V5E1. Leave both out for CPU
  high_mem: false       # high-RAM machine (Colab Pro)
  # vscode_extensions: []   # a list here replaces the top-level one on Colab

# lightning:
#   machine: CPU        # machine when --machine is not given
#   teamspaces:
#     - name: me/my-teamspace
#   vscode_extensions: []
"""


def write_template(force: bool = False) -> Path:
	"""Write CONFIG_TEMPLATE to the config path; an existing file is kept unless `force`."""

	path = config_path()
	if path.exists() and not force:
		raise ConfigError(f"{path} already exists. Edit it, or pass --force to replace it with the template.")
	path.parent.mkdir(parents=True, exist_ok=True)
	path.write_text(CONFIG_TEMPLATE, encoding="utf-8")
	return path
