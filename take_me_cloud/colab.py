"""Google Colab runtimes through Google's official Colab CLI (`colab`, package google-colab-cli).

The `colab` command signs in with your Google account on first use and keeps
its sessions in ~/.config/colab-cli/sessions.json. Commands run on a runtime
over `colab ssh`, which needs ~/.ssh/id_ed25519 or ~/.ssh/id_ecdsa.
"""

from __future__ import annotations

from collections.abc import Sequence
import json
from pathlib import Path
import shutil
import subprocess
import sys

from take_me_cloud import bootstrap
from take_me_cloud.config import Config
from take_me_cloud.ui import info


# Repositories are cloned into the runtime's home directory, as on Lightning.
COLAB_WORKDIR = "$HOME"
GPUS = ("T4", "L4", "G4", "H100", "A100")
TPUS = ("V5E1", "V6E1")
SESSIONS_FILE = Path.home() / ".config" / "colab-cli" / "sessions.json"


def colab_bin() -> str:
	"""The `colab` installed next to this interpreter (uv tool installs), else the one on PATH."""

	beside = Path(sys.executable).with_name("colab")
	if beside.exists():
		return str(beside)
	found = shutil.which("colab")
	if found is None:
		raise RuntimeError("The Colab CLI is not installed. Run: uv tool install google-colab-cli")
	return found


def run_colab(args: Sequence[str], *, input: str | None = None) -> int:
	"""Run `colab ARGS` attached to this terminal and return its exit code."""

	return subprocess.run([colab_bin(), *args], input=input, text=True).returncode


def _check(args: Sequence[str], what: str, *, input: str | None = None) -> None:
	code = run_colab(args, input=input)
	if code != 0:
		raise RuntimeError(f"{what} failed (colab exited with {code}).")


def local_session_names() -> set[str]:
	"""Sessions the Colab CLI knows by name on this computer."""

	try:
		data = json.loads(SESSIONS_FILE.read_text(encoding="utf-8"))
	except (OSError, ValueError):
		return set()
	return set(data) if isinstance(data, dict) else set()


def accelerator_args(gpu: str | None, tpu: str | None, high_mem: bool) -> list[str]:
	if gpu and tpu:
		raise ValueError("Pass only one of --gpu and --tpu.")
	if gpu and gpu.upper() not in GPUS:
		raise ValueError(f"Unsupported GPU '{gpu}'. Choose from {', '.join(GPUS)}.")
	if tpu and tpu.upper() not in TPUS:
		raise ValueError(f"Unsupported TPU '{tpu}'. Choose from {', '.join(TPUS)}.")
	args = []
	if gpu:
		args += ["--gpu", gpu.upper()]
	if tpu:
		args += ["--tpu", tpu.lower()]
	if high_mem:
		args.append("--high-mem")
	return args


def list_sessions() -> None:
	_check(["sessions"], "Listing Colab sessions")


def _plan(config: Config, repo: str | None) -> bootstrap.SetupPlan:
	# A runtime has no environment API, so tokens are exported from ~/.bashrc.
	return bootstrap.make_plan(
		config,
		workdir=COLAB_WORKDIR,
		repo=repo,
		persist_env_in_bashrc=True,
		vscode_extensions=config.vscode_extensions_for("colab"),
	)


def _run_setup(name: str, plan: bootstrap.SetupPlan) -> None:
	info(f"Setting up Colab session '{name}'...")
	_check(["ssh", "-s", name, "--", "bash", "-s"], f"Setup on Colab session '{name}'", input=bootstrap.build_script(plan))


def create(
	config: Config,
	name: str,
	*,
	gpu: str | None = None,
	tpu: str | None = None,
	high_mem: bool | None = None,
	replace: bool = False,
	repo: str | None = None,
	setup: bool = True,
) -> None:
	"""Allocate a runtime, then set it up."""

	if not gpu and not tpu:
		gpu, tpu = config.colab.gpu, config.colab.tpu
	args = accelerator_args(gpu, tpu, config.colab.high_mem if high_mem is None else high_mem)
	plan = _plan(config, repo) if setup else None

	if name in local_session_names():
		if not replace:
			raise ValueError(f"Colab session '{name}' already exists. Pass --replace to recreate it.")
		_check(["stop", "-s", name], f"Stopping Colab session '{name}'")

	_check(["new", "-s", name, *args], f"Creating Colab session '{name}'")
	if plan is not None:
		_run_setup(name, plan)
	info(f"Open a shell with: take-me-cloud colab ssh {name}")


def setup(config: Config, name: str, *, repo: str | None = None) -> None:
	_run_setup(name, _plan(config, repo))


def stop(name: str | None, *, all_sessions: bool = False) -> None:
	_check(["stop", "--all"] if all_sessions else ["stop", "-s", name or ""], "Stopping Colab session")


def ssh(name: str, command: Sequence[str]) -> int:
	return run_colab(["ssh", "-s", name, *(["--", *command] if command else [])])
