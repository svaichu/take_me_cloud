# What the setup does

`create`, `go` and `setup` run the same setup on Google Colab and Lightning AI. It is one bash script, built from your [config](configuration.md) and run on the machine. Each step is left out when you haven't configured it. `--no-setup` skips the whole setup.

In order:

1. **Tokens:** export the variables in `env`.
2. **Shell history:** add `bash_history` to the history file.
3. **Repository:** with `--clone REPO` (or `go`), clone it and write `vscode_settings` into it.
4. **Setup commands:** run `setup_commands`, stopping at the first failure.
5. **VS Code extensions:** install the cloud's `vscode_extensions`.

Before anything happens on the machine, take-me-cloud reads everything it needs on your computer: the config file, token values and repository name. So a mistake fails before the machine is changed. Running the setup again is safe.

## Tokens

Only the variables named in `env` are passed, with their values from your current shell. A variable that is not set locally is skipped with a warning (`GH_TOKEN is not set locally, skipping it.`).

| | Where the variables go |
| --- | --- |
| **Colab** | Exported from the runtime's `~/.bashrc`, which is made readable only by you. Runtimes have no environment API, so this is how every new shell gets them. Running the setup again replaces the old values instead of adding lines. |
| **Lightning** | Stored in the studio's environment through the Lightning API. Nothing is written to a file. |

## Shell history

The commands in `bash_history` are appended to the machine's history file, the `HISTFILE` of an interactive shell, else `~/.bash_history`. Commands already there are not added again, so the list stays clean when you re-run the setup. Use `$HOME` rather than a fixed path in commands, because home folders differ between machines.

## Repository

`--clone` and `go` accept:

| You write | Cloned from |
| --- | --- |
| `my-project` | `https://github.com/<github_user>/my-project.git` |
| `someone/their-project` | `https://github.com/someone/their-project.git` |
| a URL (`https://...`, `git@...`) | that URL |

The repository is cloned into the machine's home folder (`~/my-project`) on both clouds. If it is already there, it is kept as is.

**Private repositories** clone with `GH_TOKEN`, so add it to `env`. The token is given to git only for the clone and is never written into `.git/config`.

When `vscode_settings` is set, it is written as `.vscode/settings.json` in the repository, replacing any that is there.

## Setup commands

`setup_commands` run one after another, each shown before it runs (`+ command`). A command that fails stops the setup, and take-me-cloud reports the failure. The commands can't read from your terminal, so use non-interactive installers, such as `CODEX_NON_INTERACTIVE=1`.

## VS Code

VS Code's Remote-SSH extension keeps a remote's extensions in `~/.vscode-server/extensions` on that machine. take-me-cloud installs your extensions there, so they are already in place when VS Code connects. VS Code doesn't ask you to install anything.

How it works:

1. If every extension is already installed, nothing is downloaded.
2. Otherwise, a VS Code server is downloaded to a temporary folder. It is the build that matches the VS Code on your computer (from `code --version`), or the latest release if `code` isn't found.
3. That server installs the missing extensions, with their dependencies, into `~/.vscode-server/extensions`, and is then deleted.

The download is about 250 MB. If it fails, or an extension can't be installed, you get a warning and the rest of the setup carries on.

Which extensions: the top-level `vscode_extensions`, unless the cloud's section has its own list, which replaces it. See [Configuration](configuration.md#per-cloud-extension-lists).

> **Why not `.vscode/extensions.json`?** Its `recommendations` only make VS Code *ask* whether to install them. VS Code's own automatic option, `remote.SSH.defaultExtensions`, is a setting on your computer that applies to every SSH host, so it can't differ per cloud.
