from pathlib import Path
from unittest import mock
import os
import shutil
import subprocess
import tempfile
import unittest

from take_me_cloud import bootstrap
from take_me_cloud.config import Config


BASH = shutil.which("bash") or "/bin/bash"


def run_script(script: str, home: str, path: str | None = None) -> subprocess.CompletedProcess:
	env = {"HOME": home, "PATH": path if path is not None else os.environ["PATH"]}
	return subprocess.run([BASH, "-s"], input=script, text=True, capture_output=True, env=env)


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
		self.assertFalse((self.home / "proj" / ".vscode" / "extensions.json").exists())

	def test_failing_setup_command_fails_the_script(self):
		plan = bootstrap.SetupPlan(workdir=str(self.home), setup_commands=("false", "touch never"))
		self.assertNotEqual(run_script(bootstrap.build_script(plan), str(self.home)).returncode, 0)

	def test_setup_command_cannot_eat_the_script(self):
		# An installer reading stdin must not consume the rest of the script.
		plan = bootstrap.SetupPlan(workdir=str(self.home), setup_commands=("cat > /dev/null", f"touch {self.home}/ran"))
		self.assertEqual(run_script(bootstrap.build_script(plan), str(self.home)).returncode, 0)
		self.assertTrue((self.home / "ran").exists())

	def _fake_curl(self, *, fail: bool = False) -> tuple[str, Path, Path]:
		"""PATH with a `curl` that serves a VS Code server whose code-server installs into the extensions dir."""

		root = Path(self.tmp.name)
		log, urls = root / "installs", root / "urls"
		server = root / "server" / "vscode-server-linux" / "bin"
		server.mkdir(parents=True)
		(server / "code-server").write_text(
			f"#!{BASH}\n"
			'printf "%s\\n" "$*" >> ' + str(log) + "\n"
			'mkdir -p "$2/$(printf %s "$4" | tr A-Z a-z)-1.0.0"\n'
		)
		(server / "code-server").chmod(0o755)
		tarball = root / "server.tgz"
		subprocess.run(["tar", "-czf", str(tarball), "-C", str(root / "server"), "vscode-server-linux"], check=True)
		bin_dir = root / "fake-bin"
		bin_dir.mkdir()
		body = "exit 22" if fail else f"cat {tarball}"
		(bin_dir / "curl").write_text(f'#!{BASH}\nprintf "%s\\n" "$2" >> {urls}\n{body}\n')
		(bin_dir / "curl").chmod(0o755)
		return f"{bin_dir}{os.pathsep}{os.environ['PATH']}", log, urls

	def test_vscode_extensions_are_installed_once_for_remote_ssh(self):
		plan = bootstrap.SetupPlan(
			workdir=str(self.home), vscode_extensions=("ms-python.python", "MS-toolsai.Jupyter"), vscode_commit="a" * 40
		)
		path, log, urls = self._fake_curl()
		for _ in range(2):
			result = run_script(bootstrap.build_script(plan), str(self.home), path)
			self.assertEqual(result.returncode, 0, result.stderr)
		extensions_dir = self.home / ".vscode-server" / "extensions"
		self.assertEqual(
			log.read_text().splitlines(),
			[
				f"--extensions-dir {extensions_dir} --install-extension ms-python.python",
				f"--extensions-dir {extensions_dir} --install-extension MS-toolsai.Jupyter",
			],
		)
		# Downloaded once, for the local VS Code's commit; the second run finds everything installed.
		self.assertEqual(
			urls.read_text().splitlines(),
			[f"https://update.code.visualstudio.com/commit:{'a' * 40}/server-linux-x64/stable"],
		)
		self.assertIn("already installed", result.stdout)

	def test_failed_download_warns_but_setup_succeeds(self):
		plan = bootstrap.SetupPlan(workdir=str(self.home), vscode_extensions=("ms-python.python",))
		path, _, urls = self._fake_curl(fail=True)
		result = run_script(bootstrap.build_script(plan), str(self.home), path)
		self.assertEqual(result.returncode, 0, result.stderr)
		self.assertIn("Could not download the VS Code server", result.stderr)
		self.assertIn("/latest/", urls.read_text())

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

	def test_plan_reads_the_local_vscode_commit_only_for_extensions(self):
		with mock.patch.object(bootstrap, "local_vscode_commit", return_value="b" * 40) as commit:
			plain = bootstrap.make_plan(Config(), workdir="/w", repo=None, persist_env_in_bashrc=False)
			with_extensions = bootstrap.make_plan(
				Config(), workdir="/w", repo=None, persist_env_in_bashrc=False, vscode_extensions=("x.y",)
			)
		self.assertIsNone(plain.vscode_commit)
		self.assertEqual(with_extensions.vscode_commit, "b" * 40)
		commit.assert_called_once()

	def test_plan_uses_only_the_config(self):
		config = Config(bash_history=("ls",), setup_commands=("echo hi",), vscode_settings={"a": 1})
		plan = bootstrap.make_plan(config, workdir="/w", repo="me/proj", persist_env_in_bashrc=False)
		self.assertEqual(plan.repo, bootstrap.Repo("https://github.com/me/proj.git", "proj"))
		self.assertEqual(plan.history, ("ls",))
		self.assertEqual(plan.setup_commands, ("echo hi",))
		self.assertEqual(plan.vscode_settings, '{\n    "a": 1\n}\n')

	def test_empty_config_plans_nothing(self):
		plan = bootstrap.make_plan(Config(), workdir="/w", repo="me/proj", persist_env_in_bashrc=False)
		self.assertEqual((plan.history, dict(plan.env), plan.setup_commands), ((), {}, ()))
		self.assertIsNone(plan.vscode_settings)

	def test_clone_without_vscode_settings_writes_no_settings_file(self):
		script = bootstrap.build_script(
			bootstrap.SetupPlan(workdir="/w", repo=bootstrap.Repo("https://github.com/me/proj.git", "proj"))
		)
		self.assertNotIn(".vscode", script)

if __name__ == "__main__":
	unittest.main()
