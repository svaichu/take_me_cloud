# Documentation

REMEMBER: AGENT.md is the entry point for the agent.

The user documentation is the README plus the guides in `docs/`. Write for someone who has just found the package: friendly, short sentences, an example before the details. Google Colab comes first everywhere; Lightning AI is secondary. Use generic names in examples (`me/my-project`, `my-org/research`, `your-github-name`), never real accounts. Every example config must be valid for the current config parser, and every command must exist.

## README.md

Short; it links to the guides for details.

1. Introduction: Google Colab from the terminal, set up your way; one `colab go --vscode` example right away; Lightning AI mentioned as also supported.
2. Install: `uv tool install take_me_cloud` or `pip install take_me_cloud`.
3. Quick start for Colab: SSH key, `init` for the config file (set `github_user`), `colab go`, sign-in on first use, `ssh colab-NAME`, `colab stop`, then `--vscode` and `completion --install`.
4. What you get on every new machine: a short table of the setup steps.
5. Commands: Colab and Lightning side by side, Colab first.
6. Documentation: links to the guides.

## docs/

- `colab.md`: Colab guide. Prerequisites and sign-in, every command with examples and its options, where the repository and tokens end up, SSH access through the user's own `~/.ssh/config` (`Host colab-*` and `Host colab`), opening a session in VS Code with `go --vscode`, the plain `colab` command for the rest, and common errors.
- `configuration.md`: `init`, the rules (only the file's values, unknown keys are errors, flags win), a complete example, every key with its type and what happens when it is left out, per-cloud extension lists, and common errors.
- `setup.md`: what the setup does, step by step: tokens (per platform), shell history, repository cloning, setup commands, and VS Code settings and extensions, including why extensions are installed rather than recommended.
- `lightning.md`: Lightning guide. Sign-in, list, create (teamspace and machine rules), go, managing studios, and `~/.ssh/config`.
- `development.md`: setting up a clone, running the tests, code layout, guidelines.
