# take-me-cloud ☁️

**Google Colab from your terminal, set up the way you like it.**

Colab gives you a powerful machine with nothing of yours on it. take-me-cloud gets you a runtime with your repository cloned, your tokens in place, your tools installed and your shell history ready, in one command:

```bash
take-me-cloud colab go my-project --gpu A100 --vscode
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

**2. Create your config file** from the template, then edit it:

```bash
take-me-cloud init        # writes ~/.config/take_me_cloud_config.yaml
```

Set at least `github_user`, so `go my-project` means `your-github-name/my-project`. The template explains every key.

**3. Start a runtime with your project on it:**

```bash
take-me-cloud colab go my-project --gpu T4
```

The first time, the Colab CLI prints a Google sign-in link and asks for the code it shows you.

**4. Work on it, then stop it** so it no longer uses your compute units:

```bash
ssh colab                  # a shell on the runtime, with the ~/.ssh/config entry from the Colab guide
take-me-cloud colab stop my-project
```

**Prefer VS Code?** Add `--vscode` and the project opens in a new VS Code window, connected to the runtime over Remote-SSH:

```bash
take-me-cloud colab go my-project --gpu T4 --vscode
```

**Tab completion** for commands, options and your Colab session names:

```bash
take-me-cloud completion --install     # then open a new terminal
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
| Get a shell | `ssh colab` (your [`~/.ssh/config`](https://github.com/svaichu/take_me_cloud/blob/main/docs/colab.md#ssh-access)) | `ssh NAME` |
| Stop | `take-me-cloud colab stop NAME` | `take-me-cloud ln stop NAME` |
| Open in VS Code | `take-me-cloud colab go REPO --vscode` | `take-me-cloud ln go REPO --vscode` |

On a runtime, from a uv project's root, `take-me-cloud colab patch-ipykernel` makes the project's own Jupyter kernel start on Colab ([why](https://github.com/svaichu/take_me_cloud/blob/main/docs/colab.md#uv-projects-and-the-jupyter-kernel)).

And for take-me-cloud itself: `take-me-cloud init` creates your config file, and `take-me-cloud completion --install` sets up Tab completion.

Add `--help` to any command to see its options.

## Documentation

- [Google Colab guide](https://github.com/svaichu/take_me_cloud/blob/main/docs/colab.md): every Colab command, with examples.
- [Configuration](https://github.com/svaichu/take_me_cloud/blob/main/docs/configuration.md): the config file, key by key.
- [What the setup does](https://github.com/svaichu/take_me_cloud/blob/main/docs/setup.md): history, tokens, cloning and VS Code, in detail.
- [Lightning AI guide](https://github.com/svaichu/take_me_cloud/blob/main/docs/lightning.md): studios, teamspaces and `~/.ssh/config`.
- [Development](https://github.com/svaichu/take_me_cloud/blob/main/docs/development.md): tests and code layout.

take-me-cloud wraps the official Colab CLI and lightning-sdk and uses their own sign-in, so it never handles your passwords.
