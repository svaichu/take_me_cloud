# Testing

REMEMBER: AGENT.md is the entry point for the agent.

Tests live in `tests/` and use `unittest`. Run them with:

    uv run python -m unittest discover -s tests -v

Unit tests mock the `colab` command and lightning_sdk, so they need no account and no network, and they never touch the VS Code installed on the computer. They cover:

1. Config parsing: no built-in defaults, empty values stay empty, unknown keys and wrong types are errors, per-cloud `vscode_extensions` replace the top-level list.
2. The setup script, run for real in bash against a temporary HOME: history without duplicates, quoted tokens, clone and `.vscode/settings.json`, VS Code extensions installed once with a fake VS Code server download, a failed download only warns, re-running is safe.
3. Colab create/replace/setup command lines, accelerators from flags and config, clone into `$HOME`, per-cloud extensions.
4. CLI dispatch, `github_user` for a bare repository name, and that `--help` and `colab` never import lightning_sdk. `init` writes a template that loads and keeps an existing file. `completion` prints and installs the script, and answers real completion requests (commands, Colab session names, GPUs).
5. `--vscode`: opening the repository folder through `colab`, and the local VS Code and `ssh -G` checks happening before any runtime is created.
6. Lightning create/replace/delete flows, studio listing, and that a missing machine fails before any change.
7. `~/.ssh/config` editing: other hosts and comments are kept, stale Lightning hosts are removed, duplicates are refused before writing.
8. `colab patch-ipykernel`, run against a fake venv whose Python runs a stub `ipykernel` and a temporary `JUPYTER_DATA_DIR` and Colab config: the kernel's `argv` gets both flags, a second run leaves one copy of each, two projects get two kernels, a missing `.venv`, a venv without `ipykernel`, and no Colab config (exit 0, nothing written). The command line is parsed without a config file or a Colab session, and `lightning_sdk` is not imported.

Live Lightning tests run only with `TMC_LIVE_TESTS=1` and Lightning credentials in the environment. They are read-only and use a temporary `~/.ssh/config`:

1. Auth is successful.
2. Listing studios is successful.
3. `ssh-sync` works as expected: the Lightning hosts in the synced `~/.ssh/config` are exactly the listed studios, and the non-Lightning host is kept.
