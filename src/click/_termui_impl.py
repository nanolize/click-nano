"""The rarely used parts of termui, imported on first use to keep
``import click`` fast.
"""

from __future__ import annotations

import collections.abc as cabc
import contextlib
import math
import os
import shlex
import sys
import time
import typing as t
from gettext import gettext as _
from io import StringIO
from pathlib import Path
from types import TracebackType

from ._compat import _default_text_stdout
from ._compat import CYGWIN
from ._compat import get_best_encoding
from ._compat import isatty
from ._compat import strip_ansi
from ._compat import term_len
from ._compat import WIN
from .exceptions import ClickException
from .utils import echo

V = t.TypeVar("V")

# The escape codes hide the cursor while the bar is drawn and show it again.
if os.name == "nt":
    BEFORE_BAR = "\r"
    AFTER_BAR = "\n"
else:
    BEFORE_BAR = "\r\033[?25l"
    AFTER_BAR = "\033[?25h\n"


class ProgressBar(t.Generic[V]):
    def __init__(
        self,
        iterable: cabc.Iterable[V] | None,
        length: int | None = None,
        fill_char: str = "#",
        empty_char: str = " ",
        bar_template: str = "%(bar)s",
        info_sep: str = "  ",
        hidden: bool = False,
        show_eta: bool = True,
        show_percent: bool | None = None,
        show_pos: bool = False,
        item_show_func: t.Callable[[V | None], str | None] | None = None,
        label: str | None = None,
        file: t.TextIO | None = None,
        color: bool | None = None,
        update_min_steps: int = 1,
        width: int = 30,
    ) -> None:
        if file is None:
            file = _default_text_stdout()

            # No standard streams at all, as under pythonw on Windows.
            if file is None:
                file = StringIO()

        if length is None:
            from operator import length_hint

            length = length_hint(iterable, -1)

            if length == -1:
                length = None

        if iterable is None:
            if length is None:
                raise TypeError("iterable or length is required")

            iterable = t.cast("cabc.Iterable[V]", range(length))

        self.fill_char = fill_char
        self.empty_char = empty_char
        self.bar_template = bar_template
        self.info_sep = info_sep
        self.hidden = hidden
        self.show_eta = show_eta
        self.show_percent = show_percent
        self.show_pos = show_pos
        self.item_show_func = item_show_func
        self.label: str = label or ""
        self.file = file
        self.color = color
        self.update_min_steps = update_min_steps
        # Steps reported by update() that make_step() has not counted yet.
        self._completed_intervals = 0
        self.width: int = width
        self.autowidth: bool = width == 0
        self.iter: cabc.Iterable[V] = iter(iterable)
        self.length = length
        self.pos: int = 0
        # Seconds per step, the last seven samples.
        self.avg: list[float] = []
        self.start: float = time.time()
        self.last_eta: float = self.start
        self.eta_known: bool = False
        self.finished: bool = False
        # Widest line drawn so far, to blank out what a shorter one leaves.
        self.max_width: int | None = None
        self.entered: bool = False
        self.current_item: V | None = None
        self._is_atty = isatty(self.file)
        self._last_line: str | None = None

    def __enter__(self) -> ProgressBar[V]:
        self.entered = True
        self.render_progress()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.render_finish()

    def __iter__(self) -> cabc.Iterator[V]:
        if not self.entered:
            raise RuntimeError("You need to use progress bars in a with block.")

        self.render_progress()
        return self.generator()

    def __next__(self) -> V:
        # A fresh generator each time is fine: all state is on self.iter.
        return next(iter(self))

    def render_finish(self) -> None:
        # Steps below update_min_steps are still pending when the bar ends.
        if self._completed_intervals:
            self.make_step(self._completed_intervals)
            self._completed_intervals = 0
            self.render_progress()

        if not self.hidden and self._is_atty:
            self.file.write(AFTER_BAR)
            self.file.flush()

    @property
    def pct(self) -> float:
        if self.finished:
            return 1.0

        return min(self.pos / (float(self.length or 1) or 1), 1.0)

    @property
    def time_per_iteration(self) -> float:
        return sum(self.avg) / float(len(self.avg)) if self.avg else 0.0

    @property
    def eta(self) -> float:
        if self.length is None or self.finished:
            return 0.0

        return self.time_per_iteration * (self.length - self.pos)

    def format_eta(self) -> str:
        if not self.eta_known:
            return ""

        minutes, seconds = divmod(int(self.eta), 60)
        hours, minutes = divmod(minutes, 60)
        days, hours = divmod(hours, 24)
        clock = f"{hours:02}:{minutes:02}:{seconds:02}"
        return f"{days}{_('d')} {clock}" if days > 0 else clock

    def format_pos(self) -> str:
        if self.length is None:
            return str(self.pos)

        return f"{self.pos}/{self.length}"

    def format_pct(self) -> str:
        return f"{int(self.pct * 100): 4}%"[1:]

    def format_bar(self) -> str:
        if self.length is not None:
            done = int(self.pct * self.width)
            return self.fill_char * done + self.empty_char * (self.width - done)

        if self.finished:
            return self.fill_char * self.width

        # Unknown length: one mark swings back and forth.
        cells = list(self.empty_char * (self.width or 1))
        pace = self.time_per_iteration

        if pace != 0:
            swing = math.cos(self.pos * pace) / 2.0 + 0.5
            cells[int(swing * self.width)] = self.fill_char

        return "".join(cells)

    def format_progress_line(self) -> str:
        show_percent = self.show_percent

        if show_percent is None and self.length is not None:
            show_percent = not self.show_pos

        info = []

        if self.show_pos:
            info.append(self.format_pos())

        if show_percent:
            info.append(self.format_pct())

        if self.show_eta and self.eta_known and not self.finished:
            info.append(self.format_eta())

        if self.item_show_func is not None:
            item_info = self.item_show_func(self.current_item)

            if item_info is not None:
                info.append(item_info)

        fields = {
            "label": self.label,
            "bar": self.format_bar(),
            "info": self.info_sep.join(info),
        }
        return (self.bar_template % fields).rstrip()

    def render_progress(self) -> None:
        if self.hidden:
            return

        if not self._is_atty:
            # Off a terminal the label is all that is shown, once.
            if self._last_line != self.label:
                self._last_line = self.label
                echo(self.label, file=self.file, color=self.color)

            return

        out = ""

        if self.autowidth:
            import shutil

            # The terminal may have been resized since the last line.
            old_width = self.width
            self.width = 0
            taken = term_len(self.format_progress_line())
            self.width = max(0, shutil.get_terminal_size().columns - taken)

            if self.width < old_width and self.max_width is not None:
                out = BEFORE_BAR + " " * self.max_width
                self.max_width = self.width

        clear_width = self.width if self.max_width is None else self.max_width
        line = self.format_progress_line()
        line_len = term_len(line)

        if self.max_width is None or self.max_width < line_len:
            self.max_width = line_len

        out += BEFORE_BAR + line + " " * (clear_width - line_len)

        if out != self._last_line:
            self._last_line = out
            echo(out, file=self.file, color=self.color, nl=False)
            self.file.flush()

    def make_step(self, n_steps: int) -> None:
        self.pos += n_steps

        if self.length is not None and self.pos >= self.length:
            self.finished = True

        # The estimate is sampled at most once a second.
        if time.time() - self.last_eta < 1.0:
            return

        self.last_eta = time.time()
        elapsed = time.time() - self.start
        self.avg = [*self.avg[-6:], elapsed / self.pos if self.pos else elapsed]
        self.eta_known = self.length is not None

    def update(self, n_steps: int, current_item: V | None = None) -> None:
        """Advances the bar; it is redrawn once ``update_min_steps`` steps
        have come together."""
        if current_item is not None:
            self.current_item = current_item

        self._completed_intervals += n_steps

        if self._completed_intervals >= self.update_min_steps:
            self.make_step(self._completed_intervals)
            self.render_progress()
            self._completed_intervals = 0

    def finish(self) -> None:
        self.eta_known = False
        self.current_item = None
        self.finished = True

    def generator(self) -> cabc.Iterator[V]:
        """Yields the items and advances the bar after each one is processed.

        ``__next__`` makes a new generator per call, so this must keep no
        state of its own.
        """
        if not self.entered:
            raise RuntimeError("You need to use progress bars in a with block.")

        if not self._is_atty:
            yield from self.iter
            return

        for item in self.iter:
            self.current_item = item

            # Shows the item before it is processed, not after.
            if self._completed_intervals == 0:
                self.render_progress()

            yield item
            self.update(1)

        self.finish()
        self.render_progress()


class _PagerWriter:
    """Strips ANSI codes on the way to a pager stream when colors are off.

    The pager strategy owns the stream, so ``close`` only flushes. echo sees
    the ``color`` attribute and leaves the stripping to this class.
    """

    def __init__(self, stream: t.TextIO, color: bool) -> None:
        self._stream = stream
        self.color = color

    def write(self, text: str) -> int:
        return self._stream.write(text if self.color else strip_ansi(text))

    def writelines(self, lines: cabc.Iterable[str]) -> None:
        for line in lines:
            self.write(line)

    def flush(self) -> None:
        self._stream.flush()

    close = flush

    def __getattr__(self, name: str) -> t.Any:
        return getattr(self._stream, name)


def _resolve_pager_command(cmd_parts: list[str]) -> tuple[Path, list[str]] | None:
    """The pager's absolute path and its parameters, or None when the
    command is empty or not on the search path."""
    import shutil

    found = shutil.which(cmd_parts[0]) if cmd_parts else None

    if not found:
        return None

    # absolute(), not resolve(): busybox tells from the link's name what to be.
    return Path(found).absolute(), cmd_parts[1:]


def _pager_contextmanager(
    color: bool | None = None,
) -> t.ContextManager[tuple[t.TextIO, bool | None]]:
    stdout = _default_text_stdout()

    # No standard streams at all, as under pythonw on Windows.
    if stdout is None:
        stdout = StringIO()

    if not isatty(sys.stdin) or not isatty(stdout):
        return _nullpager(stdout, color)

    # POSIX splitting drops the quotes around a quoted Windows path.
    cmd_parts = shlex.split(os.environ.get("PAGER", ""))
    # Piping to `more` on Windows adds \r\n, so a file is used there.
    use_tempfile = WIN

    if not cmd_parts:
        if os.environ.get("TERM") in ("dumb", "emacs"):
            return _nullpager(stdout, color)

        use_tempfile = WIN or sys.platform.startswith("os2")
        cmd_parts = ["more"] if use_tempfile else ["less"]

    resolved = _resolve_pager_command(cmd_parts)

    if resolved is None:
        return _nullpager(stdout, color)

    strategy = _tempfilepager if use_tempfile else _pipepager
    return strategy(*resolved, color)


@contextlib.contextmanager
def get_pager_file(color: bool | None = None) -> t.Generator[t.TextIO, None, None]:
    with _pager_contextmanager(color=color) as (stream, color):
        # A strategy without an opinion on colors (None) means no colors.
        writer = _PagerWriter(stream, color=bool(color))

        try:
            yield t.cast(t.TextIO, writer)
        finally:
            writer.flush()


def _less_uses_raw_mode(less_env: str, cmd_params: list[str]) -> bool:
    """Whether ``LESS`` or the command line asks less for raw control
    characters: ``r`` or ``R`` in a short option cluster, or
    ``--raw-control-chars``."""
    try:
        tokens = shlex.split(less_env)
    except ValueError:
        # Unbalanced quotes.
        tokens = less_env.split()

    for token in tokens + cmd_params:
        if token.startswith("--"):
            if token.casefold() == "--raw-control-chars":
                return True
        elif token.startswith("-") and "r" in token[1:].casefold():
            return True

    return False


@contextlib.contextmanager
def _pipepager(
    cmd_path: Path, cmd_params: list[str], color: bool | None = None
) -> t.Iterator[tuple[t.TextIO, bool | None]]:
    """Feeds the text to the pager's standard input."""
    import subprocess

    env = dict(os.environ)
    # Unreachable on Windows today, where every pager gets a temporary file.
    cmd_name = cmd_path.stem.casefold() if WIN else cmd_path.stem

    # less shows colors only in raw mode: ask for it unless the user has
    # configured less in some way.
    if color is None and cmd_name == "less":
        less_env = os.environ.get("LESS", "")

        if _less_uses_raw_mode(less_env, cmd_params):
            color = True
        elif not less_env and not cmd_params:
            env["LESS"] = "-R"
            color = True

    c = subprocess.Popen(
        [str(cmd_path)] + cmd_params,
        shell=False,
        stdin=subprocess.PIPE,
        env=env,
        errors="replace",
        text=True,
    )
    stdin = t.cast(t.TextIO, c.stdin)

    try:
        yield stdin, color
    except BrokenPipeError:
        # The pager was quit before it had read everything.
        pass
    except Exception:
        # Without this the pager would stay on screen over the error.
        c.terminate()
        raise
    finally:
        with contextlib.suppress(BrokenPipeError):
            stdin.close()

        # less handles ^C itself, so keep waiting until it really exits.
        while True:
            try:
                c.wait()
                break
            except KeyboardInterrupt:
                pass


@contextlib.contextmanager
def _tempfilepager(
    cmd_path: Path, cmd_params: list[str], color: bool | None = None
) -> t.Iterator[tuple[t.TextIO, bool | None]]:
    """Writes the text to a temporary file and runs the pager on it."""
    import subprocess
    import tempfile

    # delete=False: Windows lets no other process open a file we hold open.
    f = tempfile.NamedTemporaryFile(
        mode="w",
        encoding=get_best_encoding(sys.stdout),
        errors="replace",
        delete=False,
    )

    try:
        yield t.cast(t.TextIO, f), color
        f.close()
        subprocess.call([str(cmd_path), *cmd_params, f.name])
    finally:
        f.close()
        os.unlink(f.name)


@contextlib.contextmanager
def _nullpager(
    stream: t.TextIO, color: bool | None = None
) -> t.Iterator[tuple[t.TextIO, bool | None]]:
    yield stream, color


class Editor:
    def __init__(
        self,
        editor: str | None = None,
        env: cabc.Mapping[str, str] | None = None,
        require_save: bool = True,
        extension: str = ".txt",
    ) -> None:
        self.editor = editor
        self.env = env
        self.require_save = require_save
        self.extension = extension

    def get_editor(self) -> str:
        if self.editor is not None:
            return self.editor

        configured = os.environ.get("VISUAL") or os.environ.get("EDITOR")

        if configured:
            return configured

        if WIN:
            return "notepad"

        from shutil import which

        return next(filter(which, ("sensible-editor", "vim", "nano")), "vi")

    def edit_files(self, filenames: cabc.Iterable[str | os.PathLike[str]]) -> None:
        import subprocess

        editor = self.get_editor()
        environ = {**os.environ, **self.env} if self.env else None

        try:
            exit_code = subprocess.Popen(
                args=shlex.split(editor) + list(filenames), env=environ
            ).wait()
        except OSError as e:
            raise ClickException(
                _("{editor}: Editing failed: {e}").format(editor=editor, e=e)
            ) from e

        if exit_code != 0:
            raise ClickException(_("{editor}: Editing failed").format(editor=editor))

    @t.overload
    def edit(self, text: bytes | bytearray) -> bytes | None: ...

    @t.overload
    def edit(self, text: str | None) -> str | None: ...

    def edit(self, text: str | bytes | bytearray | None) -> str | bytes | None:
        import tempfile

        binary = isinstance(text, (bytes, bytearray))

        if text is None:
            data: bytes | bytearray = b""
        elif binary:
            data = text
        else:
            if text and not text.endswith("\n"):
                text += "\n"

            if WIN:
                data = text.replace("\n", "\r\n").encode("utf-8-sig")
            else:
                data = text.encode("utf-8")

        fd, name = tempfile.mkstemp(prefix="editor-", suffix=self.extension)

        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)

            # Backdated by two seconds, so that a save is noticed on file
            # systems with coarse timestamps even when the editor is quick.
            os.utime(name, (os.path.getatime(name), os.path.getmtime(name) - 2))
            before = os.path.getmtime(name)
            self.edit_files((name,))

            if self.require_save and os.path.getmtime(name) == before:
                return None

            edited = Path(name).read_bytes()
        finally:
            os.unlink(name)

        return edited if binary else edited.decode("utf-8-sig").replace("\r\n", "\n")


def _unquote_file(url: str) -> str:
    from urllib.parse import unquote

    return unquote(url[7:]) if url.startswith("file://") else url


def open_url(url: str, wait: bool = False, locate: bool = False) -> int:
    import subprocess

    if sys.platform == "darwin":
        args = ["open"]

        if wait:
            args.append("-W")

        if locate:
            args.append("-R")

        args.append(_unquote_file(url))

        with open("/dev/null", "w") as null:
            return subprocess.Popen(args, stderr=null).wait()

    if WIN:
        try:
            if locate:
                return subprocess.call(["explorer", "/select,", _unquote_file(url)])

            os.startfile(url)  # type: ignore[attr-defined]
            return 0
        except OSError:
            return 127

    if CYGWIN:
        if locate:
            args = ["cygstart", os.path.dirname(_unquote_file(url))]
        elif wait:
            args = ["cygstart", "-w", url]
        else:
            args = ["cygstart", url]

        try:
            return subprocess.call(args)
        except OSError:
            return 127

    url = _unquote_file(url)

    if locate:
        url = os.path.dirname(url) or "."

    try:
        c = subprocess.Popen(["xdg-open", url])
        return c.wait() if wait else 0
    except OSError:
        if url.startswith(("http://", "https://")) and not locate and not wait:
            import webbrowser

            webbrowser.open(url)
            return 0

        return 1


def _translate_ch_to_exc(ch: str) -> None:
    if ch == "\x03":
        raise KeyboardInterrupt()

    # End of input is Ctrl+Z on Windows and Ctrl+D elsewhere.
    if ch == ("\x1a" if WIN else "\x04"):
        raise EOFError()


if sys.platform == "win32":
    import msvcrt

    @contextlib.contextmanager
    def raw_terminal() -> cabc.Iterator[int]:
        yield -1

    def getchar(echo: bool) -> str:
        # The wide functions, because getch is limited to the code page and
        # since Windows 10 1803 returns a spurious \x00 after each key.
        read = t.cast(
            "t.Callable[[], str]", msvcrt.getwche if echo else msvcrt.getwch
        )
        rv = read()

        # \x00 or \xe0 announce a special key, whose code follows. \xe0 is
        # also the letter "à", which therefore waits for one more key.
        if rv in ("\x00", "\xe0"):
            rv += read()

        _translate_ch_to_exc(rv)
        return rv

else:
    import termios
    import tty

    @contextlib.contextmanager
    def raw_terminal() -> cabc.Iterator[int]:
        f = None if isatty(sys.stdin) else open("/dev/tty")
        fd = sys.stdin.fileno() if f is None else f.fileno()

        try:
            old_settings = termios.tcgetattr(fd)

            try:
                tty.setraw(fd)
                yield fd
            finally:
                termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)
                sys.stdout.flush()

                if f is not None:
                    f.close()
        except termios.error:
            pass

    def getchar(echo: bool) -> str:
        with raw_terminal() as fd:
            ch = os.read(fd, 32).decode(get_best_encoding(sys.stdin), "replace")

            if echo and isatty(sys.stdout):
                sys.stdout.write(ch)

            _translate_ch_to_exc(ch)
            return ch
