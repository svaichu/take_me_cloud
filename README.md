# take-me-cloud

`take-me-cloud` is a CLI for working with Lightning AI studios from your shell. It can list every studio you can access, sync Lightning SSH entries into `~/.ssh/config`, create or replace studios from a local config file, and bootstrap a fresh studio for repository work.

## Introduction

The CLI authenticates with Lightning AI through `LIGHTNING_API_KEY` and either `LIGHTNING_USER_ID` or `LIGHTNING_USERNAME`. It uses those credentials to discover your organizations, teamspaces, and studios.

## Installation

```bash
pip install take_me_cloud
```

```bash
uv tool install take_me_cloud
```

For development:

```bash
pip install -e .
```

## Configuration

Create `~/.config/take_me_cloud_config.yaml` with a `Lightning AI` section:

```yaml
Lightning AI:
  machine_default: T4
  cloud_provider: AWS
  teamspace:
    - name: rwth-gut/skillcomp
      owner_type: org
    - name: vaishnavahari/myml
      owner_type: user
      machine_default: CPU
```

`teamspace` entries are shown interactively when you create a studio. Each entry must use `owner/teamspace` naming.

## Usage

### List studios

```bash
take-me-cloud --list
take-me-cloud -ls
```

The output is grouped by teamspace and shows the studio name, owner, machine type, and current state.

### Sync SSH config

```bash
take-me-cloud --lock-ssh
```

This preserves non-Lightning SSH hosts, removes stale Lightning entries, and writes the current accessible studios into `~/.ssh/config`.

### Create or replace a studio

```bash
take-me-cloud --create-replace my-studio
```

The CLI prompts for a teamspace from the config file, deletes any existing studio with the same name, starts the replacement with the configured machine type, and appends common setup commands to `~/.bash_history`.

### Go studio

```bash
take-me-cloud --go-studio my-repo
```

This creates or replaces a studio, clones `svaichu/my-repo` into the studio home directory, writes `.vscode/settings.json`, and installs the requested VS Code extensions on the remote environment.

### Set up a Colab VM

Start the Colab VM yourself and make sure `ssh colab` works, then run:

```bash
take-me-cloud --colab
take-me-cloud --colab other-host
```

This adds your bash history commands to the VM and installs [Codex](https://chatgpt.com/codex) and [pixi](https://pixi.sh). If `GH_TOKEN` or `HF_TOKEN` are set in your shell, they are exported from the VM's `~/.bashrc` (stored there in plain text). It does not need Lightning credentials. The config file is only needed for bash history commands.

### Bash history commands

New Lightning studios and Colab VMs get your commands added to their bash history file (`HISTFILE`, normally `~/.bash_history`), so they show up in Ctrl+R search. List them under the top-level `bash_history` key in `~/.config/take_me_cloud_config.yaml`:

```yaml
bash_history:
  - uv sync --active
  - uv pip list

Lightning AI:
  machine_default: T4
```

Commands already in the history are not repeated. Quote a command that contains `: ` or ` #`. Without this key, no history is added.

### Version

```bash
take-me-cloud --version
take-me-cloud -v
```

## Development

Run the tests with:

```bash
uv run python -m unittest discover -s tests -v
```

## Project Layout

- `take_me_cloud/base.py`: Lightning helpers and SSH/config logic
- `take_me_cloud/cli.py`: Argument parsing and command dispatch
- `take_me_cloud/colab.py`: Colab VM setup over SSH
- `take_me_cloud/history.py`: Config location and bash history helpers
- `tests/`: Unit tests for the core flows
