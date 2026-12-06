# Development

```bash
git clone https://github.com/svaichu/take_me_cloud.git
cd take_me_cloud
uv sync                  # or: pip install -e .
uv run take-me-cloud --help
```

Tab completion uses [argcomplete](https://pypi.org/project/argcomplete/). A dynamic completion, such as Colab session names, is a `completer` on the argument in `cli.py`.

## Tests

```bash
uv run python -m unittest discover -s tests -v
```

The unit tests mock the Colab CLI and lightning-sdk, so they need no account and no network. The setup script is run for real in bash, against a temporary home folder.

Read-only checks against a real Lightning account run only when asked:

```bash
TMC_LIVE_TESTS=1 uv run python -m unittest tests.test_lightning -v
```

What the tests must cover is in [spec/TESTING.md](../spec/TESTING.md).

## Code layout

| Path | Contents |
| --- | --- |
| `take_me_cloud/cli.py` | Argument parsing and dispatch. Imports a provider only when its command runs. |
| `take_me_cloud/config.py` | Reads and checks the config file. No defaults, unknown keys are errors. |
| `take_me_cloud/bootstrap.py` | The setup script shared by both providers. |
| `take_me_cloud/colab.py` | Colab runtimes, through the `colab` command. |
| `take_me_cloud/lightning.py` | Lightning AI studios, through lightning-sdk. |
| `take_me_cloud/sshconfig.py` | take-me-cloud's hosts in `~/.ssh/config` (Lightning studios, Colab sessions). |
| `take_me_cloud/kernel.py` | `colab patch-ipykernel`: registers a uv project's ipykernel so it starts on Colab. Runs on the runtime. |
| `take_me_cloud/vscode.py` | Opening a remote folder in the local VS Code. |
| `take_me_cloud/ui.py` | Tables and prompts. |
| `tests/` | Unit tests, and the opt-in live Lightning tests. |
| `docs/` | User guides. |
| `spec/` | Requirements: features, testing, documentation. |

## Guidelines

- `--help`, `--version` and every `colab` command must not import lightning-sdk, so they stay fast. A test checks this.
- Use the current Colab CLI and lightning-sdk APIs. Check the installed versions rather than older examples.
- Keep [spec/FEATURES.md](../spec/FEATURES.md) and the guides in `docs/` in step with the code.
