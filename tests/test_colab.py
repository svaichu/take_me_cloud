import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from take_me_cloud.history import build_bash_history_script, load_bash_history_commands
from take_me_cloud.cli import main
from take_me_cloud.colab import build_env_script, load_colab_config, setup_colab


def run_in_home(script: str, home: str) -> None:
    env = {"PATH": os.environ["PATH"], "HOME": home}
    subprocess.run(["bash", "-c", script], check=True, env=env)


class TestBashHistory(TestCase):
    def load_from(self, config_text: str) -> list[str]:
        with TemporaryDirectory() as tmp:
            config = Path(tmp) / "config.yaml"
            config.write_text(config_text, encoding="utf-8")
            with patch("take_me_cloud.history.config_path", return_value=config):
                return load_bash_history_commands()

    def test_load_reads_commands_from_config(self) -> None:
        commands = self.load_from(
            "bash_history:\n  - nvidia-smi\n  - source $HOME/.bashrc\nLightning AI: {}\n"
        )

        self.assertEqual(commands, ["nvidia-smi", "source $HOME/.bashrc"])

    def test_load_returns_nothing_without_config_or_key(self) -> None:
        with patch("take_me_cloud.history.config_path", return_value=Path("/nonexistent")):
            self.assertEqual(load_bash_history_commands(), [])
        self.assertEqual(self.load_from("Lightning AI: {}\n"), [])

    def test_load_rejects_invalid_config(self) -> None:
        for config_text in ["bash_history: ls\n", "bash_history:\n  - echo a: b\n", "a: [\n"]:
            with self.subTest(config_text), self.assertRaises(ValueError):
                self.load_from(config_text)

    def test_script_appends_each_command_once_and_literally(self) -> None:
        commands = ["source $HOME/venv/bin/activate", "-n 'quoted' `x`", "uv pip list"]
        with TemporaryDirectory() as tmp:
            history = Path(tmp) / ".bash_history"
            history.write_text("uv pip list", encoding="utf-8")
            script = build_bash_history_script(commands)

            for _ in range(2):
                run_in_home(script, tmp)

            self.assertEqual(
                history.read_text(encoding="utf-8").splitlines(),
                ["uv pip list", *commands[:2]],
            )


    def test_script_follows_histfile_set_by_bashrc(self) -> None:
        with TemporaryDirectory() as tmp:
            (Path(tmp) / ".bashrc").write_text(
                "echo noise\nHISTFILE=$HOME/custom_history\n", encoding="utf-8"
            )

            run_in_home(build_bash_history_script(["uv pip list"]), tmp)

            history = Path(tmp) / "custom_history"
            self.assertEqual(history.read_text(encoding="utf-8"), "uv pip list\n")


COLAB_CONFIG = """
Colab:
  host: colab
  env: [GH_TOKEN, HF_TOKEN]
  commands:
    - echo first
    - echo second | sh
"""


def use_config(test: TestCase, text: str) -> None:
    tmp = TemporaryDirectory()
    test.addCleanup(tmp.cleanup)
    config = Path(tmp.name) / "config.yaml"
    config.write_text(text, encoding="utf-8")
    for module in ("history", "colab"):
        patcher = patch(f"take_me_cloud.{module}.config_path", return_value=config)
        patcher.start()
        test.addCleanup(patcher.stop)


class TestColabEnv(TestCase):
    def test_env_script_writes_each_variable_once_and_literally(self) -> None:
        token = "a'b $HOME `x`"
        with TemporaryDirectory() as tmp:
            bashrc = Path(tmp) / ".bashrc"
            bashrc.write_text("export GH_TOKEN=old", encoding="utf-8")
            script = "\n".join(build_env_script({"GH_TOKEN": token}))

            for _ in range(2):
                run_in_home(script, tmp)

            self.assertEqual(bashrc.read_text(encoding="utf-8").count("GH_TOKEN="), 1)
            self.assertEqual(bashrc.stat().st_mode & 0o777, 0o600)
            result = subprocess.run(
                ["bash", "-c", '. "$HOME/.bashrc" && printf %s "$GH_TOKEN"'],
                check=True, capture_output=True, text=True, env={"HOME": tmp},
            )
            self.assertEqual(result.stdout, token)

    @patch.dict("os.environ", {"GH_TOKEN": "gh-secret"}, clear=True)
    @patch("take_me_cloud.colab.subprocess.run")
    def test_tokens_are_sent_on_stdin_only(self, run: Mock) -> None:
        use_config(self, COLAB_CONFIG)
        run.return_value = SimpleNamespace(returncode=0)

        setup_colab()

        self.assertNotIn("gh-secret", " ".join(run.call_args.args[0]))
        self.assertIn("export GH_TOKEN=gh-secret", run.call_args.kwargs["input"])
        self.assertNotIn("export HF_TOKEN", run.call_args.kwargs["input"])


class TestColabSetup(TestCase):
    @patch("take_me_cloud.colab.subprocess.run")
    def test_setup_colab_sends_configured_commands_over_ssh(self, run: Mock) -> None:
        use_config(self, COLAB_CONFIG)
        run.return_value = SimpleNamespace(returncode=0)

        setup_colab()

        self.assertEqual(run.call_args.args[0], ["ssh", "--", "colab", "bash", "-s"])
        script = run.call_args.kwargs["input"]
        self.assertIn("echo first\necho second | sh\n", script)

    @patch("take_me_cloud.colab.subprocess.run")
    def test_setup_colab_reports_failure(self, run: Mock) -> None:
        use_config(self, "")
        run.return_value = SimpleNamespace(returncode=255)

        with self.assertRaises(RuntimeError):
            setup_colab("colab-raven")

    @patch("take_me_cloud.colab.subprocess.run")
    def test_colab_flag_uses_configured_host(self, run: Mock) -> None:
        use_config(self, "Colab:\n  host: my-vm\n")
        run.return_value = SimpleNamespace(returncode=0)

        self.assertEqual(main(["--colab"]), 0)

        self.assertEqual(run.call_args.args[0], ["ssh", "--", "my-vm", "bash", "-s"])

    @patch("take_me_cloud.colab.subprocess.run")
    def test_nothing_is_built_in_without_config(self, run: Mock) -> None:
        use_config(self, "")

        self.assertEqual(main(["--colab"]), 1)

        run.assert_not_called()

    def test_load_rejects_invalid_colab_section(self) -> None:
        for config_text in [
            "Colab: yes\n",
            "Colab:\n  host: 1\n",
            "Colab:\n  env: [GH_TOKEN=abc]\n",
            "Colab:\n  commands: ls\n",
        ]:
            with self.subTest(config_text):
                use_config(self, config_text)
                with self.assertRaises(ValueError):
                    load_colab_config()


class TestLazyLightningImport(TestCase):
    def test_help_and_colab_do_not_import_lightning_sdk(self) -> None:
        script = "\n".join(
            [
                "import sys",
                "from take_me_cloud.cli import main",
                "try:",
                "    main(['--help'])",
                "except SystemExit:",
                "    pass",
                "import take_me_cloud.colab",
                "assert not [m for m in sys.modules if m.startswith('lightning')]",
            ]
        )

        subprocess.run([sys.executable, "-c", script], check=True, capture_output=True)

