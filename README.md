# take-me-cloud

One CLI to create, set up and reach cloud machines on **Lightning AI** studios and **Google Colab** runtimes.

Both providers get the same workflow:

| | Lightning AI | Google Colab |
| --- | --- | --- |
| List machines | `take-me-cloud ln list` | `take-me-cloud colab list` |
| Create and set up | `take-me-cloud ln create NAME` | `take-me-cloud colab create NAME` |
| Recreate from a repo | `take-me-cloud ln go REPO` | `take-me-cloud colab go REPO` |
| Re-run setup | `take-me-cloud ln setup NAME` | `take-me-cloud colab setup NAME` |
| Stop | `take-me-cloud ln stop NAME` | `take-me-cloud colab stop NAME` |
| Shell | `ssh NAME` (after `ssh-sync`) | `take-me-cloud colab ssh NAME` |

The setup on every new machine adds your favourite commands to its bash history, passes on `GH_TOKEN` and `HF_TOKEN`, optionally clones a repository with your `.vscode/settings.json`, and installs [Codex](https://chatgpt.com/codex) and [pixi](https://pixi.sh).

## Installation

```bash
uv tool install take_me_cloud
```

```bash
pip install take_me_cloud
```

This also installs [lightning-sdk](https://pypi.org/project/lightning-sdk/) and Google's [Colab CLI](https://github.com/googlecolab/google-colab-cli). For development:

```bash
pip install -e .
```

## Signing in

**Lightning AI** uses lightning-sdk's own sign-in: set `LIGHTNING_API_KEY` and `LIGHTNING_USER_ID` in your shell, or run `lightning login` once.

**Google Colab** uses the Colab CLI's sign-in: the first `take-me-cloud colab` command shows a Google URL and asks for the code it gives you. Running setup and `colab ssh` needs an SSH key at `~/.ssh/id_ed25519` or `~/.ssh/id_ecdsa` (`ssh-keygen -t ed25519`).

## Configuration

Everything is optional. Create `~/.config/take_me_cloud_config.yaml` to change the defaults:

```yaml
github_user: svaichu            # owner for `go NAME` and `--clone NAME`
env: [GH_TOKEN, HF_TOKEN]       # local variables passed to new machines
setup_commands:                 # run on every new machine
  - curl -fsSL https://chatgpt.com/codex/install.sh | CODEX_NON_INTERACTIVE=1 sh
  - curl -fsSL https://pixi.sh/install.sh | sh
bash_history:                   # added to each new machine's bash history
  - uv sync --active
  - git status
# or point to a file instead (ignored when bash_history is set):
# bash_history_file: ~/my_bash_history         # default: the packaged list
vscode_settings:                # written to .vscode/settings.json of a cloned repo
  python.testing.pytestEnabled: false
  python.testing.unittestEnabled: true
# or point to a file instead (ignored when vscode_settings is set):
# vscode_settings_json: ~/my_vscode_settings.json  # default: the packaged file

lightning:
  machine: CPU                  # default machine
  cloud: AWS                    # optional cloud provider or account
  teamspaces:                   # offered when creating a studio
    - name: vaishnavahari/myml
    - name: rwth-gut/skillcomp-ws
      machine: T4               # per-teamspace default machine
  vscode_extensions:
    - ms-python.python
    - lfs.vscode-emacs-friendly
    - ms-toolsai.jupyter

colab:
  gpu: T4                       # or tpu: V5E1; omit both for CPU
  high_mem: false               # Colab Pro
```

Relative paths start at `~/.config`. Without `lightning.teamspaces`, `create` lets you choose from every teamspace you can access.

> Coming from 0.2? Rename `Lightning AI:` to `lightning:`, `machine_default` to `machine`, `cloud_provider` to `cloud` and `teamspace` to `teamspaces`. `owner_type` is no longer needed.

## Lightning AI

```bash
take-me-cloud ln list                       # your studios in every teamspace, grouped by teamspace
take-me-cloud ln list --all                 # include studios of other members
take-me-cloud ln ssh-sync                   # write your studios to ~/.ssh/config
take-me-cloud ln create box -m T4           # create, start, set up, add to ~/.ssh/config
take-me-cloud ln create box --replace --clone svaichu/proj -t rwth-gut/skillcomp-ws
take-me-cloud ln go proj                    # = create proj --replace --clone github_user/proj
take-me-cloud ln setup box --clone proj     # run the setup again on a running studio
take-me-cloud ln start box -m L4
take-me-cloud ln switch box -m A100
take-me-cloud ln stop box
take-me-cloud ln delete box                 # asks first; -y to skip
```

### SSH config

`ssh-sync` makes the Lightning hosts in `~/.ssh/config` exactly your studios, in the same format `lightning ssh configure` uses, with the `~/.ssh/lightning_ed25519` key (created and added to your account if missing). Hosts that are not Lightning studios are never touched, Lightning hosts for deleted studios are removed, and the previous file is kept as `~/.ssh/config.bak`. Studio names become host names, so they must be unique across teamspaces. `create` and `delete` update the one host they change.

## Google Colab

```bash
take-me-cloud colab list
take-me-cloud colab create box --gpu A100   # T4, L4, G4, H100, A100, or --tpu V5E1/V6E1
take-me-cloud colab create box --replace --high-mem --clone svaichu/proj
take-me-cloud colab go proj --gpu T4
take-me-cloud colab setup box
take-me-cloud colab ssh box                 # interactive shell in /content
take-me-cloud colab ssh box -- nvidia-smi   # one command
take-me-cloud colab stop box                # or --all
```

On Colab, tokens are exported from the runtime's `~/.bashrc` (readable only by you), because runtimes have no environment API. Repositories are cloned into `/content`. For anything else, the `colab` command is also available directly (`colab exec`, `colab upload`, `colab drivemount`, ...).

## Bash history

New machines get the commands in `take_me_cloud/bash_history` (or `bash_history_file`) added to their bash history, so they show up in Ctrl+R. One command per line; `#` lines are skipped; commands already present are not repeated. An installed copy only sees edits to the packaged file after reinstalling, so prefer `bash_history_file`.

## Development

```bash
uv run python -m unittest discover -s tests -v
```

The tests mock both providers. To also run the read-only checks against your Lightning account:

```bash
TMC_LIVE_TESTS=1 uv run python -m unittest tests.test_lightning -v
```

## Project layout

- `take_me_cloud/cli.py`: argument parsing and dispatch
- `take_me_cloud/config.py`: the config file and its defaults
- `take_me_cloud/bootstrap.py`: the setup script shared by both providers
- `take_me_cloud/lightning.py`: Lightning AI studios through lightning-sdk
- `take_me_cloud/colab.py`: Colab runtimes through the Colab CLI
- `take_me_cloud/sshconfig.py`: Lightning hosts in `~/.ssh/config`
- `take_me_cloud/ui.py`: tables and prompts
- `take_me_cloud/bash_history`, `take_me_cloud/vscode_settings.json`: packaged defaults
- `tests/`: unit tests and opt-in live tests
