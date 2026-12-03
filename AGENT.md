This package creates, sets up and reaches cloud machines: **Google Colab runtimes first**, and Lightning AI studios second. Both get the same setup; Lightning studios are also added to `~/.ssh/config`.

Requirements are in `spec/`. Read them and implement the code accordingly.

1. Functionality: `spec/FEATURES.md`.
2. Tooling and test scenarios: `spec/TESTING.md`.
3. User documentation (README.md and `docs/`): `spec/DOCS.md`. Keep the docs in step with the code.

Follow recommended code structure and avoid legacy code. Use the current lightning_sdk and google-colab-cli APIs; check the installed versions rather than older examples.
