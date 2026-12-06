# Google Colab guide

take-me-cloud drives Colab through Google's official [Colab CLI](https://github.com/googlecolab/google-colab-cli) (the `colab` command, installed with take-me-cloud). A Colab **session** is a named runtime. You pick the name and use it in every command.

## Before you start

- **SSH key.** The setup runs over the Colab CLI's SSH connection, so you need `~/.ssh/id_ed25519` or `~/.ssh/id_ecdsa`. Create one with `ssh-keygen -t ed25519` if you don't have it.
- **SSH access.** take-me-cloud doesn't open shells. You reach a runtime with plain `ssh`, through two entries you add to `~/.ssh/config` once. See [SSH access](#ssh-access).
- **Sign-in.** The first `take-me-cloud colab` command prints a Google sign-in link and asks for the code it shows you. The Colab CLI keeps the sign-in, so you do this once.
- **Config file.** Optional, but it is where your setup comes from. `take-me-cloud init` creates one from a template. See [Configuration](configuration.md).

## Create a runtime

```bash
take-me-cloud colab create box                      # accelerator from your config, else CPU
take-me-cloud colab create box --gpu T4             # T4, L4, G4, H100 or A100
take-me-cloud colab create box --tpu V5E1           # V5E1 or V6E1
take-me-cloud colab create box --gpu A100 --high-mem
```

`create` allocates the runtime, then runs the [setup](setup.md) on it: history, tokens, setup commands and VS Code extensions.

| Option | What it does |
| --- | --- |
| `--gpu GPU` | Use a GPU: `T4`, `L4`, `G4`, `H100` or `A100`. |
| `--tpu TPU` | Use a TPU: `V5E1` or `V6E1`. Can't be combined with `--gpu`. |
| `--high-mem` | Use a high-RAM machine (Colab Pro). |
| `--clone REPO` | Also clone a repository, with your `vscode_settings`. |
| `--replace` | Stop an existing session with this name first, instead of failing. |
| `--no-setup` | Just allocate the runtime. |

Without `--gpu` or `--tpu`, `colab.gpu` or `colab.tpu` from your config is used. If neither is set, you get a CPU runtime. Without `--high-mem`, `colab.high_mem` decides.

## Go straight to a project

`go` gives you a fresh runtime for one repository. It is the same as `create NAME --replace --clone REPO`, with the session named after the repository:

```bash
take-me-cloud colab go my-project --gpu T4      # github_user/my-project, from your config
take-me-cloud colab go someone/their-project    # any owner
take-me-cloud colab go https://gitlab.com/me/my-project.git
```

A bare `NAME` uses `github_user` from your config as the owner. If `github_user` is not set, pass `OWNER/NAME`.

The repository is cloned into the runtime's home folder, `~/my-project`.

| Option | What it does |
| --- | --- |
| `--gpu`, `--tpu`, `--high-mem` | As for `create`. |
| `--vscode` | When the runtime is ready, open the repository in VS Code. See [Open it in VS Code](#open-it-in-vs-code). |

## Open it in VS Code

```bash
take-me-cloud colab go my-project --gpu T4 --vscode
```

After the usual `go`, this opens `~/my-project` on the runtime in a new VS Code window, connected over Remote-SSH to the host `colab`:

```
code --new-window --folder-uri vscode-remote://ssh-remote+colab/root/my-project
```

Your `vscode_extensions` are already installed on the runtime by the [setup](setup.md#vs-code), and `vscode_settings` is in the repository.

What you need on your computer, all checked before the runtime is created, so a missing piece costs nothing:

- VS Code's `code` command on PATH.
- The **Remote - SSH** extension (`code --install-extension ms-vscode-remote.remote-ssh`).
- The `Host colab` entry from [SSH access](#ssh-access), which reaches your one active session. take-me-cloud checks it with `ssh -G` and never edits `~/.ssh/config` for Colab.

## SSH access

The Colab CLI can act as an OpenSSH `ProxyCommand` (`colab ssh --proxy-mode`). Add this entry to `~/.ssh/config` once, and your active runtime is reachable with plain `ssh`, `scp`, `rsync` and VS Code:

```
# Your only active session, as `ssh colab`.
Host colab
    ProxyCommand colab ssh --proxy-mode
    User root
    IdentityFile ~/.ssh/id_ed25519
    IdentitiesOnly yes
    StrictHostKeyChecking no
    UserKnownHostsFile /dev/null
    LogLevel ERROR
    ServerAliveInterval 30
```

Then:

```bash
ssh colab                                   # a shell on your only active session
ssh colab nvidia-smi                        # one command
```

Your cloned repository is in the home folder, so start with `cd ~/my-project`. The tokens from `env` are exported from the runtime's `~/.bashrc`, so every shell has them.

- `colab` must be on PATH for ssh. With `uv tool install take_me_cloud`, it is in `~/.local/share/uv/tools/take-me-cloud/bin/`: link it into `~/.local/bin`, or use the full path in `ProxyCommand`.
- Connecting to a session that doesn't exist makes the Colab CLI **create** it, as a new runtime. Mind the session name you type, and close VS Code windows on runtimes you've stopped.

## Run the setup again

```bash
take-me-cloud colab setup box
take-me-cloud colab setup box --clone my-project
```

Use this after you change your config, or to clone another repository onto a running session. Running the setup twice is safe: history isn't duplicated, an existing clone is kept, and installed extensions are not downloaded again.

## uv projects and the Jupyter kernel

If your project uses uv, its `.venv` has its own `ipykernel`. On Colab that kernel does not start, and VS Code shows:

```text
Failed to start the Kernel.
[IPKernelApp] CRITICAL | Bad config encountered during initialization: The 'kernel_class' trait of
<ipykernel.kernelapp.IPKernelApp object> instance must be a type, but 'google.colab._kernel.Kernel' could not be imported.
```

Colab's IPython settings apply to every kernel on the runtime and point at Colab's own kernel class, which your venv can't import. `patch-ipykernel` registers the venv's kernel with two overrides that undo this. Run it **on the runtime**, from the repository root, after `uv sync`:

```bash
ssh colab-my-project
cd ~/my-project
uv add --dev ipykernel     # once, if the project does not have it yet
uv sync
take-me-cloud colab patch-ipykernel
```

Then reload the VS Code window and pick **Python (my-project)** from the kernel list.

- The kernel is named after the folder, so every project on the runtime gets its own: `my-project`, `other-project`, and so on. Running the command again replaces that project's kernel.
- It takes no options and needs no session or config file. It uses `./.venv`, so it must be run from the repository root.
- take-me-cloud has to be installed on the runtime. To have it on every new one, add `uv tool install take_me_cloud` to `setup_commands` in your [config](configuration.md).
- The kernel does not have Colab's own extras, such as `drive.mount`. Mount Drive from your own machine with `colab drivemount -s NAME` instead.
- On a machine that is not Colab, it says there is nothing to patch and does nothing.

## List and stop

```bash
take-me-cloud colab list       # or: ls
take-me-cloud colab stop box
take-me-cloud colab stop --all
```

A runtime uses your Colab compute units for as long as it runs, so stop it when you're done.

## More from the Colab CLI

The `colab` command is installed alongside take-me-cloud. Use it directly for anything else, with the same session names:

```bash
colab upload -s box data.csv /content/data.csv           # local path, then remote path
colab download -s box /content/results.csv results.csv   # remote path, then local path
colab drivemount -s box                                  # mount Google Drive
colab --help                                             # everything else
```

## When something goes wrong

| Message | What to do |
| --- | --- |
| `Colab session 'box' already exists. Pass --replace to recreate it.` | Use another name, or `--replace` to stop the old one first. `go` always replaces. |
| `'my-project' has no owner. Pass OWNER/my-project or set 'github_user' ...` | Add `github_user` to your config, or pass `OWNER/NAME`. |
| `GH_TOKEN is not set locally, skipping it.` | Export the variable in your shell before running take-me-cloud. Without `GH_TOKEN`, private repositories can't be cloned. |
| `Setup on Colab session 'box' failed (colab exited with 1).` | A setup step failed. The output above the message shows which one. Fix it, then run `take-me-cloud colab setup box`. |
| `The Colab CLI is not installed.` | Reinstall take-me-cloud, or run `uv tool install google-colab-cli`. |
| `--vscode needs VS Code's Remote - SSH extension.` | Run `code --install-extension ms-vscode-remote.remote-ssh`, then try again. |
| `--vscode connects to the SSH host colab, but ~/.ssh/config doesn't send it through the Colab CLI.` | Add the `Host colab` entry from [SSH access](#ssh-access). |
| ``no .venv in /path. Run it from the repository root, after `uv sync`.`` | `patch-ipykernel` looks for `./.venv`. `cd` to the repository root and run `uv sync`. |
| `the venv has no ipykernel.` | Run `uv add --dev ipykernel` and `uv sync`, then `patch-ipykernel` again. |
