from pathlib import Path
from unittest import mock
import tempfile
import json
import unittest

from take_me_cloud import config as config_module
from take_me_cloud.config import Config, ConfigError, load_config, parse_config


class ParseConfigTests(unittest.TestCase):
	def test_empty_file_gives_defaults(self):
		config = parse_config(None)
		self.assertEqual(config, Config())
		self.assertEqual(config.lightning.machine, "CPU")
		self.assertEqual(config.env, ("GH_TOKEN", "HF_TOKEN"))

	def test_full_config(self):
		config = parse_config(
			{
				"github_user": "me",
				"env": ["A"],
				"setup_commands": ["echo hi"],
				"lightning": {
					"machine": "T4",
					"cloud": "AWS",
					"teamspaces": ["me/one", {"name": "org/two", "machine": "L4"}],
					"vscode_extensions": [],
				},
				"colab": {"gpu": "T4", "high_mem": True},
			}
		)
		self.assertEqual(config.github_user, "me")
		self.assertEqual(config.env, ("A",))
		self.assertEqual(config.setup_commands, ("echo hi",))
		self.assertEqual([entry.name for entry in config.lightning.teamspaces], ["me/one", "org/two"])
		self.assertEqual(config.lightning.machine_for("org/two"), "L4")
		self.assertEqual(config.lightning.machine_for("me/one"), "T4")
		self.assertEqual(config.lightning.vscode_extensions, ())
		self.assertEqual(config.colab.gpu, "T4")
		self.assertTrue(config.colab.high_mem)

	def test_old_section_is_explained(self):
		with self.assertRaisesRegex(ConfigError, "Rename it to 'lightning'"):
			parse_config({"Lightning AI": {"machine_default": "T4"}})

	def test_teamspace_needs_owner(self):
		with self.assertRaises(ConfigError):
			parse_config({"lightning": {"teamspaces": ["no-owner"]}})

	def test_gpu_and_tpu_conflict(self):
		with self.assertRaises(ConfigError):
			parse_config({"colab": {"gpu": "T4", "tpu": "v5e1"}})

	def test_relative_paths_start_at_dot_config(self):
		with tempfile.TemporaryDirectory() as home, mock.patch.object(Path, "home", return_value=Path(home)):
			config = parse_config({"bash_history_file": "history.txt"})
			self.assertEqual(config.bash_history_file, Path(home) / ".config" / "history.txt")

	def test_missing_file_gives_defaults(self):
		with tempfile.TemporaryDirectory() as home, mock.patch.object(Path, "home", return_value=Path(home)):
			self.assertEqual(load_config(), Config())

	def test_invalid_yaml(self):
		with tempfile.TemporaryDirectory() as home, mock.patch.object(Path, "home", return_value=Path(home)):
			path = config_module.config_path()
			path.parent.mkdir(parents=True)
			path.write_text("a: [", encoding="utf-8")
			with self.assertRaises(ConfigError):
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


class BashHistoryTests(unittest.TestCase):
	def test_packaged_history_skips_comments(self):
		commands = Config().bash_history_commands()
		self.assertTrue(commands)
		self.assertFalse(any(line.startswith("#") or not line.strip() for line in commands))

	def test_inline_history_wins_over_file(self):
		config = parse_config({"bash_history": ["ls", "", "git status"], "bash_history_file": "/nonexistent"})
		self.assertEqual(config.bash_history_commands(), ["ls", "git status"])

	def test_missing_history_file(self):
		with self.assertRaises(ConfigError):
			Config(bash_history_file=Path("/nonexistent/history")).bash_history_commands()


class VscodeSettingsTests(unittest.TestCase):
	def test_inline_settings_win_over_file(self):
		config = parse_config({"vscode_settings": {"editor.tabSize": 2}, "vscode_settings_json": "/nonexistent.json"})
		self.assertEqual(json.loads(config.vscode_settings()), {"editor.tabSize": 2})

	def test_default_is_packaged_file(self):
		self.assertIn("python.testing", Config().vscode_settings())

	def test_inline_settings_must_be_a_mapping(self):
		with self.assertRaises(ConfigError):
			parse_config({"vscode_settings": ["a"]})


if __name__ == "__main__":
	unittest.main()
