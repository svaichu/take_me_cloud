# take-me-cloud ☁️

**Google Colab from your terminal, set up the way you like it.**

Colab gives you a powerful machine with nothing of yours on it. take-me-cloud gets you a runtime with your repository cloned, your tokens in place, your tools installed and your shell history ready, in one command:

```bash
take-me-cloud colab go my-project --gpu A100
take-me-cloud colab ssh my-project
```

You describe the setup once in a YAML file, and every new runtime gets it. The same setup also works on **Lightning AI** studios.

## Install

```bash
uv tool install take_me_cloud     # or: pip install take_me_cloud
```

This also installs Google's official [Colab CLI](https://github.com/googlecolab/google-colab-cli) and [lightning-sdk](https://pypi.org/project/lightning-sdk/). Check it works with `take-me-cloud --version`.

## Quick start

**1. Make sure you have an SSH key.** The Colab CLI needs one to reach your runtimes:

```bash
ls ~/.ssh/id_ed25519 || ssh-keygen -t ed25519
```

**2. Write a config file** at `~/.config/take_me_cloud_config.yaml`. Start small:

```yaml
github_user: your-github-name     # so `go my-project` means your-github-name/my-project
env: [GH_TOKEN, HF_TOKEN]          # passed from your shell to the runtime
bash_history:
  - uv sync
  - nvidia-smi
```

**3. Start a runtime with your project on it:**

```bash
take-me-cloud colab go my-project --gpu T4
```

The first time, the Colab CLI prints a Google sign-in link and asks for the code it shows you.

**4. Work on it, then stop it** so it no longer uses your compute units:

```bash
take-me-cloud colab ssh my-project                # a shell on the runtime
take-me-cloud colab ssh my-project -- nvidia-smi  # or a single command
take-me-cloud colab stop my-project
```

## What you get on every new machine

Each step happens only if your config asks for it. Nothing is built in.

| | |
| --- | --- |
| 📦 **Your repository** | cloned with `--clone` or `go`, private ones too, into the home folder |
| 🔑 **Your tokens** | `GH_TOKEN`, `HF_TOKEN` or any variable you list, taken from your shell |
| 📜 **Your shell history** | your everyday commands, ready under Ctrl+R |
| 🛠️ **Your tools** | any install commands you list, such as uv, pixi or Codex |
| 🧩 **Your VS Code setup** | `.vscode/settings.json` in the repository, and extensions installed for Remote-SSH |

## Commands

| | Google Colab | Lightning AI |
| --- | --- | --- |
| List machines | `take-me-cloud colab list` | `take-me-cloud ln list` |
| Create and set up | `take-me-cloud colab create NAME` | `take-me-cloud ln create NAME` |
| Recreate from a repository | `take-me-cloud colab go REPO` | `take-me-cloud ln go REPO` |
| Run the setup again | `take-me-cloud colab setup NAME` | `take-me-cloud ln setup NAME` |
| Get a shell | `take-me-cloud colab ssh NAME` | `ssh NAME` |
| Stop | `take-me-cloud colab stop NAME` | `take-me-cloud ln stop NAME` |

Add `--help` to any command to see its options.

## Documentation

- [Google Colab guide](https://github.com/svaichu/take_me_cloud/blob/main/docs/colab.md): every Colab command, with examples.
- [Configuration](https://github.com/svaichu/take_me_cloud/blob/main/docs/configuration.md): the config file, key by key.
- [What the setup does](https://github.com/svaichu/take_me_cloud/blob/main/docs/setup.md): history, tokens, cloning and VS Code, in detail.
- [Lightning AI guide](https://github.com/svaichu/take_me_cloud/blob/main/docs/lightning.md): studios, teamspaces and `~/.ssh/config`.
- [Development](https://github.com/svaichu/take_me_cloud/blob/main/docs/development.md): tests and code layout.

take-me-cloud wraps the official Colab CLI and lightning-sdk and uses their own sign-in, so it never handles your passwords.
