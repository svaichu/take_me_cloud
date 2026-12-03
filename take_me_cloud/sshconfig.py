"""Edit the Lightning AI hosts in ~/.ssh/config and leave every other host alone.

A Lightning host is a `Host` block whose `HostName` is ssh.lightning.ai. The
comment lines directly above a `Host` line belong to that block.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
import os
import tempfile


LIGHTNING_SSH_HOST = "ssh.lightning.ai"


@dataclass
class Block:
	comments: list[str] = field(default_factory=list)
	body: list[str] = field(default_factory=list)

	@property
	def hosts(self) -> list[str]:
		fields = self.body[0].split()
		return fields[1:] if fields and fields[0].lower() == "host" else []

	@property
	def is_lightning(self) -> bool:
		for line in self.body[1:]:
			fields = line.replace("=", " ", 1).split()
			if len(fields) >= 2 and fields[0].lower() == "hostname" and fields[1].lower() == LIGHTNING_SSH_HOST:
				return True
		return False

	def lines(self) -> list[str]:
		lines = self.comments + self.body
		while lines and not lines[-1].strip():
			lines.pop()
		return lines


@dataclass
class SshConfig:
	preamble: list[str] = field(default_factory=list)
	blocks: list[Block] = field(default_factory=list)

	@classmethod
	def parse(cls, text: str) -> SshConfig:
		config = cls()
		current: Block | None = None
		pending: list[str] = []

		def flush() -> None:
			(current.body if current else config.preamble).extend(pending)
			pending.clear()

		for line in text.splitlines():
			stripped = line.strip()
			keyword = stripped.split(maxsplit=1)[0].lower() if stripped else ""
			if keyword in ("host", "match"):
				current = Block(comments=list(pending), body=[line])
				pending.clear()
				config.blocks.append(current)
			elif stripped.startswith("#"):
				pending.append(line)
			else:
				# A blank or config line ends the comment run: it was not about the next block.
				pending.append(line)
				flush()
		flush()
		return config

	def render(self) -> str:
		chunks: list[list[str]] = []
		preamble = list(self.preamble)
		while preamble and not preamble[-1].strip():
			preamble.pop()
		if preamble:
			chunks.append(preamble)
		chunks.extend(block.lines() for block in self.blocks)
		text = "\n\n".join("\n".join(chunk) for chunk in chunks if chunk)
		return text + "\n" if text else ""

	def lightning_hosts(self) -> list[str]:
		return [host for block in self.blocks if block.is_lightning for host in block.hosts]

	def other_hosts(self) -> list[str]:
		return [host for block in self.blocks if not block.is_lightning for host in block.hosts]

	def remove_lightning(self, host: str | None = None) -> None:
		"""Drop every Lightning block, or only those naming `host`."""

		self.blocks = [
			block
			for block in self.blocks
			if not block.is_lightning or (host is not None and host not in block.hosts)
		]

	def add(self, entry: str) -> None:
		self.blocks.append(Block(body=entry.rstrip("\n").splitlines()))


@dataclass(frozen=True)
class SyncResult:
	added: list[str]
	removed: list[str]
	kept_other: int
	shadowed: list[str]


def ssh_config_path() -> Path:
	return Path.home() / ".ssh" / "config"


def read_ssh_config(path: Path | None = None) -> SshConfig:
	path = path or ssh_config_path()
	return SshConfig.parse(path.read_text(encoding="utf-8") if path.exists() else "")


def write_ssh_config(config: SshConfig, path: Path | None = None) -> None:
	"""Replace the file atomically, keeping the previous version as config.bak."""

	path = path or ssh_config_path()
	path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
	text = config.render()
	mode = 0o600
	if path.exists():
		mode = path.stat().st_mode & 0o777
		path.with_name(path.name + ".bak").write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
	fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".config.")
	try:
		with os.fdopen(fd, "w", encoding="utf-8") as handle:
			handle.write(text)
		os.chmod(tmp, mode)
		os.replace(tmp, path)
	except BaseException:
		Path(tmp).unlink(missing_ok=True)
		raise


def sync_lightning_hosts(config: SshConfig, entries: Mapping[str, str]) -> SyncResult:
	"""Make the Lightning hosts exactly `entries` (host -> rendered Host block)."""

	before = set(config.lightning_hosts())
	config.remove_lightning()
	for host in sorted(entries):
		config.add(entries[host])
	others = config.other_hosts()
	return SyncResult(
		added=sorted(set(entries) - before),
		removed=sorted(before - set(entries)),
		kept_other=len(others),
		shadowed=sorted(set(others) & set(entries)),
	)


def upsert_lightning_host(config: SshConfig, host: str, entry: str) -> None:
	config.remove_lightning(host)
	config.add(entry)
