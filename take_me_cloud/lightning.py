"""Lightning AI studios through lightning_sdk.

Authentication is lightning_sdk's own: LIGHTNING_API_KEY and LIGHTNING_USER_ID
from the shell, or the credentials saved by `lightning login`. The SDK is
imported inside the functions, so other commands never load it.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from functools import cache
import shlex
from typing import TYPE_CHECKING, Any

from take_me_cloud import bootstrap, sshconfig
from take_me_cloud.config import Config
from take_me_cloud.ui import choose, confirm, info, render_table

if TYPE_CHECKING:
	from lightning_sdk import Studio


# A Studio's home directory; repositories are cloned here.
STUDIO_WORKDIR = "$HOME"


@dataclass(frozen=True)
class TeamspaceRef:
	slug: str  # owner/teamspace
	id: str


@dataclass(frozen=True)
class StudioInfo:
	name: str
	id: str
	teamspace: str
	status: str
	machine: str | None
	user: str
	mine: bool


@cache
def _user_api() -> Any:
	from lightning_sdk.api import UserApi

	return UserApi()


@cache
def _authed_user() -> tuple[str, str]:
	from lightning_sdk.utils.resolve import _get_authed_user

	user = _get_authed_user()
	return user.id, user.name


@cache
def _username(user_id: str) -> str:
	try:
		return _user_api()._get_user_by_id(user_id).username
	except Exception:
		return user_id


def accessible_teamspaces() -> list[TeamspaceRef]:
	"""Every teamspace the signed-in user is a member of, in any organization."""

	user_id, user_name = _authed_user()
	owners = {user_id: user_name}
	owners.update({org.id: org.name for org in _user_api()._get_organizations_for_authed_user() or []})

	refs = []
	for membership in _user_api()._get_all_teamspace_memberships("") or []:
		owner = owners.get(membership.owner_id) or _username(membership.owner_id)
		refs.append(TeamspaceRef(slug=f"{owner}/{membership.name}", id=membership.project_id))
	return sorted(set(refs), key=lambda ref: ref.slug)


def _machine_name(compute_config: Any) -> str | None:
	from lightning_sdk.machine import Machine

	name = getattr(compute_config, "name", None)
	if not name:
		return None
	try:
		return str(Machine.from_str(name))
	except Exception:
		return name


def _studio_info(raw: Any, teamspace: str, user_id: str) -> StudioInfo:
	from lightning_sdk.status import Status
	from lightning_sdk.studio import _internal_status_to_external_status

	in_use = getattr(raw.code_status, "in_use", None) if raw.code_status else None
	try:
		status = _internal_status_to_external_status(getattr(in_use, "phase", None))
	except KeyError:
		status = Status.Pending
	# The running machine, else the one the Studio starts on next.
	compute_config = getattr(in_use, "compute_config", None) or getattr(raw.code_config, "compute_config", None)
	return StudioInfo(
		name=raw.name,
		id=raw.id,
		teamspace=teamspace,
		status=status.value,
		machine=_machine_name(compute_config),
		user=_username(raw.user_id) if raw.user_id != user_id else _authed_user()[1],
		mine=raw.user_id == user_id,
	)


def list_studios(include_others: bool = False, teamspaces: list[TeamspaceRef] | None = None) -> list[StudioInfo]:
	"""Studios in every accessible teamspace; only your own unless `include_others`."""

	from lightning_sdk.api import TeamspaceApi

	api = TeamspaceApi()
	user_id, _ = _authed_user()
	studios = []
	for ref in teamspaces if teamspaces is not None else accessible_teamspaces():
		for raw in api.list_studios(teamspace_id=ref.id) or []:
			if include_others or raw.user_id == user_id:
				studios.append(_studio_info(raw, ref.slug, user_id))
	return studios


def format_studios(studios: list[StudioInfo], show_user: bool = False) -> str:
	if not studios:
		return "No studios found."

	grouped: dict[str, list[StudioInfo]] = defaultdict(list)
	for studio in studios:
		grouped[studio.teamspace].append(studio)

	headers = ["NAME", "MACHINE", "STATUS"] + (["USER"] if show_user else [])
	sections = []
	for teamspace in sorted(grouped):
		rows = [
			[studio.name, studio.machine or "-", studio.status] + ([studio.user] if show_user else [])
			for studio in sorted(grouped[teamspace], key=lambda studio: studio.name)
		]
		sections.append(f"Teamspace: {teamspace}\n{render_table(headers, rows)}")
	return "\n\n".join(sections)


def _find(name: str, teamspace: str | None) -> StudioInfo:
	matches = [studio for studio in list_studios() if studio.name == name]
	if teamspace:
		matches = [studio for studio in matches if studio.teamspace == teamspace]
	if not matches:
		where = f" in {teamspace}" if teamspace else ""
		raise ValueError(f"You have no studio named '{name}'{where}.")
	if len(matches) > 1:
		found = ", ".join(studio.teamspace for studio in matches)
		raise ValueError(f"'{name}' is in several teamspaces ({found}). Pass --teamspace.")
	return matches[0]


def _open(studio: StudioInfo) -> Studio:
	from lightning_sdk import Studio

	return Studio(name=studio.name, teamspace=studio.teamspace, create_ok=False)


# --- ~/.ssh/config -----------------------------------------------------------


def _ssh_entry(name: str, studio_id: str) -> str:
	from lightning_sdk.cli.ssh.common import generate_ssh_config

	return generate_ssh_config(host=name, user=f"s_{studio_id}")


def _ensure_ssh_key() -> None:
	"""Create ~/.ssh/lightning_ed25519 if missing and register it with the account, as `lightning` does."""

	from lightning_sdk.cli.utils.ssh_connection import add_key_in_browser_message, ensure_ssh_key

	key = ensure_ssh_key()
	if key.add_refused:
		info(add_key_in_browser_message(key))


def _check_unique(studios: list[StudioInfo]) -> None:
	teamspaces: dict[str, list[str]] = defaultdict(list)
	for studio in studios:
		teamspaces[studio.name].append(studio.teamspace)
	duplicates = {name: places for name, places in teamspaces.items() if len(places) > 1}
	if duplicates:
		details = "; ".join(f"{name} ({', '.join(places)})" for name, places in sorted(duplicates.items()))
		raise ValueError(
			"Studio names are SSH host names, so they must be unique across teamspaces. "
			f"Rename these studios: {details}."
		)


def sync_ssh(include_others: bool = False) -> sshconfig.SyncResult:
	"""Make the Lightning hosts in ~/.ssh/config match your studios, keeping every other host."""

	studios = list_studios(include_others=include_others)
	_check_unique(studios)
	_ensure_ssh_key()
	config = sshconfig.read_ssh_config()
	result = sshconfig.sync_lightning_hosts(config, {studio.name: _ssh_entry(studio.name, studio.id) for studio in studios})
	sshconfig.write_ssh_config(config)
	return result


def _add_ssh_host(name: str, studio_id: str) -> None:
	_ensure_ssh_key()
	config = sshconfig.read_ssh_config()
	sshconfig.upsert_lightning_host(config, name, _ssh_entry(name, studio_id))
	sshconfig.write_ssh_config(config)


def _remove_ssh_host(name: str) -> None:
	config = sshconfig.read_ssh_config()
	if name in config.lightning_hosts():
		config.remove_lightning(name)
		sshconfig.write_ssh_config(config)


# --- Studio lifecycle ----------------------------------------------------------


def _pick_teamspace(config: Config, teamspace: str | None) -> str:
	if teamspace:
		if "/" not in teamspace:
			raise ValueError(f"Invalid teamspace '{teamspace}'. Expected OWNER/TEAMSPACE.")
		return teamspace
	configured = [entry.name for entry in config.lightning.teamspaces]
	options = configured or [ref.slug for ref in accessible_teamspaces()]
	return choose("Teamspace", options, "--teamspace")


def _machine(config: Config, teamspace: str, machine: str | None) -> str:
	"""--machine, else the teamspace's machine, else `lightning.machine`; never a built-in default."""

	machine = machine or config.lightning.machine_for(teamspace)
	if not machine:
		raise ValueError(
			f"No machine for teamspace {teamspace}. Pass --machine, or set 'machine' under 'lightning' "
			"(or for this teamspace under 'lightning.teamspaces') in the config file."
		)
	return machine


def _run_setup(studio: Studio, plan: bootstrap.SetupPlan) -> None:
	info(f"Setting up {studio.name}...")
	script = bootstrap.build_script(plan)
	output, exit_code = studio.run_with_exit_code(f"bash -lc {shlex.quote(script)}")
	if output:
		print(output)
	if exit_code != 0:
		raise RuntimeError(f"Setup on studio '{studio.name}' failed with exit code {exit_code}.")


def _plan(config: Config, repo: str | None) -> bootstrap.SetupPlan:
	# Tokens go to the Studio's environment through the API, not into ~/.bashrc.
	return bootstrap.make_plan(
		config,
		workdir=STUDIO_WORKDIR,
		repo=repo,
		persist_env_in_bashrc=False,
		vscode_extensions=config.vscode_extensions_for("lightning"),
	)


def create(
	config: Config,
	name: str,
	*,
	teamspace: str | None = None,
	machine: str | None = None,
	cloud: str | None = None,
	replace: bool = False,
	repo: str | None = None,
	setup: bool = True,
	ssh: bool = True,
	interruptible: bool | None = None,
	vscode: bool = False,
) -> None:
	"""Create a studio, start it, set it up and add it to ~/.ssh/config; optionally open it in VS Code."""

	from lightning_sdk import Studio

	code = None
	if vscode:
		from take_me_cloud import vscode as vscode_module

		if not ssh:
			raise ValueError("--vscode connects over SSH, so it can't be combined with --no-ssh.")
		code = vscode_module.local_code()

	plan = _plan(config, repo) if setup else None
	teamspace = _pick_teamspace(config, teamspace)
	machine = _machine(config, teamspace, machine)
	cloud = cloud or config.lightning.cloud

	for existing in [studio for studio in list_studios() if studio.name == name]:
		if not replace:
			raise ValueError(f"Studio '{name}' already exists in {existing.teamspace}. Pass --replace to recreate it.")
		info(f"Deleting studio '{name}' in {existing.teamspace}...")
		_open(existing).delete()

	info(f"Creating studio '{name}' in {teamspace} on {machine}...")
	Studio.show_progress = True
	studio = Studio(name=name, teamspace=teamspace, cloud=cloud, create_ok=True)
	studio.start(machine, interruptible=interruptible)

	if plan is not None:
		if plan.env:
			studio.set_env(dict(plan.env))
		_run_setup(studio, plan)
	if ssh:
		_add_ssh_host(studio.name, studio.id)
		info(f"Connect with: ssh {studio.name}")
	if code is not None:
		from take_me_cloud import vscode as vscode_module

		home, exit_code = studio.run_with_exit_code('printf "%s" "$HOME"')
		home = home.strip()
		if exit_code != 0 or not home.startswith("/"):
			raise RuntimeError(f"Could not read the home folder of studio '{studio.name}'.")
		folder = f"{home.rstrip('/')}/{config.repo_url(repo)[1]}" if repo else home
		vscode_module.open_remote_folder(code, studio.name, folder)


def setup(config: Config, name: str, *, teamspace: str | None = None, repo: str | None = None) -> None:
	"""Run the setup on an existing, running studio."""

	plan = _plan(config, repo)
	studio = _open(_find(name, teamspace))
	if plan.env:
		studio.set_env(dict(plan.env))
	_run_setup(studio, plan)


def start(
	config: Config,
	name: str,
	*,
	teamspace: str | None = None,
	machine: str | None = None,
	interruptible: bool | None = None,
) -> None:
	from lightning_sdk import Studio

	found = _find(name, teamspace)
	Studio.show_progress = True
	_open(found).start(_machine(config, found.teamspace, machine), interruptible=interruptible)
	info(f"Studio '{name}' is running. Connect with: ssh {name}")


def stop(name: str, *, teamspace: str | None = None) -> None:
	_open(_find(name, teamspace)).stop()
	info(f"Studio '{name}' is stopping.")


def switch(name: str, machine: str, *, teamspace: str | None = None, interruptible: bool = False) -> None:
	from lightning_sdk import Studio

	Studio.show_progress = True
	_open(_find(name, teamspace)).switch_machine(machine, interruptible=interruptible)
	info(f"Studio '{name}' now runs on {machine}.")


def delete(name: str, *, teamspace: str | None = None, assume_yes: bool = False) -> None:
	found = _find(name, teamspace)
	if not confirm(f"Delete studio '{name}' in {found.teamspace}? Its files are deleted too.", assume_yes):
		info("Cancelled.")
		return
	_open(found).delete()
	_remove_ssh_host(name)
	info(f"Deleted studio '{name}'.")
