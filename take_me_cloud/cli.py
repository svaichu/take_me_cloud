"""take-me-cloud: one CLI for Google Colab runtimes, and Lightning AI studios."""

from __future__ import annotations

import argparse
import importlib.metadata
import os
from pathlib import Path
import sys

import argcomplete

from take_me_cloud.config import Config, ConfigError, config_path, load_config, write_template


def get_version() -> str:
	try:
		return importlib.metadata.version("take-me-cloud")
	except importlib.metadata.PackageNotFoundError:
		return "unknown"


def _add_setup_options(parser: argparse.ArgumentParser, *, creating: bool) -> None:
	parser.add_argument(
		"--clone",
		metavar="REPO",
		help="clone OWNER/NAME (or NAME under github_user), with your VS Code settings and extensions in its .vscode/",
	)
	if creating:
		parser.add_argument("--replace", action="store_true", help="delete an existing machine with this name first")
		parser.add_argument(
			"--no-setup",
			dest="setup",
			action="store_false",
			help="skip the setup (bash history, tokens, clone, setup commands, extensions)",
		)


def _lightning_parser(providers: argparse._SubParsersAction) -> None:
	lightning = providers.add_parser(
		"lightning",
		aliases=["ln"],
		help="Lightning AI studios",
		description="Manage your Lightning AI studios. Signs in with LIGHTNING_API_KEY and "
		"LIGHTNING_USER_ID, or the credentials saved by `lightning login`.",
	)
	commands = lightning.add_subparsers(dest="command", metavar="COMMAND", required=True)

	def studio_command(name: str, help_text: str) -> argparse.ArgumentParser:
		parser = commands.add_parser(name, help=help_text, description=help_text)
		parser.add_argument("name", metavar="NAME", help="studio name")
		parser.add_argument("-t", "--teamspace", metavar="OWNER/TEAMSPACE", help="teamspace of the studio")
		return parser

	listing = commands.add_parser("list", aliases=["ls"], help="list studios in every teamspace you can access")
	listing.add_argument("--all", action="store_true", help="include studios created by other members")

	ssh_sync = commands.add_parser(
		"ssh-sync",
		help="write your studios to ~/.ssh/config as SSH hosts",
		description="Add a Host entry for each of your studios to ~/.ssh/config and remove entries for "
		"studios that no longer exist. Non-Lightning hosts are never changed.",
	)
	ssh_sync.add_argument("--all", action="store_true", help="include studios created by other members")

	create = studio_command("create", "create a studio, start it and set it up")
	create.add_argument("-m", "--machine", help="machine to start on, e.g. CPU, T4, L4, A100 (else from the config file)")
	create.add_argument("--cloud", help="cloud provider or cloud account, e.g. AWS, GCP")
	create.add_argument("--interruptible", action="store_true", default=None, help="use an interruptible machine")
	create.add_argument("--no-ssh", dest="ssh", action="store_false", help="do not add the studio to ~/.ssh/config")
	_add_setup_options(create, creating=True)

	go = commands.add_parser(
		"go",
		help="(re)create a studio named after a repository and clone it",
		description="Same as: create NAME --replace --clone REPO, where NAME is the repository name.",
	)
	go.add_argument("repo", metavar="REPO", help="OWNER/NAME, a URL, or just NAME to use github_user from the config")
	go.add_argument("-t", "--teamspace", metavar="OWNER/TEAMSPACE")
	go.add_argument("-m", "--machine")
	go.add_argument("--cloud")
	go.add_argument("--interruptible", action="store_true", default=None)
	go.add_argument("--vscode", action="store_true", help="open the cloned repository in VS Code over Remote-SSH")

	setup = studio_command("setup", "run the setup again on a running studio")
	_add_setup_options(setup, creating=False)

	start = studio_command("start", "start a stopped studio")
	start.add_argument("-m", "--machine", help="machine to start on (else from the config file)")
	start.add_argument("--interruptible", action="store_true", default=None)

	studio_command("stop", "stop a running studio")

	switch = studio_command("switch", "move a running studio to another machine")
	switch.add_argument("-m", "--machine", required=True)
	switch.add_argument("--interruptible", action="store_true")

	delete = studio_command("delete", "delete a studio and its SSH host")
	delete.add_argument("-y", "--yes", action="store_true", help="do not ask for confirmation")


def _colab_parser(providers: argparse._SubParsersAction) -> None:
	colab = providers.add_parser(
		"colab",
		help="Google Colab runtimes",
		description="Manage Google Colab runtimes with Google's Colab CLI. It asks you to sign in "
		"with your Google account on first use.",
	)
	commands = colab.add_subparsers(dest="command", metavar="COMMAND", required=True)

	def accelerator_options(parser: argparse.ArgumentParser) -> None:
		group = parser.add_mutually_exclusive_group()
		gpu = group.add_argument("--gpu", help="T4, L4, G4, H100 or A100 (else colab.gpu from the config file, else CPU)")
		gpu.completer = lambda **_: _colab_choices("GPUS")
		tpu = group.add_argument("--tpu", help="V5E1 or V6E1")
		tpu.completer = lambda **_: _colab_choices("TPUS")
		parser.add_argument("--high-mem", action="store_true", default=None, help="high-RAM machine (Colab Pro)")

	commands.add_parser("list", aliases=["ls"], help="list your active Colab sessions")

	create = commands.add_parser("create", help="allocate a runtime and set it up")
	create.add_argument("name", metavar="NAME", help="session name")
	accelerator_options(create)
	_add_setup_options(create, creating=True)

	go = commands.add_parser(
		"go",
		help="(re)create a session named after a repository and clone it",
		description="Same as: create NAME --replace --clone REPO, where NAME is the repository name.",
	)
	go.add_argument("repo", metavar="REPO", help="OWNER/NAME, a URL, or just NAME to use github_user from the config")
	accelerator_options(go)
	go.add_argument(
		"--vscode",
		action="store_true",
		help="open the repository in VS Code over Remote-SSH, through your ~/.ssh/config host colab",
	)

	def session_name(parser: argparse.ArgumentParser, **kwargs) -> None:
		parser.add_argument("name", metavar="NAME", **kwargs).completer = _colab_sessions

	setup = commands.add_parser("setup", help="run the setup again on a session")
	session_name(setup)
	_add_setup_options(setup, creating=False)

	commands.add_parser(
		"patch-ipykernel",
		help="on the runtime, from a repository root: make the uv project's ipykernel start on Colab",
		description="Run on the Colab machine, from the repository root after `uv sync`. Registers ./.venv's "
		"ipykernel as a Jupyter kernel named after the folder, with the overrides that let it start on Colab.",
	)

	stop = commands.add_parser("stop", help="stop a session and release its runtime")
	target = stop.add_mutually_exclusive_group(required=True)
	target.add_argument("name", metavar="NAME", nargs="?").completer = _colab_sessions
	target.add_argument("--all", action="store_true", help="stop every session")



def _colab_sessions(**_) -> list[str]:
	from take_me_cloud import colab

	return sorted(colab.local_session_names())


def _colab_choices(name: str) -> list[str]:
	from take_me_cloud import colab

	return list(getattr(colab, name))


def _teamspaces(**_) -> list[str]:
	try:
		return [entry.name for entry in load_config().lightning.teamspaces]
	except ConfigError:
		return []


def _tool_parsers(groups: argparse._SubParsersAction) -> None:
	init = groups.add_parser(
		"init",
		help="create a config file from a template",
		description=f"Write a commented template config file to {config_path()}, to edit.",
	)
	init.add_argument("--force", action="store_true", help="replace an existing config file")

	completion = groups.add_parser(
		"completion",
		help="print or install bash completion",
		description="Print the bash completion script, or install it with --install so Tab completes "
		"commands, options and Colab session names.",
	)
	completion.add_argument("--install", action="store_true", help=f"write it to {_completion_path()}")


def build_parser() -> argparse.ArgumentParser:
	parser = argparse.ArgumentParser(
		prog="take-me-cloud",
		description="Create, set up and reach Google Colab runtimes (and Lightning AI studios) from your terminal.",
	)
	parser.add_argument("-v", "--version", action="version", version=f"%(prog)s {get_version()}")
	groups = parser.add_subparsers(dest="provider", metavar="COMMAND", required=True)
	_colab_parser(groups)
	_lightning_parser(groups)
	_tool_parsers(groups)
	for action in parser._actions:
		if isinstance(action, argparse._SubParsersAction):
			_complete_teamspaces(action)
	return parser


def _complete_teamspaces(groups: argparse._SubParsersAction) -> None:
	for parser in groups.choices.values():
		for action in parser._actions:
			if "--teamspace" in action.option_strings:
				action.completer = _teamspaces
			if isinstance(action, argparse._SubParsersAction):
				_complete_teamspaces(action)


# --- init and completion ----------------------------------------------------------

COMPLETION_COMMAND = "take-me-cloud"


def _completion_path() -> Path:
	"""Where bash-completion looks for a user's completions, loaded on first Tab."""

	user_dir = os.environ.get("BASH_COMPLETION_USER_DIR")
	if user_dir:
		return Path(user_dir) / "completions" / COMPLETION_COMMAND
	data = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
	return Path(data) / "bash-completion" / "completions" / COMPLETION_COMMAND


def _run_init(args: argparse.Namespace) -> int:
	path = write_template(force=args.force)
	print(f"Wrote {path}. Edit it, then run: take-me-cloud colab go OWNER/REPO")
	return 0


def _run_completion(args: argparse.Namespace) -> int:
	script = argcomplete.shellcode([COMPLETION_COMMAND], shell="bash")
	if not args.install:
		sys.stdout.write(script)
		return 0
	path = _completion_path()
	path.parent.mkdir(parents=True, exist_ok=True)
	path.write_text(script, encoding="utf-8")
	print(f"Installed bash completion in {path}.")
	print(f"New terminals load it by themselves. In a terminal that is already open, run: source {path}")
	print("Without the bash-completion package, add that line to ~/.bashrc.")
	return 0


def _load_config() -> Config:
	if not config_path().exists():
		print(
			f"take-me-cloud: no config file at {config_path()}, so the machine gets no setup. "
			"Run `take-me-cloud init` to create one.",
			file=sys.stderr,
		)
	return load_config()


def _repo_name(config, repo: str) -> str:
	return config.repo_url(repo)[1]


def _run_lightning(args: argparse.Namespace) -> int:
	from take_me_cloud import lightning

	command = args.command
	if command in ("list", "ls"):
		print(lightning.format_studios(lightning.list_studios(include_others=args.all), show_user=args.all))
		return 0
	if command == "ssh-sync":
		result = lightning.sync_ssh(include_others=args.all)
		print(
			f"~/.ssh/config: {len(result.added)} added, {len(result.removed)} removed, "
			f"{result.kept_other} other hosts kept."
		)
		for host in result.removed:
			print(f"  removed {host}")
		for host in result.shadowed:
			print(f"  warning: an earlier non-Lightning entry also defines Host {host}", file=sys.stderr)
		return 0
	if command == "stop":
		lightning.stop(args.name, teamspace=args.teamspace)
		return 0
	if command == "switch":
		lightning.switch(args.name, args.machine, teamspace=args.teamspace, interruptible=args.interruptible)
		return 0
	if command == "delete":
		lightning.delete(args.name, teamspace=args.teamspace, assume_yes=args.yes)
		return 0

	config = _load_config()
	if command == "create":
		lightning.create(
			config,
			args.name,
			teamspace=args.teamspace,
			machine=args.machine,
			cloud=args.cloud,
			replace=args.replace,
			repo=args.clone,
			setup=args.setup,
			ssh=args.ssh,
			interruptible=args.interruptible,
		)
	elif command == "go":
		lightning.create(
			config,
			_repo_name(config, args.repo),
			teamspace=args.teamspace,
			machine=args.machine,
			cloud=args.cloud,
			replace=True,
			repo=args.repo,
			interruptible=args.interruptible,
			vscode=args.vscode,
		)
	elif command == "setup":
		lightning.setup(config, args.name, teamspace=args.teamspace, repo=args.clone)
	elif command == "start":
		lightning.start(
			config, args.name, teamspace=args.teamspace, machine=args.machine, interruptible=args.interruptible
		)
	return 0


def _run_colab(args: argparse.Namespace) -> int:
	command = args.command
	if command == "patch-ipykernel":
		from take_me_cloud import kernel

		kernel.patch_ipykernel()
		return 0

	from take_me_cloud import colab

	if command in ("list", "ls"):
		colab.list_sessions()
		return 0
	if command == "stop":
		colab.stop(args.name, all_sessions=args.all)
		return 0

	config = _load_config()
	if command == "create":
		colab.create(
			config,
			args.name,
			gpu=args.gpu,
			tpu=args.tpu,
			high_mem=args.high_mem,
			replace=args.replace,
			repo=args.clone,
			setup=args.setup,
		)
	elif command == "go":
		colab.create(
			config,
			_repo_name(config, args.repo),
			gpu=args.gpu,
			tpu=args.tpu,
			high_mem=args.high_mem,
			replace=True,
			repo=args.repo,
			vscode=args.vscode,
		)
	elif command == "setup":
		colab.setup(config, args.name, repo=args.clone)
	return 0


def _error_types() -> tuple[type[BaseException], ...]:
	types: list[type[BaseException]] = [ConfigError, ValueError, RuntimeError, OSError]
	try:
		import click

		types.append(click.ClickException)
	except ImportError:
		pass
	return tuple(types)


def main(argv: list[str] | None = None) -> int:
	parser = build_parser()
	# Answers Tab completion requests from the bash completion script, then exits; else does nothing.
	argcomplete.autocomplete(parser, always_complete_options=False)
	args = parser.parse_args(argv)
	try:
		if args.provider == "colab":
			return _run_colab(args)
		if args.provider == "init":
			return _run_init(args)
		if args.provider == "completion":
			return _run_completion(args)
		return _run_lightning(args)
	except KeyboardInterrupt:
		print("\ntake-me-cloud: interrupted", file=sys.stderr)
		return 130
	except _error_types() as exc:
		message = exc.format_message() if hasattr(exc, "format_message") else str(exc)
		print(f"take-me-cloud: {message}", file=sys.stderr)
		return 1


if __name__ == "__main__":
	raise SystemExit(main())
