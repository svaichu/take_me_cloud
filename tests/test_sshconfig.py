from pathlib import Path
import tempfile
import unittest

from take_me_cloud import sshconfig
from take_me_cloud.sshconfig import SshConfig


def entry(host: str, user: str = "s_1") -> str:
	return f"Host {host}\n  User {user}\n  Hostname ssh.lightning.ai\n  IdentityFile ~/.ssh/lightning_ed25519\n"


EXISTING = """\
Include ~/.ssh/extra

# my work box
Host work
  HostName work.example.com
  User me

Host old-studio
  User s_old
  HostName ssh.lightning.ai
  IdentityFile ~/.ssh/lightning_rsa

# about github
Host github.com
  IdentityFile ~/.ssh/id_ed25519

Host keep
  User s_9
  Hostname ssh.lightning.ai
"""


class ParseTests(unittest.TestCase):
	def test_round_trip_keeps_content(self):
		self.assertEqual(SshConfig.parse(EXISTING).render(), EXISTING)

	def test_finds_lightning_hosts(self):
		config = SshConfig.parse(EXISTING)
		self.assertEqual(config.lightning_hosts(), ["old-studio", "keep"])
		self.assertEqual(config.other_hosts(), ["work", "github.com"])

	def test_hostname_with_equals_sign(self):
		config = SshConfig.parse("Host a\n  HostName=ssh.lightning.ai\n")
		self.assertEqual(config.lightning_hosts(), ["a"])

	def test_empty(self):
		self.assertEqual(SshConfig.parse("").render(), "")


class SyncTests(unittest.TestCase):
	def test_sync_replaces_only_lightning_hosts(self):
		config = SshConfig.parse(EXISTING)
		result = sshconfig.sync_lightning_hosts(config, {"keep": entry("keep", "s_9b"), "new": entry("new")})
		self.assertEqual(result.added, ["new"])
		self.assertEqual(result.removed, ["old-studio"])
		self.assertEqual(result.kept_other, 2)
		text = config.render()
		self.assertIn("Include ~/.ssh/extra", text)
		self.assertIn("# my work box\nHost work\n  HostName work.example.com", text)
		self.assertIn("# about github\nHost github.com", text)
		self.assertNotIn("old-studio", text)
		self.assertNotIn("lightning_rsa", text)
		self.assertIn("User s_9b", text)
		self.assertEqual(SshConfig.parse(text).lightning_hosts(), ["keep", "new"])

	def test_sync_to_nothing_removes_all_lightning_hosts(self):
		config = SshConfig.parse(EXISTING)
		sshconfig.sync_lightning_hosts(config, {})
		self.assertEqual(config.lightning_hosts(), [])
		self.assertEqual(config.other_hosts(), ["work", "github.com"])

	def test_reports_shadowed_hosts(self):
		config = SshConfig.parse(EXISTING)
		result = sshconfig.sync_lightning_hosts(config, {"work": entry("work")})
		self.assertEqual(result.shadowed, ["work"])

	def test_upsert_replaces_same_host(self):
		config = SshConfig.parse(EXISTING)
		sshconfig.upsert_lightning_host(config, "keep", entry("keep", "s_new"))
		text = config.render()
		self.assertEqual(text.count("Host keep"), 1)
		self.assertIn("User s_new", text)
		self.assertIn("Host old-studio", text)


class FileTests(unittest.TestCase):
	def test_write_keeps_mode_and_backup(self):
		with tempfile.TemporaryDirectory() as tmp:
			path = Path(tmp) / ".ssh" / "config"
			path.parent.mkdir()
			path.write_text(EXISTING)
			path.chmod(0o644)
			config = sshconfig.read_ssh_config(path)
			config.remove_lightning()
			sshconfig.write_ssh_config(config, path)
			self.assertEqual(path.stat().st_mode & 0o777, 0o644)
			self.assertEqual(path.with_name("config.bak").read_text(), EXISTING)
			self.assertNotIn("ssh.lightning.ai", path.read_text())

	def test_new_file_is_private(self):
		with tempfile.TemporaryDirectory() as tmp:
			path = Path(tmp) / ".ssh" / "config"
			config = SshConfig()
			config.add(entry("a"))
			sshconfig.write_ssh_config(config, path)
			self.assertEqual(path.stat().st_mode & 0o777, 0o600)
			self.assertEqual(path.read_text(), entry("a"))


if __name__ == "__main__":
	unittest.main()
