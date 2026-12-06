"""Make a uv project's own ipykernel start on Google Colab.

Colab's /etc/ipython/ipython_config.py sets a Colab kernel class and loads the
`google.colab` extension for every IPython process. A project's `.venv` has no
`google` package, so its kernel fails to start. The kernel registered here
carries two command-line overrides that undo both settings.

This runs on the Colab machine itself, so it uses neither the `colab` command nor a config file.
"""

from __future__ import annotations

import json
from pathlib import Path
import subprocess

from take_me_cloud.ui import info


COLAB_IPYTHON_CONFIG = Path("/etc/ipython/ipython_config.py")

# Both are needed: with only the first, starting still fails on importing `google.colab`.
KERNEL_FLAGS = (
	"--IPKernelApp.kernel_class=ipykernel.ipkernel.IPythonKernel",
	"--InteractiveShellApp.extensions=[]",
)

# Run by the project's own Python, so the kernel is registered by the ipykernel in its venv.
_INSTALL_KERNEL = """
import sys
from ipykernel.kernelspec import install
print(install(user=True, kernel_name=sys.argv[1], display_name=sys.argv[2]))
"""


def on_colab(config_file: Path = COLAB_IPYTHON_CONFIG) -> bool:
	"""Whether this machine's IPython config is Colab's."""

	try:
		return "google.colab" in config_file.read_text()
	except OSError:
		return False


def with_flags(argv: list[str]) -> list[str]:
	"""`argv` with each override flag present once, replacing an earlier value of the same option."""

	options = {flag.partition("=")[0] for flag in KERNEL_FLAGS}
	kept = [arg for arg in argv if arg.partition("=")[0] not in options]
	return [*kept, *KERNEL_FLAGS]


def patch_ipykernel(project: Path | None = None, *, config_file: Path = COLAB_IPYTHON_CONFIG) -> None:
	"""Register `project`'s venv as a Jupyter kernel named after the project folder (default: the current folder)."""

	if not on_colab(config_file):
		info("This is not a Colab machine, so there is nothing to patch: the venv's ipykernel starts as it is.")
		return

	project = (project or Path.cwd()).resolve()
	python = project / ".venv" / "bin" / "python"
	if not python.exists():
		raise RuntimeError(f"no .venv in {project}. Run it from the repository root, after `uv sync`.")

	name = project.name
	display_name = f"Python ({name})"
	result = subprocess.run(
		[str(python), "-c", _INSTALL_KERNEL, name, display_name], capture_output=True, text=True
	)
	if result.returncode != 0:
		if "No module named" in result.stderr and "ipykernel" in result.stderr:
			raise RuntimeError("the venv has no ipykernel. Add it with `uv add --dev ipykernel`, then run `uv sync`.")
		raise RuntimeError(f"could not register the kernel:\n{result.stderr.strip()}")

	kernel_json = Path(result.stdout.strip().splitlines()[-1]) / "kernel.json"
	spec = json.loads(kernel_json.read_text())
	spec["argv"] = with_flags(spec["argv"])
	kernel_json.write_text(json.dumps(spec, indent=1) + "\n")

	info(f"Registered the kernel '{display_name}' ({name}) in {kernel_json.parent}.")
	info("Reload the VS Code window, then pick it from the kernel list.")
