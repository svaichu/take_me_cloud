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
from take_me_cloud.colab import build_env_script, setup_colab


def run_in_home(script: str, home: str) -> None:
    env = {"PATH": os.environ["PATH"], "HOME": home}
    subprocess.run(["bash", "-c", script], check=True, env=env)


class TestBashHistory(TestCase):
    def test_load_uses_configured_file_and_skips_comments(self) -> None:
        with TemporaryDirectory() as tmp:
            history = Path(tmp) / "history"
            history.write_text("# comment\n\nnvidia-smi\n", encoding="utf-8")
            config = Path(tmp) / "config.yaml"
            config.write_text(f"bash_history_file: {history}\n", encoding="utf-8")

            with patch("take_me_cloud.history.config_path", return_value=config):
                self.assertEqual(load_bash_history_commands(), ["nvidia-smi"])

    def test_load_defaults_to_packaged_file_without_config(self) -> None:
        with patch("take_me_cloud.history.config_path", return_value=Path("/nonexistent")):
            self.assertIn("uv pip list", load_bash_history_commands())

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
        run.return_value = SimpleNamespace(returncode=0)

        setup_colab()

        self.assertNotIn("gh-secret", " ".join(run.call_args.args[0]))
        self.assertIn("export GH_TOKEN=gh-secret", run.call_args.kwargs["input"])
        self.assertNotIn("export HF_TOKEN", run.call_args.kwargs["input"])


class TestColabSetup(TestCase):
    @patch("take_me_cloud.colab.subprocess.run")
    def test_setup_colab_sends_installers_over_ssh(self, run: Mock) -> None:
        run.return_value = SimpleNamespace(returncode=0)

        setup_colab()

        self.assertEqual(run.call_args.args[0], ["ssh", "--", "colab", "bash", "-s"])
        script = run.call_args.kwargs["input"]
        self.assertIn("chatgpt.com/codex/install.sh", script)
        self.assertIn("pixi.sh/install.sh", script)

    @patch("take_me_cloud.colab.subprocess.run")
    def test_setup_colab_reports_failure(self, run: Mock) -> None:
        run.return_value = SimpleNamespace(returncode=255)

        with self.assertRaises(RuntimeError):
            setup_colab("colab-raven")

    @patch("take_me_cloud.cli.setup_colab")
    def test_colab_flag_defaults_host(self, setup: Mock) -> None:
        self.assertEqual(main(["--colab"]), 0)
        setup.assert_called_once_with("colab")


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

