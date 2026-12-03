Create a CLI named "take-me-cloud".

REMEMBER: AGENT.md is the entry point for the agent.

The CLI supports two kinds of compute, each a subcommand group:

- `take-me-cloud lightning ...` (alias `ln`): Lightning AI studios, through `lightning_sdk`.
- `take-me-cloud colab ...`: Google Colab runtimes, through Google's official Colab CLI (`colab`, package `google-colab-cli`).

Both groups offer the same lifecycle where the platform allows it: list, create, go, setup.

General:

1. `--version` / `-v` prints the version. `--help`, `--version` and every `colab` command must not import `lightning_sdk`.

2. Configuration is read from `~/.config/take_me_cloud_config.yaml`. The file is optional; every key has a default. Relative paths in it start at `~/.config`. Top-level keys: `github_user`, `env`, `setup_commands`, `bash_history` (a list, inline), `bash_history_file`, `vscode_settings` (a mapping, written inline), `vscode_settings_json`, plus `lightning:` (`machine`, `cloud`, `teamspaces`, `vscode_extensions`) and `colab:` (`gpu`, `tpu`, `high_mem`). An old 0.2 `Lightning AI:` section gives an error that says how to rename it.

3. Setup of a new machine (both providers, skipped with `--no-setup`), as one bash script:
   - add the commands from the bash history file (packaged `take_me_cloud/bash_history`, or `bash_history_file`) to the machine's HISTFILE, without duplicates;
   - export the local variables named in `env` (default GH_TOKEN, HF_TOKEN). Lightning stores them in the studio's environment through the SDK; Colab has no such API, so they are exported from `~/.bashrc` (mode 600);
   - with `--clone REPO`, clone it (OWNER/NAME, a bare NAME under `github_user`, or a URL) into the working directory (`$HOME` on Lightning, `/content` on Colab), using GH_TOKEN for private repositories without writing it to `.git/config`, and write `.vscode/settings.json` from `vscode_settings` if set, else the file `vscode_settings_json` (default: the packaged file);
   - run `setup_commands` (default: install codex and pixi);
   - Lightning only: install `lightning.vscode_extensions` with the studio's VS Code server, if one is present.
   All local inputs are read before any machine is changed.

4. `go REPO` = `create NAME --replace --clone REPO`, where NAME is the repository name.

Lightning AI:

5. Authentication is lightning_sdk's own (LIGHTNING_API_KEY and LIGHTNING_USER_ID, or `lightning login`). No custom login code.

6. `list` / `ls`: studios in every teamspace the user is a member of (personal, organizations, and other users' teamspaces), grouped by `owner/teamspace`, with name, machine and status. Only the user's own studios unless `--all` (which adds a USER column).

7. `ssh-sync`: make the Lightning hosts in `~/.ssh/config` exactly the studios from `list` (`--all` likewise). Use the SDK's standard: the `~/.ssh/lightning_ed25519` key (created and registered as `lightning` does) and its Host entry format. Never change a non-Lightning host (a Host block whose HostName is not ssh.lightning.ai). Remove Lightning hosts whose studio is gone. Studio names are host names, so refuse duplicates across teamspaces before writing anything. Write atomically, keeping `config.bak`. Syncing `~/.ssh/config` is Lightning only.

8. `create NAME`: teamspace from `--teamspace`, else chosen interactively from `lightning.teamspaces`, else from all accessible teamspaces (no prompt when there is one). Machine from `--machine`, else the teamspace's `machine`, else `lightning.machine`. Cloud from `--cloud` or `lightning.cloud`. An existing studio with that name in any teamspace is an error unless `--replace`, which deletes it first. Start with the SDK's own progress bar, run the setup, then add the host to `~/.ssh/config` (`--no-ssh` skips it).

9. `setup NAME`, `start NAME [-m]`, `stop NAME`, `switch NAME -m MACHINE`, `delete NAME [-y]` (also removes the SSH host). `-t/--teamspace` picks the studio when the name is in several teamspaces.

Google Colab:

10. Wrap the `colab` command installed with this package (next to the interpreter, else on PATH). Its own Google sign-in and session store are used.

11. `list` / `ls`: `colab sessions`.

12. `create NAME [--gpu T4|L4|G4|H100|A100 | --tpu V5E1|V6E1] [--high-mem]`: defaults from the `colab:` section, else CPU. An existing local session with that name is an error unless `--replace`, which stops it first. Allocate with `colab new`, then run the setup over `colab ssh -s NAME -- bash -s`.

13. `setup NAME`, `stop NAME | --all`, `ssh NAME [-- CMD ...]`.
