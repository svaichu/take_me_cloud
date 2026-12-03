"""Terminal helpers shared by the providers."""

from __future__ import annotations

from collections.abc import Sequence
import sys


def render_table(headers: Sequence[str], rows: Sequence[Sequence[str]], indent: str = "  ") -> str:
	widths = [len(header) for header in headers]
	for row in rows:
		for index, value in enumerate(row):
			widths[index] = max(widths[index], len(value))

	def line(values: Sequence[str]) -> str:
		return indent + "  ".join(value.ljust(widths[index]) for index, value in enumerate(values)).rstrip()

	return "\n".join([line(headers), indent + "  ".join("─" * width for width in widths), *map(line, rows)])


def choose(prompt: str, options: Sequence[str], flag: str) -> str:
	"""Pick one option, asking on a terminal when there is more than one."""

	if not options:
		raise ValueError(f"Nothing to choose from. Pass {flag}.")
	if len(options) == 1:
		return options[0]
	if not sys.stdin.isatty():
		raise ValueError(f"{prompt} is ambiguous ({', '.join(options)}). Pass {flag}.")

	print(f"{prompt}:")
	for index, option in enumerate(options, start=1):
		print(f"  {index}. {option}")
	while True:
		choice = input(f"Select 1-{len(options)}: ").strip()
		if choice.isdigit() and 1 <= int(choice) <= len(options):
			return options[int(choice) - 1]
		print(f"Enter a number between 1 and {len(options)}.")


def confirm(question: str, assume_yes: bool) -> bool:
	if assume_yes:
		return True
	if not sys.stdin.isatty():
		raise ValueError(f"{question} Pass --yes to confirm without a terminal.")
	return input(f"{question} [y/N] ").strip().lower() in ("y", "yes")


def info(message: str) -> None:
	print(message, file=sys.stderr)
