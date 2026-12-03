from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

from take_me_cloud import cli
from take_me_cloud.config import Config, load_config


def run(argv):
	out, err = io.StringIO(), io.StringIO()
	with redirect_stdout(out), redirect_stderr(err):
		try:
			code = cli.main(argv)
		except SystemExit as exc:
			code = exc.code
	return code, out.getvalue(), err.getvalue()


class ParserTests(unittest.TestCase):
	def test_version(self):
		code, out, _ = run(["--version"])
		self.assertEqual(code, 0)
		self.assertRegex(out, r"take-me-cloud \d+\.\d+")

	def test_provider_required(self):
		code, _, err = run([])
		self.assertEqual(code, 2)
		self.assertIn("COMMAND", err)

	def test_help_and_colab_do_not_import_lightning_sdk(self):
		script = (
			"import sys\n"
			"from unittest import mock\n"
			"from take_me_cloud import cli, colab\n"
			"try: cli.main(['--help'])\n"
			"except SystemExit: pass\n"
			"with mock.patch.object(colab, 'run_colab', return_value=0): cli.main(['colab', 'list'])\n"
			"print('lightning_sdk' in sys.modules)\n"
		)
		result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)
		self.assertEqual(result.stdout.strip().splitlines()[-1], "False", result.stderr)


class DispatchTests(unittest.TestCase):
	def setUp(self):
		mock.patch.object(cli, "load_config", return_value=Config(github_user="me")).start()
		self.addCleanup(mock.patch.stopall)

	def test_lightning_go_replaces_and_clones(self):
		with mock.patch("take_me_cloud.lightning.create") as create:
			code, _, _ = run(["lightning", "go", "proj", "-m", "T4"])
		self.assertEqual(code, 0)
		args, kwargs = create.call_args
		self.assertEqual(args[1], "proj")
		self.assertTrue(kwargs["replace"])
		self.assertEqual(kwargs["repo"], "proj")
		self.assertEqual(kwargs["machine"], "T4")

	def test_ln_alias_and_create_flags(self):
		with mock.patch("take_me_cloud.lightning.create") as create:
			run(["ln", "create", "box", "-t", "me/ts", "--no-setup", "--no-ssh", "--clone", "me/x"])
		kwargs = create.call_args.kwargs
		self.assertEqual(kwargs["teamspace"], "me/ts")
		self.assertFalse(kwargs["setup"])
		self.assertFalse(kwargs["ssh"])
		self.assertEqual(kwargs["repo"], "me/x")
		self.assertFalse(kwargs["replace"])

	def test_lightning_list(self):
		with (
			mock.patch("take_me_cloud.lightning.list_studios", return_value=[]) as list_studios,
		):
			code, out, _ = run(["lightning", "ls", "--all"])
		self.assertEqual(code, 0)
		list_studios.assert_called_once_with(include_others=True)
		self.assertIn("No studios found.", out)

	def test_colab_go_uses_repo_name(self):
		with mock.patch("take_me_cloud.colab.create") as create:
			run(["colab", "go", "owner/proj", "--gpu", "T4"])
		args, kwargs = create.call_args
		self.assertEqual(args[1], "proj")
		self.assertEqual(kwargs["gpu"], "T4")
		self.assertTrue(kwargs["replace"])

	def test_colab_go_takes_the_owner_from_github_user(self):
		with mock.patch("take_me_cloud.colab.create") as create:
			code, _, _ = run(["colab", "go", "proj"])
		self.assertEqual(code, 0)
		args, kwargs = create.call_args
		self.assertEqual(args[1], "proj")
		self.assertEqual(kwargs["repo"], "proj")
		self.assertEqual(args[0].repo_url(kwargs["repo"]), ("https://github.com/me/proj.git", "proj"))

	def test_go_without_owner_or_github_user_is_a_clear_error(self):
		with mock.patch.object(cli, "load_config", return_value=Config()):
			code, _, err = run(["colab", "go", "proj"])
		self.assertEqual(code, 1)
		self.assertIn("set 'github_user'", err)

	def test_go_passes_vscode(self):
		with mock.patch("take_me_cloud.colab.create") as create:
			run(["colab", "go", "proj", "--vscode"])
		self.assertTrue(create.call_args.kwargs["vscode"])
		with mock.patch("take_me_cloud.lightning.create") as create:
			run(["ln", "go", "proj", "--vscode"])
		self.assertTrue(create.call_args.kwargs["vscode"])

	def test_colab_stop_needs_target(self):
		code, _, _ = run(["colab", "stop"])
		self.assertEqual(code, 2)

	def test_errors_are_short(self):
		with mock.patch("take_me_cloud.lightning.stop", side_effect=ValueError("You have no studio named 'x'.")):
			code, _, err = run(["lightning", "stop", "x"])
		self.assertEqual(code, 1)
		self.assertEqual(err.strip(), "take-me-cloud: You have no studio named 'x'.")


class InitTests(unittest.TestCase):
	def setUp(self):
		tmp = tempfile.TemporaryDirectory()
		self.addCleanup(tmp.cleanup)
		self.home = Path(tmp.name)
		mock.patch.object(Path, "home", return_value=self.home).start()
		self.addCleanup(mock.patch.stopall)
		self.path = self.home / ".config" / "take_me_cloud_config.yaml"

	def test_init_writes_a_template_that_loads(self):
		code, out, _ = run(["init"])
		self.assertEqual(code, 0)
		self.assertIn(str(self.path), out)
		config = load_config()
		self.assertEqual(config.env, ("GH_TOKEN", "HF_TOKEN"))
		self.assertIsNone(config.github_user)

	def test_init_keeps_an_existing_file_unless_forced(self):
		self.path.parent.mkdir(parents=True)
		self.path.write_text("github_user: me\n")
		code, _, err = run(["init"])
		self.assertEqual(code, 1)
		self.assertIn("--force", err)
		self.assertEqual(self.path.read_text(), "github_user: me\n")
		self.assertEqual(run(["init", "--force"])[0], 0)
		self.assertIn("vscode_extensions", self.path.read_text())

	def test_missing_config_points_to_init(self):
		with mock.patch("take_me_cloud.colab.setup") as setup:
			code, _, err = run(["colab", "setup", "box"])
		self.assertEqual(code, 0)
		setup.assert_called_once()
		self.assertIn("take-me-cloud init", err)


class CompletionTests(unittest.TestCase):
	def test_prints_a_bash_script(self):
		code, out, _ = run(["completion"])
		self.assertEqual(code, 0)
		self.assertIn("complete ", out)
		self.assertIn("take-me-cloud", out)

	def test_install_writes_where_bash_completion_looks(self):
		with tempfile.TemporaryDirectory() as data, mock.patch.dict(os.environ, {"XDG_DATA_HOME": data}):
			os.environ.pop("BASH_COMPLETION_USER_DIR", None)
			code, out, _ = run(["completion", "--install"])
			path = Path(data) / "bash-completion" / "completions" / "take-me-cloud"
			self.assertEqual(code, 0)
			self.assertTrue(path.read_text().strip())
			self.assertIn(str(path), out)

	def complete(self, line: str, sessions: dict | None = None) -> list[str]:
		"""Ask the CLI for completions the way the bash script does."""

		with tempfile.TemporaryDirectory() as tmp:
			out = Path(tmp) / "out"
			home = Path(tmp) / "home"
			sessions_file = home / ".config" / "colab-cli" / "sessions.json"
			sessions_file.parent.mkdir(parents=True)
			sessions_file.write_text(json.dumps(sessions or {}))
			env = dict(
				os.environ,
				HOME=str(home),
				_ARGCOMPLETE="1",
				_ARGCOMPLETE_SHELL="bash",
				_ARGCOMPLETE_STDOUT_FILENAME=str(out),
				COMP_LINE=line,
				COMP_POINT=str(len(line)),
				_ARGCOMPLETE_COMP_WORDBREAKS=" ",
				_ARGCOMPLETE_IFS="\n",
			)
			subprocess.run([sys.executable, "-m", "take_me_cloud.cli"], env=env, capture_output=True, timeout=60)
			return sorted(word.strip() for word in out.read_text().split("\n") if word.strip())

	def test_completes_commands_and_colab_session_names(self):
		self.assertEqual(self.complete("take-me-cloud co"), ["colab", "completion"])
		self.assertEqual(self.complete("take-me-cloud colab stop ", {"box": {}, "gpu-box": {}}), ["box", "gpu-box"])
		self.assertIn("A100", self.complete("take-me-cloud colab create box --gpu "))


if __name__ == "__main__":
	unittest.main()
