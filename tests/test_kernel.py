from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from take_me_cloud import cli, kernel


FLAGS = list(kernel.KERNEL_FLAGS)

# A stand-in for ipykernel.kernelspec.install: writes the kernelspec the way ipykernel does.
STUB_KERNELSPEC = '''
import json, os, sys

def install(user=False, kernel_name="python3", display_name=None, **_):
	destination = os.path.join(os.environ["JUPYTER_DATA_DIR"], "kernels", kernel_name)
	os.makedirs(destination, exist_ok=True)
	spec = {
		"argv": [sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"],
		"display_name": display_name,
		"language": "python",
	}
	with open(os.path.join(destination, "kernel.json"), "w") as handle:
		json.dump(spec, handle)
	return destination
'''


class PatchIpykernelTests(unittest.TestCase):
	def setUp(self):
		self.tmp = Path(tempfile.mkdtemp())
		self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))
		self.data = self.tmp / "jupyter"
		mock.patch.dict(os.environ, {"JUPYTER_DATA_DIR": str(self.data)}).start()
		self.addCleanup(mock.patch.stopall)
		self.colab_config = self.tmp / "ipython_config.py"
		self.colab_config.write_text("c.InteractiveShellApp.extensions = ['google.colab']\n")
		self.stub = self.tmp / "stub"
		(self.stub / "ipykernel").mkdir(parents=True)
		(self.stub / "ipykernel" / "__init__.py").write_text("")
		(self.stub / "ipykernel" / "kernelspec.py").write_text(STUB_KERNELSPEC)

	def project(self, name: str, *, ipykernel: bool = True) -> Path:
		"""A repository folder whose .venv/bin/python is a wrapper around this interpreter."""

		root = self.tmp / "work" / name
		python = root / ".venv" / "bin" / "python"
		python.parent.mkdir(parents=True)
		path = f'PYTHONPATH="{self.stub}" ' if ipykernel else ""
		python.write_text(f'#!/bin/sh\n{path}exec "{sys.executable}" "$@"\n')
		python.chmod(0o755)
		return root

	def kernel_argv(self, name: str) -> list[str]:
		return json.loads((self.data / "kernels" / name / "kernel.json").read_text())["argv"]

	def patch(self, root: Path) -> None:
		kernel.patch_ipykernel(root, config_file=self.colab_config)

	def test_adds_both_flags_named_after_the_project(self):
		self.patch(self.project("my-project"))
		argv = self.kernel_argv("my-project")
		self.assertEqual(argv[-2:], FLAGS)
		self.assertEqual(argv[1:5], ["-m", "ipykernel_launcher", "-f", "{connection_file}"])
		spec = json.loads((self.data / "kernels" / "my-project" / "kernel.json").read_text())
		self.assertEqual(spec["display_name"], "Python (my-project)")

	def test_running_again_keeps_one_copy_of_each_flag(self):
		root = self.project("my-project")
		self.patch(root)
		self.patch(root)
		argv = self.kernel_argv("my-project")
		self.assertEqual([arg for arg in argv if arg in FLAGS], FLAGS)

	def test_with_flags_replaces_an_earlier_value_of_the_same_option(self):
		argv = kernel.with_flags(["python", "--IPKernelApp.kernel_class=other.Kernel", "-f", "{connection_file}"])
		self.assertEqual(argv, ["python", "-f", "{connection_file}", *FLAGS])

	def test_two_projects_get_two_kernels(self):
		self.patch(self.project("one"))
		self.patch(self.project("two"))
		self.assertEqual(sorted(path.name for path in (self.data / "kernels").iterdir()), ["one", "two"])

	def test_uses_the_current_folder_by_default(self):
		root = self.project("from-cwd")
		with mock.patch.object(Path, "cwd", return_value=root):
			kernel.patch_ipykernel(config_file=self.colab_config)
		self.assertEqual(self.kernel_argv("from-cwd")[-2:], FLAGS)

	def test_without_a_venv_it_asks_for_the_repository_root(self):
		empty = self.tmp / "work" / "empty"
		empty.mkdir(parents=True)
		with self.assertRaisesRegex(RuntimeError, r"no \.venv in .*repository root.*uv sync"):
			self.patch(empty)

	def test_without_ipykernel_in_the_venv_it_points_to_uv_add(self):
		root = self.project("bare", ipykernel=False)
		with self.assertRaisesRegex(RuntimeError, "uv add --dev ipykernel"):
			self.patch(root)
		self.assertFalse((self.data / "kernels").exists())

	def test_other_failures_show_the_output(self):
		root = self.project("broken")
		python = root / ".venv" / "bin" / "python"
		python.write_text("#!/bin/sh\necho boom >&2\nexit 3\n")
		with self.assertRaisesRegex(RuntimeError, "could not register the kernel:\nboom"):
			self.patch(root)

	def test_nothing_to_patch_without_the_colab_config(self):
		root = self.project("not-colab")
		plain = self.tmp / "plain.py"
		plain.write_text("c.Completer.use_jedi = False\n")
		for config in (self.tmp / "missing.py", plain):
			with self.subTest(config=config.name):
				kernel.patch_ipykernel(root, config_file=config)
		self.assertFalse((self.data / "kernels").exists())

	def test_off_colab_the_folder_is_not_even_looked_at(self):
		kernel.patch_ipykernel(self.tmp / "nowhere", config_file=self.tmp / "missing.py")


class CommandTests(unittest.TestCase):
	def test_command_runs_in_the_current_folder_without_config_or_session(self):
		with mock.patch.object(cli, "load_config", side_effect=AssertionError("no config needed")), mock.patch.object(
			kernel, "patch_ipykernel"
		) as patch:
			self.assertEqual(cli.main(["colab", "patch-ipykernel"]), 0)
		patch.assert_called_once_with()

	def test_errors_are_one_line_with_exit_code_1(self):
		import io
		from contextlib import redirect_stderr

		err = io.StringIO()
		with mock.patch.object(kernel, "patch_ipykernel", side_effect=RuntimeError("no .venv in /x.")), redirect_stderr(err):
			self.assertEqual(cli.main(["colab", "patch-ipykernel"]), 1)
		self.assertEqual(err.getvalue(), "take-me-cloud: no .venv in /x.\n")

	def test_takes_no_options(self):
		import io
		from contextlib import redirect_stderr

		with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
			cli.main(["colab", "patch-ipykernel", "--name", "x"])
		self.assertEqual(raised.exception.code, 2)

	def test_does_not_import_lightning_sdk(self):
		script = (
			"import sys\n"
			"from unittest import mock\n"
			"from take_me_cloud import cli, kernel\n"
			"with mock.patch.object(kernel, 'patch_ipykernel'): cli.main(['colab', 'patch-ipykernel'])\n"
			"print('lightning_sdk' in sys.modules, 'take_me_cloud.colab' in sys.modules)\n"
		)
		result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)
		self.assertEqual(result.stdout.strip().splitlines()[-1], "False False", result.stderr)


if __name__ == "__main__":
	unittest.main()
