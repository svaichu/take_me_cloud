REMEMBER: AGENT.md is the entry point for the agent.

Tests live in `tests/` and use `unittest`. Run them with:

    uv run python -m unittest discover -s tests -v

Unit tests mock lightning_sdk and the `colab` command, so they need no account. They cover:

1. Config parsing and defaults.
2. The setup script, run for real in bash against a temporary HOME (history without duplicates, quoted tokens, clone and .vscode/settings.json, re-running is safe).
3. `~/.ssh/config` editing: non-Lightning hosts and comments are kept, stale Lightning hosts are removed, duplicates are refused before writing.
4. Lightning create/replace/delete flows and studio listing.
5. Colab create/replace/setup command lines.
6. CLI dispatch, and that `--help` and `colab` never import lightning_sdk.

Live Lightning tests run only with `TMC_LIVE_TESTS=1` and Lightning credentials in the environment. They are read-only and use a temporary `~/.ssh/config`:

1. Auth is successful.
2. Listing studios is successful.
3. `ssh-sync` works as expected: the Lightning hosts in the synced `~/.ssh/config` are exactly the listed studios, and the non-Lightning host is kept.
