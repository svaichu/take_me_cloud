from pathlib import Path
from unittest import mock
import json
import tempfile
import unittest

from take_me_cloud import colab
from take_me_cloud.config import ColabConfig, Config


class ColabTests(unittest.TestCase):
	def setUp(self):
		tmp = tempfile.TemporaryDirectory()
		self.addCleanup(tmp.cleanup)
		self.sessions = Path(tmp.name) / "sessions.json"
		mock.patch.object(colab, "SESSIONS_FILE", self.sessions).start()
		self.run = mock.patch.object(colab, "run_colab", return_value=0).start()
		mock.patch("take_me_cloud.bootstrap.local_vscode_commit", return_value=None).start()
		self.addCleanup(mock.patch.stopall)
		self.config = Config(env=(), setup_commands=("echo hi",))

	def calls(self):
		return [call.args[0] for call in self.run.call_args_list]

	def test_create_allocates_then_sets_up_over_ssh(self):
		colab.create(self.config, "box", gpu="t4", high_mem=True)
		self.assertEqual(self.calls(), [["new", "-s", "box", "--gpu", "T4", "--high-mem"], ["ssh", "-s", "box", "--", "bash", "-s"]])
		script = self.run.call_args_list[1].kwargs["input"]
		self.assertIn("echo hi", script)
		self.assertTrue(script.endswith("main </dev/null\n"))

	def test_clone_goes_into_home(self):
		colab.setup(self.config, "box", repo="me/proj")
		script = self.run.call_args.kwargs["input"]
		self.assertIn('"$HOME/proj"', script)
		self.assertNotIn("/content", script)

	def test_colab_gets_its_vscode_extensions(self):
		config = Config(vscode_extensions=("ms-python.python",), colab=ColabConfig(vscode_extensions=("ms-toolsai.jupyter",)))
		colab.setup(config, "box", repo="me/proj")
		script = self.run.call_args.kwargs["input"]
		self.assertIn("ms-toolsai.jupyter", script)
		self.assertNotIn("ms-python.python", script)
		self.assertIn("--install-extension", script)
		self.assertNotIn("extensions.json", script)

	def test_defaults_come_from_config(self):
		config = Config(env=(), colab=ColabConfig(tpu="V5E1"))
		colab.create(config, "box", setup=False)
		self.assertEqual(self.calls(), [["new", "-s", "box", "--tpu", "v5e1"]])

	def test_cli_accelerator_overrides_config(self):
		config = Config(env=(), colab=ColabConfig(tpu="V5E1"))
		colab.create(config, "box", gpu="L4", setup=False)
		self.assertEqual(self.calls(), [["new", "-s", "box", "--gpu", "L4"]])

	def test_existing_session_needs_replace(self):
		self.sessions.write_text(json.dumps({"box": {}}))
		with self.assertRaisesRegex(ValueError, "--replace"):
			colab.create(self.config, "box")
		self.run.assert_not_called()

	def test_replace_stops_first(self):
		self.sessions.write_text(json.dumps({"box": {}}))
		colab.create(self.config, "box", replace=True, setup=False)
		self.assertEqual(self.calls(), [["stop", "-s", "box"], ["new", "-s", "box"]])

	def test_failed_allocation_skips_setup(self):
		self.run.return_value = 1
		with self.assertRaisesRegex(RuntimeError, "Creating Colab session 'box' failed"):
			colab.create(self.config, "box")
		self.assertEqual(len(self.calls()), 1)

	def test_unknown_accelerator(self):
		with self.assertRaises(ValueError):
			colab.accelerator_args("V100", None, False)

	def test_ssh_passes_command(self):
		colab.ssh("box", ["ls", "-la"])
		colab.ssh("box", [])
		self.assertEqual(self.calls(), [["ssh", "-s", "box", "--", "ls", "-la"], ["ssh", "-s", "box"]])

	def test_unreadable_sessions_file(self):
		self.sessions.write_text("not json")
		self.assertEqual(colab.local_session_names(), set())


if __name__ == "__main__":
	unittest.main()
