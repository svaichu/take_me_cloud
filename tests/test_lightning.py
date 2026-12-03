"""Lightning AI tests. The SDK calls are mocked, except in LiveLightningTests."""

from pathlib import Path
from types import SimpleNamespace
from unittest import mock
import os
import tempfile
import unittest

from take_me_cloud import lightning, sshconfig
from take_me_cloud.config import Config, LightningConfig, LightningTeamspace
from take_me_cloud.lightning import StudioInfo


def studio(name: str, teamspace: str = "me/ts", studio_id: str | None = None, **kwargs) -> StudioInfo:
	values = dict(status="Running", machine="T4", user="me", mine=True)
	values.update(kwargs)
	return StudioInfo(name=name, id=studio_id or f"id-{name}", teamspace=teamspace, **values)


class HomeMixin:
	def setUp(self):
		super().setUp()
		tmp = tempfile.TemporaryDirectory()
		self.addCleanup(tmp.cleanup)
		self.home = Path(tmp.name)
		patcher = mock.patch.object(Path, "home", return_value=self.home)
		patcher.start()
		self.addCleanup(patcher.stop)
		self.ssh_config = self.home / ".ssh" / "config"
		self.ssh_config.parent.mkdir()


class AccountTests(unittest.TestCase):
	def test_accessible_teamspaces_names_owners(self):
		api = mock.Mock()
		api._get_organizations_for_authed_user.return_value = [SimpleNamespace(id="o1", name="org")]
		api._get_all_teamspace_memberships.return_value = [
			SimpleNamespace(owner_id="u1", name="mine", project_id="p1"),
			SimpleNamespace(owner_id="o1", name="shared", project_id="p2"),
			SimpleNamespace(owner_id="u2", name="theirs", project_id="p3"),
		]
		api._get_user_by_id.return_value = SimpleNamespace(username="friend")
		lightning._username.cache_clear()
		with (
			mock.patch.object(lightning, "_user_api", return_value=api),
			mock.patch.object(lightning, "_authed_user", return_value=("u1", "me")),
		):
			refs = lightning.accessible_teamspaces()
		self.assertEqual(
			[(ref.slug, ref.id) for ref in refs],
			[("friend/theirs", "p3"), ("me/mine", "p1"), ("org/shared", "p2")],
		)

	def test_studio_info_reads_status_and_machine(self):
		running = SimpleNamespace(
			name="a",
			id="1",
			user_id="u1",
			code_status=SimpleNamespace(
				in_use=SimpleNamespace(phase="CLOUD_SPACE_INSTANCE_STATE_RUNNING", compute_config=SimpleNamespace(name="lit-t4-1"))
			),
			code_config=None,
		)
		stopped = SimpleNamespace(
			name="b",
			id="2",
			user_id="u1",
			code_status=None,
			code_config=SimpleNamespace(compute_config=SimpleNamespace(name="cpu-4")),
		)
		with mock.patch.object(lightning, "_authed_user", return_value=("u1", "me")):
			a = lightning._studio_info(running, "me/ts", "u1")
			b = lightning._studio_info(stopped, "me/ts", "u1")
		self.assertEqual((a.status, a.machine, a.mine), ("Running", "T4", True))
		self.assertEqual((b.status, b.machine), ("Stopped", "CPU"))

	def test_list_filters_other_users(self):
		api = mock.Mock()
		api.list_studios.return_value = [
			SimpleNamespace(name="mine", id="1", user_id="u1", code_status=None, code_config=None),
			SimpleNamespace(name="theirs", id="2", user_id="u2", code_status=None, code_config=None),
		]
		refs = [lightning.TeamspaceRef("me/ts", "p1")]
		lightning._username.cache_clear()
		with (
			mock.patch("lightning_sdk.api.TeamspaceApi", return_value=api),
			mock.patch.object(lightning, "_authed_user", return_value=("u1", "me")),
			mock.patch.object(lightning, "_user_api") as user_api,
		):
			user_api.return_value._get_user_by_id.return_value = SimpleNamespace(username="bob")
			self.assertEqual([s.name for s in lightning.list_studios(teamspaces=refs)], ["mine"])
			everyone = lightning.list_studios(include_others=True, teamspaces=refs)
		self.assertEqual([(s.name, s.user) for s in everyone], [("mine", "me"), ("theirs", "bob")])

	def test_format_groups_by_teamspace(self):
		text = lightning.format_studios([studio("b", "org/x"), studio("a", "me/ts", machine=None, status="Stopped")])
		self.assertLess(text.index("Teamspace: me/ts"), text.index("Teamspace: org/x"))
		self.assertIn("NAME", text)
		self.assertRegex(text, r"a\s+-\s+Stopped")
		self.assertEqual(lightning.format_studios([]), "No studios found.")


class SshSyncTests(HomeMixin, unittest.TestCase):
	EXISTING = (
		"Host personal\n  HostName example.com\n\n"
		"Host gone\n  User s_gone\n  HostName ssh.lightning.ai\n  IdentityFile ~/.ssh/lightning_rsa\n"
	)

	def sync(self, studios):
		with (
			mock.patch.object(lightning, "list_studios", return_value=studios),
			mock.patch.object(lightning, "_ensure_ssh_key") as ensure_key,
		):
			result = lightning.sync_ssh()
		ensure_key.assert_called_once()
		return result

	def test_hosts_match_listed_studios_and_others_are_kept(self):
		self.ssh_config.write_text(self.EXISTING)
		studios = [studio("alpha"), studio("beta", "org/x")]
		result = self.sync(studios)

		config = sshconfig.read_ssh_config()
		self.assertEqual(sorted(config.lightning_hosts()), ["alpha", "beta"])
		self.assertEqual(config.other_hosts(), ["personal"])
		self.assertEqual(result.removed, ["gone"])
		text = self.ssh_config.read_text()
		self.assertIn("User s_id-alpha", text)
		self.assertIn("IdentityFile ~/.ssh/lightning_ed25519", text)

	def test_duplicate_names_are_refused_before_writing(self):
		self.ssh_config.write_text(self.EXISTING)
		with self.assertRaisesRegex(ValueError, "Rename these studios: same"):
			self.sync([studio("same", "me/a"), studio("same", "org/b")])
		self.assertEqual(self.ssh_config.read_text(), self.EXISTING)


class CreateTests(HomeMixin, unittest.TestCase):
	def setUp(self):
		super().setUp()
		self.config = Config(
			env=(),
			setup_commands=(),
			lightning=LightningConfig(machine="CPU", teamspaces=(LightningTeamspace("me/ts", "T4"),)),
		)
		self.studio_cls = mock.patch("lightning_sdk.Studio").start()
		self.addCleanup(mock.patch.stopall)
		created = self.studio_cls.return_value
		created.name, created.id = "box", "new-id"
		created.run_with_exit_code.return_value = ("ok", 0)
		mock.patch.object(lightning, "_ensure_ssh_key").start()
		mock.patch("take_me_cloud.bootstrap.local_vscode_commit", return_value=None).start()

	def test_create_starts_sets_up_and_adds_ssh_host(self):
		with mock.patch.object(lightning, "list_studios", return_value=[]):
			lightning.create(self.config, "box")
		self.studio_cls.assert_called_once_with(name="box", teamspace="me/ts", cloud=None, create_ok=True)
		self.studio_cls.return_value.start.assert_called_once_with("T4", interruptible=None)
		command = self.studio_cls.return_value.run_with_exit_code.call_args.args[0]
		self.assertTrue(command.startswith("bash -lc "))
		self.assertEqual(sshconfig.read_ssh_config().lightning_hosts(), ["box"])

	def test_existing_studio_needs_replace(self):
		with (
			mock.patch.object(lightning, "list_studios", return_value=[studio("box")]),
			self.assertRaisesRegex(ValueError, "--replace"),
		):
			lightning.create(self.config, "box")
		self.studio_cls.assert_not_called()

	def test_replace_deletes_first(self):
		existing = mock.Mock()
		with (
			mock.patch.object(lightning, "list_studios", return_value=[studio("box", "org/other")]),
			mock.patch.object(lightning, "_open", return_value=existing),
		):
			lightning.create(self.config, "box", replace=True, machine="L4", setup=False)
		existing.delete.assert_called_once()
		self.studio_cls.return_value.start.assert_called_once_with("L4", interruptible=None)
		self.studio_cls.return_value.run_with_exit_code.assert_not_called()

	def test_no_machine_is_an_error_before_any_change(self):
		config = Config(lightning=LightningConfig(teamspaces=(LightningTeamspace("me/ts"),)))
		existing = mock.Mock()
		with (
			mock.patch.object(lightning, "list_studios", return_value=[studio("box")]),
			mock.patch.object(lightning, "_open", return_value=existing),
			self.assertRaisesRegex(ValueError, "No machine"),
		):
			lightning.create(config, "box", replace=True, setup=False)
		existing.delete.assert_not_called()
		self.studio_cls.assert_not_called()

	def test_start_without_machine_is_an_error(self):
		with (
			mock.patch.object(lightning, "_find", return_value=studio("box")),
			mock.patch.object(lightning, "_open") as opened,
			self.assertRaisesRegex(ValueError, "No machine"),
		):
			lightning.start(Config(), "box")
		opened.return_value.start.assert_not_called()

	def test_failed_setup_is_an_error(self):
		self.studio_cls.return_value.run_with_exit_code.return_value = ("boom", 1)
		with (
			mock.patch.object(lightning, "list_studios", return_value=[]),
			self.assertRaisesRegex(RuntimeError, "exit code 1"),
		):
			lightning.create(self.config, "box")

	def test_studio_gets_the_shared_vscode_extensions(self):
		config = Config(vscode_extensions=("ms-python.python",), lightning=self.config.lightning)
		with mock.patch.object(lightning, "list_studios", return_value=[]):
			lightning.create(config, "box")
		command = self.studio_cls.return_value.run_with_exit_code.call_args.args[0]
		self.assertIn("--install-extension", command)
		self.assertIn("ms-python.python", command)

	def test_go_with_vscode_opens_the_repository_in_the_studio_home(self):
		studio_obj = self.studio_cls.return_value
		studio_obj.run_with_exit_code.side_effect = [("ok", 0), ("/teamspace/studios/this_studio", 0)]
		with (
			mock.patch.object(lightning, "list_studios", return_value=[]),
			mock.patch("take_me_cloud.vscode.local_code", return_value="/usr/bin/code"),
			mock.patch("take_me_cloud.vscode.open_remote_folder") as open_folder,
		):
			lightning.create(Config(github_user="me", lightning=self.config.lightning), "box", repo="proj", vscode=True)
		open_folder.assert_called_once_with("/usr/bin/code", "box", "/teamspace/studios/this_studio/proj")

	def test_vscode_needs_ssh(self):
		with self.assertRaisesRegex(ValueError, "--no-ssh"):
			lightning.create(self.config, "box", ssh=False, vscode=True)
		self.studio_cls.assert_not_called()

	def test_tokens_go_to_studio_env(self):
		config = Config(env=("TMC_TEST_TOKEN",), setup_commands=(), lightning=self.config.lightning)
		with (
			mock.patch.dict(os.environ, {"TMC_TEST_TOKEN": "secret"}),
			mock.patch.object(lightning, "list_studios", return_value=[]),
		):
			lightning.create(config, "box")
		self.studio_cls.return_value.set_env.assert_called_once_with({"TMC_TEST_TOKEN": "secret"})

	def test_delete_removes_ssh_host(self):
		self.ssh_config.write_text("Host box\n  User s_1\n  HostName ssh.lightning.ai\n\nHost other\n  HostName x\n")
		handle = mock.Mock()
		with (
			mock.patch.object(lightning, "list_studios", return_value=[studio("box")]),
			mock.patch.object(lightning, "_open", return_value=handle),
		):
			lightning.delete("box", assume_yes=True)
		handle.delete.assert_called_once()
		config = sshconfig.read_ssh_config()
		self.assertEqual(config.lightning_hosts(), [])
		self.assertEqual(config.other_hosts(), ["other"])


@unittest.skipUnless(
	os.environ.get("TMC_LIVE_TESTS") and os.environ.get("LIGHTNING_API_KEY"),
	"set TMC_LIVE_TESTS=1 and Lightning credentials to run against your account",
)
class LiveLightningTests(HomeMixin, unittest.TestCase):
	"""Read-only checks against the real Lightning AI account; ~/.ssh/config is a temporary copy."""

	def test_auth(self):
		user_id, user_name = lightning._authed_user()
		self.assertTrue(user_id)
		self.assertTrue(user_name)

	def test_list(self):
		self.assertIsInstance(lightning.format_studios(lightning.list_studios()), str)

	def test_ssh_sync_matches_list(self):
		self.ssh_config.write_text("Host personal\n  HostName example.com\n")
		studios = lightning.list_studios()
		# Skip registering an SSH key with the account from a test.
		with mock.patch.object(lightning, "_ensure_ssh_key"):
			lightning.sync_ssh()
		config = sshconfig.read_ssh_config()
		self.assertEqual(sorted(config.lightning_hosts()), sorted(s.name for s in studios))
		self.assertEqual(config.other_hosts(), ["personal"])


if __name__ == "__main__":
	unittest.main()
