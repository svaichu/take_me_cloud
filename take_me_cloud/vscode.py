"""Open a folder on a cloud machine in the VS Code on this computer, over Remote-SSH."""

from __future__ import annotations

import shutil
import subprocess
from urllib.parse import quote

from take_me_cloud.ui import info


REMOTE_SSH_EXTENSION = "ms-vscode-remote.remote-ssh"


def local_code() -> str:
	"""The local `code` command, checked to have Remote-SSH. Call it before changing any machine."""

	code = shutil.which("code")
	if code is None:
		raise RuntimeError("--vscode needs VS Code's `code` command on PATH. Install VS Code, or drop --vscode.")
	try:
		listed = subprocess.run([code, "--list-extensions"], capture_output=True, text=True, timeout=60).stdout
	except (OSError, subprocess.SubprocessError) as exc:
		raise RuntimeError(f"Could not run `code --list-extensions`: {exc}") from exc
	if REMOTE_SSH_EXTENSION not in {line.strip().lower() for line in listed.splitlines()}:
		raise RuntimeError(
			f"--vscode needs VS Code's Remote - SSH extension. Install it with: code --install-extension {REMOTE_SSH_EXTENSION}"
		)
	return code


def folder_uri(host: str, path: str) -> str:
	return f"vscode-remote://ssh-remote+{host}{quote(path)}"


def open_remote_folder(code: str, host: str, path: str) -> None:
	"""Open `path` on SSH host `host` in a new VS Code window."""

	info(f"Opening {path} on {host} in VS Code...")
	result = subprocess.run([code, "--new-window", "--folder-uri", folder_uri(host, path)])
	if result.returncode != 0:
		raise RuntimeError(f"VS Code could not open {host}:{path} (code exited with {result.returncode}).")
