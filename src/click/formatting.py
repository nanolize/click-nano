from __future__ import annotations

import collections.abc as cabc
import re
from contextlib import contextmanager
from gettext import gettext as _

from ._compat import term_len
from .parser import _split_opt

# CliRunner sets this to pin the help width while a command runs under test.
FORCED_WIDTH: int | None = None

_SPACES = re.compile(r"([\t\n\x0b\x0c\r ]+)")


def _wrap(text: str, width: int, first: str, rest: str) -> list[str]:
    """Greedy word wrap that counts visible characters (ANSI codes are free).

    Lines break at whitespace only; a word wider than the line stays whole on
    a line of its own.
    """
    if width <= 0:
        raise ValueError(f"invalid width {width!r} (must be > 0)")

    chunks = [c for c in _SPACES.split(text) if c]
    lines: list[str] = []
    i = 0

    while i < len(chunks):
        indent = rest if lines else first
        room = width - term_len(indent)

        if lines and not chunks[i].strip():
            i += 1

        start = i
        used = 0

        while i < len(chunks) and used + (n := term_len(chunks[i])) <= room:
            used += n
            i += 1

        if i == start and i < len(chunks):
            i += 1

        end = i - 1 if i > start and not chunks[i - 1].strip() else i

        if end > start:
            lines.append(indent + "".join(chunks[start:end]))

    return lines


def wrap_text(
    text: str,
    width: int = 78,
    initial_indent: str = "",
    subsequent_indent: str = "",
    preserve_paragraphs: bool = False,
) -> str:
    """Wrap ``text`` to ``width`` visible characters.

    With ``preserve_paragraphs``, blank lines separate paragraphs, each keeps
    the indentation of its first line, and a paragraph whose first line is
    ``\\b`` is emitted line by line without rewrapping.
    """
    text = text.expandtabs()

    if not preserve_paragraphs:
        return "\n".join(_wrap(text, width, initial_indent, subsequent_indent))

    out: list[str] = []
    par: list[str] = []
    pad = ""

    def flush() -> None:
        if not par:
            return

        first, rest = initial_indent + pad, subsequent_indent + pad

        if par[0].strip() == "\b":
            lines = [(rest if n else first) + line for n, line in enumerate(par[1:])]
        else:
            lines = _wrap(" ".join(par), width, first, rest)

        out.append("\n".join(lines))
        par.clear()

    for line in text.splitlines():
        if not line:
            flush()
        elif par:
            par.append(line)
        else:
            stripped = line.lstrip()
            pad = " " * (term_len(line) - term_len(stripped))
            par.append(stripped)

    flush()
    return "\n\n".join(out)


class HelpFormatter:
    def __init__(
        self,
        indent_increment: int = 2,
        width: int | None = None,
        max_width: int | None = None,
    ) -> None:
        if width is None:
            width = FORCED_WIDTH

        if width is None:
            import shutil

            columns = shutil.get_terminal_size().columns
            width = max(min(columns, 80 if max_width is None else max_width) - 2, 50)

        self.indent_increment = indent_increment
        self.width = width
        self.current_indent = 0
        self.buffer: list[str] = []

    def write(self, string: str) -> None:
        self.buffer.append(string)

    def indent(self) -> None:
        self.current_indent += self.indent_increment

    def dedent(self) -> None:
        self.current_indent -= self.indent_increment

    def write_usage(self, prog: str, args: str = "", prefix: str | None = None) -> None:
        if prefix is None:
            prefix = _("Usage:") + " "

        head = f"{prefix:>{self.current_indent}}{prog} "

        if not args:
            self.write(head.rstrip(" ") + "\n")
            return

        width = self.width - self.current_indent
        head_len = term_len(head)

        if width >= head_len + 20:
            text = wrap_text(args, width, head, " " * head_len)
        else:
            # The program name leaves too little room: arguments go below it.
            pad = " " * (max(self.current_indent, term_len(prefix)) + 4)
            text = f"{head}\n{wrap_text(args, width, pad, pad)}"

        self.write(text + "\n")

    def write_heading(self, heading: str) -> None:
        self.write(f"{'':>{self.current_indent}}{heading}:\n")

    def write_paragraph(self) -> None:
        if self.buffer:
            self.write("\n")

    def write_text(self, text: str) -> None:
        pad = " " * self.current_indent
        self.write(wrap_text(text, self.width, pad, pad, preserve_paragraphs=True))
        self.write("\n")

    def write_dl(
        self,
        rows: cabc.Iterable[tuple[str, str]],
        col_max: int = 30,
        col_spacing: int = 2,
    ) -> None:
        rows = list(rows)

        if max(map(len, rows), default=0) != 2:
            raise TypeError("Expected two columns for definition list")

        term_width = min(max(term_len(row[0]) for row in rows if row), col_max)
        first_col = term_width + col_spacing
        pad = " " * self.current_indent
        hang = " " * first_col + pad
        text_width = max(self.width - first_col - 2, 10)

        for row in rows:
            term, text = (*row, "", "")[:2]
            self.write(pad + term)

            if not text:
                self.write("\n")
                continue

            if term_len(term) <= term_width:
                self.write(" " * (first_col - term_len(term)))
            else:
                self.write("\n" + hang)

            lines = wrap_text(text, text_width, preserve_paragraphs=True)
            self.write(f"\n{hang}".join(lines.splitlines()) + "\n")

    @contextmanager
    def section(self, name: str) -> cabc.Generator[None]:
        self.write_paragraph()
        self.write_heading(name)

        with self.indentation():
            yield

    @contextmanager
    def indentation(self) -> cabc.Generator[None]:
        self.indent()

        try:
            yield
        finally:
            self.dedent()

    def getvalue(self) -> str:
        return "".join(self.buffer)


def join_options(options: cabc.Iterable[str]) -> tuple[str, bool]:
    """Returns the names joined shortest prefix first, and whether any name
    has ``/`` as its prefix."""
    by_prefix = sorted(options, key=lambda opt: len(_split_opt(opt)[0]))
    return ", ".join(by_prefix), any(_split_opt(o)[0] == "/" for o in by_prefix)
