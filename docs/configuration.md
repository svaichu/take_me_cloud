# Configuration

Everything take-me-cloud does to a new machine comes from one file:

```
~/.config/take_me_cloud_config.yaml
```

## Getting started

```bash
take-me-cloud init            # writes a commented template
take-me-cloud init --force    # replaces an existing file with the template
```

The template switches on a few common things (`GH_TOKEN` and `HF_TOKEN`, uv, the Python extension) and leaves the rest commented out, with a note on each key. `init` never overwrites your file unless you pass `--force`. Until a config file exists, `create`, `go` and `setup` remind you to run `init`.

## The rules

- **Only what you write is used.** There are no built-in defaults. A key you leave out, or set to nothing (`[]` or an empty value), means "do nothing": no tokens, no history, no setup commands, no extensions.
- **Typos are errors.** An unknown key, at any level, stops the command with a message that names the file and lists the allowed keys. Nothing is silently ignored.
- **Flags win, for one command.** A command-line flag such as `--gpu A100` or `-m L4` overrides the file for that command only.
- **No file is fine.** Without it, machines are created bare.

## A complete example

```yaml
# Owner of a repository given as a bare NAME: `go my-project` = your-github-name/my-project.
github_user: your-github-name

# Local variables passed to every new machine. Names only; the values come from your shell.
env:
  - GH_TOKEN          # also lets --clone fetch private GitHub repositories
  - HF_TOKEN

# Added to the bash history of every new machine, so they're under Ctrl+R. Duplicates are skipped.
# Quote a command that contains ": " or " #".
bash_history:
  - uv sync
  - source .venv/bin/activate
  - nvidia-smi

# Run on every new machine, in order. The setup stops at the first failure.
setup_commands:
  - curl -LsSf https://astral.sh/uv/install.sh | sh
  - curl -fsSL https://pixi.sh/install.sh | sh

# Written as .vscode/settings.json into a repository cloned with --clone or go.
vscode_settings:
  python.testing.unittestEnabled: true
  editor.formatOnSave: true

# VS Code extensions installed on every machine, for VS Code Remote-SSH.
vscode_extensions:
  - ms-python.python
  - ms-toolsai.jupyter

colab:
  gpu: T4                       # or tpu: V5E1. Leave both out for a CPU runtime
  high_mem: false               # high-RAM machine (Colab Pro)
  # vscode_extensions: []       # a list here replaces the top-level one on Colab

lightning:
  machine: CPU                  # machine when --machine is not given
  cloud: AWS                    # cloud provider or cloud account
  teamspaces:                   # offered when creating a studio
    - name: me/my-teamspace
    - name: my-org/research
      machine: T4               # this teamspace's machine, instead of lightning.machine
  vscode_extensions:            # Lightning's own list, replacing the top-level one
    - ms-python.python
```

## Keys

### Shared by both clouds

| Key | Type | What it does | When left out |
| --- | --- | --- | --- |
| `github_user` | text | Owner for a bare repository `NAME` in `go NAME` and `--clone NAME`. | You must pass `OWNER/NAME`. |
| `env` | list | Names of local variables to pass to the machine. See [tokens](setup.md#tokens). | No variables are passed. |
| `bash_history` | list | Commands added to the machine's bash history. | History is left as it is. |
| `setup_commands` | list | Shell commands run on the machine, in order. | Nothing is run. |
| `vscode_settings` | mapping | Written as `.vscode/settings.json` into a cloned repository. | No settings file is written. |
| `vscode_extensions` | list | Extension IDs installed on the machine. See [VS Code](setup.md#vs-code). | None, unless a cloud has its own list. |

### `colab:`

| Key | Type | What it does | When left out |
| --- | --- | --- | --- |
| `gpu` | text | `T4`, `L4`, `G4`, `H100` or `A100`. | No GPU. |
| `tpu` | text | `V5E1` or `V6E1`. Only one of `gpu` and `tpu`. | No TPU. |
| `high_mem` | true/false | High-RAM machine (Colab Pro). | Standard RAM. |
| `vscode_extensions` | list | Replaces the top-level list on Colab. `[]` means none. | The top-level list is used. |

### `lightning:`

| Key | Type | What it does | When left out |
| --- | --- | --- | --- |
| `machine` | text | Machine for `create` and `start`, such as `CPU`, `T4`, `L4` or `A100`. | You must pass `--machine`, unless the teamspace has its own `machine`. |
| `cloud` | text | Cloud provider or cloud account for new studios. | Lightning chooses. |
| `teamspaces` | list | Teamspaces offered by `create`. Each is `OWNER/TEAMSPACE`, or `{name: OWNER/TEAMSPACE, machine: T4}`. | `create` offers every teamspace you can access. |
| `vscode_extensions` | list | Replaces the top-level list on Lightning. `[]` means none. | The top-level list is used. |

## Per-cloud extension lists

The top-level `vscode_extensions` applies everywhere. A cloud's own `vscode_extensions` **replaces** it for that cloud. The lists are never merged:

```yaml
vscode_extensions: [ms-python.python, ms-toolsai.jupyter]
colab:
  vscode_extensions: []                              # none on Colab
lightning:
  vscode_extensions: [ms-python.python, eamodio.gitlens]   # this exact list on Lightning
```

## Common errors

| Message | Meaning |
| --- | --- |
| `Unknown key 'gpus' in 'colab'. Allowed: gpu, high_mem, tpu, vscode_extensions.` | A typo, or a key from an older version. Use one of the allowed keys. |
| `'env' must be a list of strings.` | Write a list (`env: [GH_TOKEN]`), not a single value. |
| `Set only one of 'colab.gpu' and 'colab.tpu'.` | A runtime has either a GPU or a TPU. |
| `... is not valid YAML` | Check the indentation and quoting around the reported line. |
