from pathlib import Path
from unittest import mock
import os
import subprocess
import tempfile
import unittest

from take_me_cloud import bootstrap
from take_me_cloud.config import Config


def run_script(script: str, home: str) -> subprocess.CompletedProcess:
	env = {"HOME": home, "PATH": os.environ["PATH"]}
	return subprocess.run(["bash", "-s"], input=script, text=True, capture_output=True, env=env)


class BuildScriptTests(unittest.TestCase):
	def setUp(self):
		self.tmp = tempfile.TemporaryDirectory()
		self.addCleanup(self.tmp.cleanup)
		self.home = Path(self.tmp.name) / "home"
		self.home.mkdir()

	def test_history_is_added_once(self):
		plan = bootstrap.SetupPlan(workdir=str(self.home), history=("echo one", "echo 'two'"))
		script = bootstrap.build_script(plan)
		for _ in range(2):
			self.assertEqual(run_script(script, str(self.home)).returncode, 0)
		self.assertEqual((self.home / ".bash_history").read_text().splitlines(), ["echo one", "echo 'two'"])

	def test_env_is_persisted_once_and_quoted(self):
		plan = bootstrap.SetupPlan(
			workdir=str(self.home), env={"GH_TOKEN": "a'b $c"}, persist_env_in_bashrc=True
		)
		script = bootstrap.build_script(plan)
		for _ in range(2):
			run_script(script, str(self.home))
		bashrc = (self.home / ".bashrc").read_text()
		self.assertEqual(bashrc.count("export GH_TOKEN="), 1)
		check = subprocess.run(
			["bash", "-c", f"source {self.home}/.bashrc; printf %s \"$GH_TOKEN\""], capture_output=True, text=True
		)
		self.assertEqual(check.stdout, "a'b $c")

	def test_env_not_written_when_not_persisted(self):
		plan = bootstrap.SetupPlan(workdir=str(self.home), env={"GH_TOKEN": "x"})
		run_script(bootstrap.build_script(plan), str(self.home))
		self.assertFalse((self.home / ".bashrc").exists())

	def test_clone_and_vscode_settings(self):
		source = Path(self.tmp.name) / "proj"
		subprocess.run(["git", "init", "-q", str(source)], check=True)
		plan = bootstrap.SetupPlan(
			workdir="$HOME",
			repo=bootstrap.Repo(url=f"file://{source}", directory="proj"),
			vscode_settings='{"a": 1}\n',
		)
		script = bootstrap.build_script(plan)
		for _ in range(2):
			result = run_script(script, str(self.home))
			self.assertEqual(result.returncode, 0, result.stderr)
		self.assertTrue((self.home / "proj" / ".git").is_dir())
		self.assertEqual((self.home / "proj" / ".vscode" / "settings.json").read_text(), '{"a": 1}\n')

	def test_failing_setup_command_fails_the_script(self):
		plan = bootstrap.SetupPlan(workdir=str(self.home), setup_commands=("false", "touch never"))
		self.assertNotEqual(run_script(bootstrap.build_script(plan), str(self.home)).returncode, 0)

	def test_setup_command_cannot_eat_the_script(self):
		# An installer reading stdin must not consume the rest of the script.
		plan = bootstrap.SetupPlan(workdir=str(self.home), setup_commands=("cat > /dev/null", f"touch {self.home}/ran"))
		self.assertEqual(run_script(bootstrap.build_script(plan), str(self.home)).returncode, 0)
		self.assertTrue((self.home / "ran").exists())

	def test_missing_vscode_server_is_not_an_error(self):
		plan = bootstrap.SetupPlan(workdir=str(self.home), vscode_extensions=("ms-python.python",))
		result = run_script(bootstrap.build_script(plan), str(self.home))
		self.assertEqual(result.returncode, 0)
		self.assertIn("No VS Code server found", result.stderr)

	def test_heredoc_terminator_is_rejected(self):
		with self.assertRaises(ValueError):
			bootstrap.build_script(bootstrap.SetupPlan(workdir="/x", history=(bootstrap.HEREDOC_END,)))


class MakePlanTests(unittest.TestCase):
	def test_reads_tokens_from_local_env(self):
		config = Config(env=("SET_ONE", "UNSET_ONE"))
		with mock.patch.dict(os.environ, {"SET_ONE": "v"}, clear=False):
			os.environ.pop("UNSET_ONE", None)
			plan = bootstrap.make_plan(config, workdir="/w", repo=None, persist_env_in_bashrc=False)
		self.assertEqual(dict(plan.env), {"SET_ONE": "v"})
		self.assertIsNone(plan.repo)
		self.assertIsNone(plan.vscode_settings)

	def test_repo_reads_vscode_settings(self):
		plan = bootstrap.make_plan(Config(env=()), workdir="/w", repo="me/proj", persist_env_in_bashrc=False)
		self.assertEqual(plan.repo, bootstrap.Repo("https://github.com/me/proj.git", "proj"))
		self.assertIn("python.testing", plan.vscode_settings)

	def test_missing_vscode_settings_fails_early(self):
		config = Config(env=(), vscode_settings_json=Path("/nonexistent.json"))
		with self.assertRaises(ValueError):
			bootstrap.make_plan(config, workdir="/w", repo="me/proj", persist_env_in_bashrc=False)


if __name__ == "__main__":
	unittest.main()
