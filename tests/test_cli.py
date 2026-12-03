from contextlib import redirect_stderr, redirect_stdout
from unittest import mock
import io
import subprocess
import sys
import unittest

from take_me_cloud import cli
from take_me_cloud.config import Config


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
		self.assertIn("PROVIDER", err)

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

	def test_colab_ssh_command(self):
		with mock.patch("take_me_cloud.colab.ssh", return_value=3) as ssh:
			code, _, _ = run(["colab", "ssh", "box", "--", "nvidia-smi", "-L"])
		self.assertEqual(code, 3)
		ssh.assert_called_once_with("box", ["nvidia-smi", "-L"])

	def test_colab_stop_needs_target(self):
		code, _, _ = run(["colab", "stop"])
		self.assertEqual(code, 2)

	def test_errors_are_short(self):
		with mock.patch("take_me_cloud.lightning.stop", side_effect=ValueError("You have no studio named 'x'.")):
			code, _, err = run(["lightning", "stop", "x"])
		self.assertEqual(code, 1)
		self.assertEqual(err.strip(), "take-me-cloud: You have no studio named 'x'.")


if __name__ == "__main__":
	unittest.main()
