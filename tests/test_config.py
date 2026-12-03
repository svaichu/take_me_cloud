from pathlib import Path
from unittest import mock
import tempfile
import json
import unittest

from take_me_cloud import config as config_module
from take_me_cloud.config import Config, ConfigError, load_config, parse_config


class ParseConfigTests(unittest.TestCase):
	def test_empty_file_sets_nothing(self):
		config = parse_config(None)
		self.assertEqual(config, Config())
		self.assertIsNone(config.lightning.machine)
		self.assertEqual(config.env, ())
		self.assertEqual(config.setup_commands, ())
		self.assertEqual(config.bash_history, ())
		self.assertEqual(config.vscode_extensions_for("lightning"), ())
		self.assertEqual(config.vscode_extensions_for("colab"), ())
		self.assertIsNone(config.vscode_settings_text())

	def test_full_config(self):
		config = parse_config(
			{
				"github_user": "me",
				"env": ["A"],
				"setup_commands": ["echo hi"],
				"bash_history": ["ls", "", "git status"],
				"vscode_settings": {"editor.tabSize": 2},
				"lightning": {
					"machine": "T4",
					"cloud": "AWS",
					"teamspaces": ["me/one", {"name": "org/two", "machine": "L4"}],
					"vscode_extensions": ["ms-python.python"],
				},
				"colab": {"gpu": "T4", "high_mem": True},
			}
		)
		self.assertEqual(config.github_user, "me")
		self.assertEqual(config.env, ("A",))
		self.assertEqual(config.setup_commands, ("echo hi",))
		self.assertEqual(config.bash_history, ("ls", "git status"))
		self.assertEqual(json.loads(config.vscode_settings_text()), {"editor.tabSize": 2})
		self.assertEqual([entry.name for entry in config.lightning.teamspaces], ["me/one", "org/two"])
		self.assertEqual(config.lightning.machine_for("org/two"), "L4")
		self.assertEqual(config.lightning.machine_for("me/one"), "T4")
		self.assertEqual(config.vscode_extensions_for("lightning"), ("ms-python.python",))
		self.assertEqual(config.colab.gpu, "T4")
		self.assertTrue(config.colab.high_mem)

	def test_vscode_extensions_per_cloud_replace_the_shared_list(self):
		config = parse_config(
			{
				"vscode_extensions": ["ms-python.python", "ms-toolsai.jupyter"],
				"lightning": {"vscode_extensions": ["ms-python.python"]},
				"colab": {"gpu": "T4"},
			}
		)
		self.assertEqual(config.vscode_extensions_for("lightning"), ("ms-python.python",))
		self.assertEqual(config.vscode_extensions_for("colab"), ("ms-python.python", "ms-toolsai.jupyter"))

	def test_empty_cloud_extensions_turn_them_off_for_that_cloud(self):
		for value in ([], None):
			with self.subTest(value=value):
				config = parse_config({"vscode_extensions": ["ms-python.python"], "colab": {"vscode_extensions": value}})
				self.assertEqual(config.vscode_extensions_for("colab"), ())
				self.assertEqual(config.vscode_extensions_for("lightning"), ("ms-python.python",))

	def test_values_set_to_nothing_stay_empty(self):
		config = parse_config({"env": None, "setup_commands": [], "lightning": {"machine": None}})
		self.assertEqual(config.env, ())
		self.assertEqual(config.setup_commands, ())
		self.assertIsNone(config.lightning.machine_for("me/ts"))

	def test_unknown_keys_are_errors(self):
		for raw in (
			{"bash_history_file": "x"},
			{"Colab": {"host": "colab"}},
			{"lightning": {"machine_default": "T4"}},
			{"colab": {"host": "colab"}},
			{"lightning": {"teamspaces": [{"name": "me/ts", "cloud": "AWS"}]}},
		):
			with self.subTest(raw=raw), self.assertRaisesRegex(ConfigError, "Unknown key"):
				parse_config(raw)

	def test_wrong_types(self):
		for raw in (
			{"env": "GH_TOKEN"},
			{"bash_history": [1]},
			{"vscode_extensions": "ms-python.python"},
			{"vscode_settings": ["a"]},
			{"colab": {"high_mem": "yes"}},
			{"lightning": []},
		):
			with self.subTest(raw=raw), self.assertRaises(ConfigError):
				parse_config(raw)

	def test_teamspace_needs_owner(self):
		with self.assertRaises(ConfigError):
			parse_config({"lightning": {"teamspaces": ["no-owner"]}})

	def test_gpu_and_tpu_conflict(self):
		with self.assertRaises(ConfigError):
			parse_config({"colab": {"gpu": "T4", "tpu": "v5e1"}})

	def test_missing_file_sets_nothing(self):
		with tempfile.TemporaryDirectory() as home, mock.patch.object(Path, "home", return_value=Path(home)):
			self.assertEqual(load_config(), Config())

	def _write(self, home: str, text: str) -> None:
		path = config_module.config_path()
		path.parent.mkdir(parents=True)
		path.write_text(text, encoding="utf-8")

	def test_invalid_yaml(self):
		with tempfile.TemporaryDirectory() as home, mock.patch.object(Path, "home", return_value=Path(home)):
			self._write(home, "a: [")
			with self.assertRaises(ConfigError):
				load_config()

	def test_errors_name_the_file(self):
		with tempfile.TemporaryDirectory() as home, mock.patch.object(Path, "home", return_value=Path(home)):
			self._write(home, "typo: 1\n")
			with self.assertRaisesRegex(ConfigError, "take_me_cloud_config.yaml: Unknown key 'typo'"):
				load_config()


class RepoUrlTests(unittest.TestCase):
	def test_owner_and_name(self):
		self.assertEqual(Config().repo_url("me/proj"), ("https://github.com/me/proj.git", "proj"))

	def test_bare_name_uses_github_user(self):
		self.assertEqual(Config(github_user="me").repo_url("proj/"), ("https://github.com/me/proj.git", "proj"))

	def test_bare_name_without_github_user(self):
		with self.assertRaisesRegex(ConfigError, "github_user"):
			Config().repo_url("proj")

	def test_full_urls(self):
		self.assertEqual(Config().repo_url("git@github.com:me/proj.git")[1], "proj")
		self.assertEqual(Config().repo_url("https://gitlab.com/a/b/proj.git")[1], "proj")

	def test_rejects_shell_characters(self):
		with self.assertRaises(ConfigError):
			Config().repo_url('me/"$(rm -rf ~)"')


if __name__ == "__main__":
	unittest.main()
