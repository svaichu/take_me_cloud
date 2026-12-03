from unittest import mock
import subprocess
import unittest

from take_me_cloud import vscode


class VscodeTests(unittest.TestCase):
	def test_folder_uri(self):
		self.assertEqual(
			vscode.folder_uri("colab-box", "/root/my proj"), "vscode-remote://ssh-remote+colab-box/root/my%20proj"
		)

	def test_needs_code(self):
		with mock.patch("shutil.which", return_value=None), self.assertRaisesRegex(RuntimeError, "`code`"):
			vscode.local_code()

	def test_needs_remote_ssh(self):
		listed = subprocess.CompletedProcess([], 0, stdout="ms-python.python\n")
		with (
			mock.patch("shutil.which", return_value="/usr/bin/code"),
			mock.patch("subprocess.run", return_value=listed),
			self.assertRaisesRegex(RuntimeError, "Remote - SSH"),
		):
			vscode.local_code()

	def test_opens_a_new_window(self):
		listed = subprocess.CompletedProcess([], 0, stdout="MS-vscode-remote.remote-ssh\n")
		with mock.patch("shutil.which", return_value="/usr/bin/code"), mock.patch("subprocess.run", return_value=listed):
			code = vscode.local_code()
		with mock.patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0)) as run:
			vscode.open_remote_folder(code, "colab-box", "/root/proj")
		run.assert_called_once_with(
			["/usr/bin/code", "--new-window", "--folder-uri", "vscode-remote://ssh-remote+colab-box/root/proj"]
		)


if __name__ == "__main__":
	unittest.main()
