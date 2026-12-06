# Features

REMEMBER: AGENT.md is the entry point for the agent.

`take-me-cloud` is a CLI that creates, sets up and reaches cloud machines. **Google Colab is the primary platform**; Lightning AI is secondary. Each is a subcommand group:

- `take-me-cloud colab ...`: Google Colab runtimes, through Google's official Colab CLI (`colab`, package `google-colab-cli`). Listed first in `--help`.
- `take-me-cloud lightning ...` (alias `ln`): Lightning AI studios, through `lightning_sdk`.

Both groups offer the same lifecycle where the platform allows it: list, create, go, setup, stop. New features are designed for Colab first, then brought to Lightning where it makes sense.

## General

1. `--version` / `-v` prints the version. `--help`, `--version` and every `colab` command must not import `lightning_sdk`.

2. Errors are one line, prefixed `take-me-cloud:`, with exit code 1 (130 on Ctrl+C).

3. `init [--force]`: write a commented template config file (valid for the parser, with a few starter values switched on) to `~/.config/take_me_cloud_config.yaml`. Never overwrite an existing file without `--force`. Without a config file, `create`, `go` and `setup` print a hint to run `init`.

4. `completion [--install]`: print the bash completion script (argcomplete), or write it to bash-completion's user folder (`$BASH_COMPLETION_USER_DIR/completions`, else `${XDG_DATA_HOME:-~/.local/share}/bash-completion/completions/take-me-cloud`). It completes commands and options (options only once `-` is typed), Colab session names (from the Colab CLI's session store), `--gpu`/`--tpu` values and configured teamspaces. Completion must not import lightning_sdk.

## Configuration

1. Read from `~/.config/take_me_cloud_config.yaml`.
   - Only what the file sets is used: no built-in defaults, no packaged default files. A key left out, null or an empty list means "nothing". Without the file, machines are created bare.
   - An unknown key at any level is an error naming the file and the allowed keys.
   - Command-line flags override the file for that command only.
   - Keys: `github_user` (text), `env` (list), `bash_history` (list), `setup_commands` (list), `vscode_settings` (mapping), `vscode_extensions` (list), `colab:` (`gpu`, `tpu`, `high_mem`, `vscode_extensions`), `lightning:` (`machine`, `cloud`, `teamspaces` with `name` and optional `machine`, `vscode_extensions`).
   - A cloud's `vscode_extensions`, when the key is present (even empty), replaces the top-level list for that cloud. The lists are never merged.
   - `github_user` is the owner of a repository given as a bare `NAME` (in `go` and `--clone`). Without it, a bare `NAME` is an error that says to pass `OWNER/NAME` or set `github_user`.

## Setup of a machine

1. One bash script, the same for both platforms, run by `create`, `go` and `setup` (skipped with `--no-setup`). Each step runs only when configured. All local inputs are read before the machine is changed. Running it again is safe.
   1. Export the local variables named in `env` (unset ones are skipped with a warning). Colab has no environment API, so they are exported from `~/.bashrc` (mode 600, replacing earlier values). Lightning stores them in the studio's environment through the SDK.
   2. Add `bash_history` to the HISTFILE of an interactive shell (else `~/.bash_history`), without duplicates.
   3. With `--clone REPO`: clone `OWNER/NAME`, a bare `NAME` under `github_user`, or a URL into `$HOME` (both platforms). Keep an existing clone. Private GitHub repositories use `GH_TOKEN` without writing it to `.git/config`. Write `vscode_settings` (when set) as `.vscode/settings.json`.
   4. Run `setup_commands` in order. The first failure fails the setup. They can't read the rest of the script from stdin.
   5. Install the platform's VS Code extensions into `~/.vscode-server/extensions`, where VS Code Remote-SSH reads them, so they are installed without asking (workspace `recommendations` only prompt). Use a VS Code server downloaded for this, matching the local `code --version` commit (else the latest stable), and delete it afterwards. Skip the download when every extension is already there. A failure only warns.

2. `go REPO` = `create NAME --replace --clone REPO`, where NAME is the repository name.

3. `go --vscode` (both platforms): after `go`, open the cloned repository in a new local VS Code window over Remote-SSH (`code --new-window --folder-uri vscode-remote://ssh-remote+HOST/PATH`), with PATH from the machine's `$HOME`. The local `code` command and the Remote - SSH extension (`ms-vscode-remote.remote-ssh`) are checked before any machine is created or replaced.

## Google Colab

1. Wrap the `colab` command installed with this package (next to the interpreter, else on PATH). Its own Google sign-in and session store are used. No custom login code.

2. `list` / `ls`: `colab sessions`.

3. `create NAME [--gpu T4|L4|G4|H100|A100 | --tpu V5E1|V6E1] [--high-mem] [--clone REPO] [--replace] [--no-setup]`: accelerator from the flags, else `colab.gpu`/`colab.tpu`/`colab.high_mem`, else a CPU runtime. An existing local session with that name is an error unless `--replace`, which stops it first. Allocate with `colab new`, then run the setup over `ssh colab bash -s` (the user's `Host colab`; never `colab ssh -s NAME`).

4. `go REPO [--gpu|--tpu] [--high-mem] [--vscode]`, `setup NAME [--clone REPO]`, `stop NAME | --all`.

5. SSH access to Colab is the user's own `~/.ssh/config` (a `Host colab` entry with `ProxyCommand colab ssh --proxy-mode`, for the one active session); take-me-cloud has no `ssh` command for Colab and never edits `~/.ssh/config` for it. `go --vscode` connects to the host `colab`, and before creating anything checks with `ssh -G colab` that its ProxyCommand runs `--proxy-mode`, else an error that points to the entry in docs/colab.md.

6. `patch-ipykernel`: make a uv project's own `ipykernel` start on Colab. Colab's `/etc/ipython/ipython_config.py` sets `IPKernelApp.kernel_class = 'google.colab._kernel.Kernel'` and loads the `google.colab` extension for every IPython process, which the project's `.venv` cannot import. Not part of `create`, `go` or `setup`; the user runs it by hand, **on the Colab machine**, from the repository root. It needs no session and no config file, takes no options, and does not import `lightning_sdk` or call the `colab` command.
   1. The project is the current directory. Its Python is `./.venv/bin/python`, its kernel name the directory's basename and its display name `Python (NAME)`. Without `./.venv/bin/python` it is an error that says to run it from the repository root after `uv sync`.
   2. Without Colab's IPython config (no `/etc/ipython/ipython_config.py` that mentions `google.colab`) there is nothing to patch: say so and exit 0. This check comes first.
   3. The venv must import `ipykernel`, else an error that points to `uv add --dev ipykernel`. take-me-cloud never installs it.
   4. Register the kernel with the venv's own `ipykernel.kernelspec.install(user=True, ...)`, then add `--IPKernelApp.kernel_class=ipykernel.ipkernel.IPythonKernel` and `--InteractiveShellApp.extensions=[]` to the `argv` of its `kernel.json` (a JSON edit). Both are needed: the first alone fails on importing `google`. Running it again replaces the kernel and never repeats a flag.
   5. Each project root has its own kernel name, so several projects can share a runtime. The venv's own `python3` kernelspec is left alone.
   6. Print the kernel name and say to reload the VS Code window and pick it.

## Lightning AI

1. Authentication is lightning_sdk's own (`LIGHTNING_API_KEY` and `LIGHTNING_USER_ID`, or `lightning login`). No custom login code.

2. `list` / `ls`: studios in every teamspace the user is a member of (personal, organizations, other users' teamspaces), grouped by `owner/teamspace`, with name, machine and status. Only the user's own studios unless `--all`, which adds a USER column.

3. `create NAME`: teamspace from `--teamspace`, else chosen from `lightning.teamspaces`, else from all accessible teamspaces (no prompt when there is one). Machine from `--machine`, else the teamspace's `machine`, else `lightning.machine`; with none, an error before anything is created or deleted (never the SDK's default machine). Cloud from `--cloud` or `lightning.cloud`. An existing studio with that name in any teamspace is an error unless `--replace`, which deletes it first. Start with the SDK's own progress bar, run the setup, then add the host to `~/.ssh/config` (`--no-ssh` skips it).

4. `go` takes `--vscode` (see Setup of a machine, item 3), through the studio's own SSH host, so not with `--no-ssh`.

5. `setup NAME`, `start NAME [-m]` (machine chosen as in `create`), `stop NAME`, `switch NAME -m MACHINE`, `delete NAME [-y]` (also removes the SSH host). `-t/--teamspace` picks the studio when the name is in several teamspaces.

6. `ssh-sync [--all]`: make the Lightning hosts in `~/.ssh/config` exactly the studios from `list`. Use the SDK's standard: the `~/.ssh/lightning_ed25519` key (created and registered as `lightning` does) and its Host entry format. Never change a non-Lightning host (a Host block whose HostName is not `ssh.lightning.ai`). Remove hosts whose studio is gone. Studio names are host names, so refuse duplicates across teamspaces before writing anything. Write atomically, keeping `config.bak`.
