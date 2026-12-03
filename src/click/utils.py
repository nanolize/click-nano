from __future__ import annotations

import collections.abc as cabc
import os
import re
import sys
import typing as t
from functools import update_wrapper
from gettext import gettext as _
from types import ModuleType
from types import TracebackType

from ._compat import _default_text_stderr
from ._compat import _default_text_stdout
from ._compat import _find_binary_writer
from ._compat import binary_streams
from ._compat import open_stream
from ._compat import should_strip_ansi
from ._compat import strip_ansi
from ._compat import text_streams
from ._compat import WIN
from .globals import resolve_color_default

P = t.ParamSpec("P")
R = t.TypeVar("R")


def _posixify(name: str) -> str:
    return "-".join(name.split()).lower()


def _safecall(func: t.Callable[P, R]) -> t.Callable[P, R | None]:
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R | None:
        try:
            return func(*args, **kwargs)
        except Exception:
            return None

    return update_wrapper(wrapper, func)


def make_str(value: t.Any) -> str:
    if not isinstance(value, bytes):
        return str(value)
    try:
        return value.decode(sys.getfilesystemencoding())
    except UnicodeError:
        return value.decode("utf-8", "replace")


def _make_default_short_help(help: str, max_length: int = 45) -> str:
    words = help.partition("\n\n")[0].split()

    # A leading "\b" marks a paragraph that is not rewrapped.
    if words[:1] == ["\b"]:
        del words[0]

    # Cut after the first sentence. A period before a lower case word belongs
    # to an abbreviation such as "vs." and does not end it.
    for end, word in enumerate(words, 1):
        if word.endswith(".") and (end == len(words) or not words[end][0].islower()):
            del words[end:]
            break

    text = " ".join(words)

    if len(text) <= max_length:
        return text

    # textwrap.shorten rejects a width its placeholder does not fit in.
    if max_length < 3:
        return "..."

    import textwrap

    return textwrap.shorten(text, max_length, placeholder="...", break_on_hyphens=False)


class _LazyFile:
    """Opens the file on first use. A file for reading is opened once at
    creation as well, to report a missing or unreadable file early.
    """

    name: str
    mode: str
    encoding: str | None
    errors: str | None
    atomic: bool
    _f: t.IO[t.Any] | None
    should_close: bool

    def __init__(
        self,
        filename: str | os.PathLike[str],
        mode: str = "r",
        encoding: str | None = None,
        errors: str | None = "strict",
        atomic: bool = False,
    ) -> None:
        self.name = os.fspath(filename)
        self.mode = mode
        self.encoding = encoding
        self.errors = errors
        self.atomic = atomic
        self._f = None
        self.should_close = True

        if self.name == "-":
            self._f, self.should_close = open_stream(filename, mode, encoding, errors)
        elif "r" in mode:
            open(filename, mode).close()

    def __getattr__(self, name: str) -> t.Any:
        return getattr(self.open(), name)

    def __repr__(self) -> str:
        if self._f is None:
            return f"<unopened file '{format_filename(self.name)}' {self.mode}>"
        return repr(self._f)

    def open(self) -> t.IO[t.Any]:
        if self._f is None:
            try:
                self._f, self.should_close = open_stream(
                    self.name, self.mode, self.encoding, self.errors, atomic=self.atomic
                )
            except OSError as e:
                from .exceptions import FileError

                raise FileError(self.name, hint=e.strerror) from e

        return self._f

    def close(self) -> None:
        if self._f is not None:
            self._f.close()

    def close_intelligently(self) -> None:
        if self.should_close:
            self.close()

    def __enter__(self) -> _LazyFile:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close_intelligently()

    def __iter__(self) -> cabc.Iterator[t.AnyStr]:
        return iter(self.open())


class _KeepOpenFile:
    _file: t.IO[t.Any]

    def __init__(self, file: t.IO[t.Any]) -> None:
        self._file = file

    def __getattr__(self, name: str) -> t.Any:
        return getattr(self._file, name)

    def __enter__(self) -> _KeepOpenFile:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        pass

    def __repr__(self) -> str:
        return repr(self._file)

    def __iter__(self) -> cabc.Iterator[t.AnyStr]:
        return iter(self._file)


def echo(
    message: object = None,
    file: t.IO[t.Any] | None = None,
    nl: bool = True,
    err: bool = False,
    color: bool | None = None,
) -> None:
    if file is None:
        file = _default_text_stderr() if err else _default_text_stdout()

        # No standard streams are attached, as with pythonw on Windows.
        if file is None:
            return

    out: str | bytes | bytearray
    if message is None:
        out = ""
    elif isinstance(message, (str, bytes, bytearray)):
        out = message
    else:
        out = str(message)

    if nl:
        out += "\n" if isinstance(out, str) else b"\n"

    if not out:
        file.flush()
        return

    if isinstance(out, str):
        if should_strip_ansi(file, resolve_color_default(color)):
            out = strip_ansi(out)
    else:
        # Bytes go to the binary stream below the file, where there is one.
        binary_file = _find_binary_writer(file)

        if binary_file is not None:
            file.flush()
            binary_file.write(out)
            binary_file.flush()
            return

    file.write(out)  # type: ignore
    file.flush()


def _std_stream_opener(
    openers: cabc.Mapping[str, t.Callable[..., t.Any]], name: str
) -> t.Callable[..., t.Any]:
    opener = openers.get(name)
    if opener is None:
        raise TypeError(_("Unknown standard stream '{name}'").format(name=name))
    return opener


def _get_binary_stream(name: t.Literal["stdin", "stdout", "stderr"]) -> t.BinaryIO:
    return _std_stream_opener(binary_streams, name)()


def _get_text_stream(
    name: t.Literal["stdin", "stdout", "stderr"],
    encoding: str | None = None,
    errors: str | None = "strict",
) -> t.TextIO:
    return _std_stream_opener(text_streams, name)(encoding, errors)


def open_file(
    filename: str | os.PathLike[str],
    mode: str = "r",
    encoding: str | None = None,
    errors: str | None = "strict",
    lazy: bool = False,
    atomic: bool = False,
) -> t.IO[t.Any]:
    if lazy:
        return t.cast(
            "t.IO[t.Any]", _LazyFile(filename, mode, encoding, errors, atomic=atomic)
        )

    f, should_close = open_stream(filename, mode, encoding, errors, atomic=atomic)

    # A standard stream survives the ``with`` block it is used in.
    if not should_close:
        f = t.cast("t.IO[t.Any]", _KeepOpenFile(f))

    return f


def format_filename(
    filename: str | bytes | os.PathLike[str] | os.PathLike[bytes],
    shorten: bool = False,
) -> str:
    name = os.path.basename(filename) if shorten else os.fspath(filename)

    if isinstance(name, bytes):
        return name.decode(sys.getfilesystemencoding(), "replace")

    # Surrogate escapes cannot be printed, show replacement characters.
    return name.encode("utf-8", "surrogateescape").decode("utf-8", "replace")


def get_app_dir(app_name: str, roaming: bool = True, force_posix: bool = False) -> str:
    if WIN:
        folder = os.environ.get("APPDATA" if roaming else "LOCALAPPDATA")
        if folder is None:
            folder = os.path.expanduser("~")
        return os.path.join(folder, app_name)

    if force_posix:
        return os.path.join(os.path.expanduser(f"~/.{_posixify(app_name)}"))

    if sys.platform == "darwin":
        return os.path.join(
            os.path.expanduser("~/Library/Application Support"), app_name
        )

    return os.path.join(
        os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")),
        _posixify(app_name),
    )


class _PacifyFlushWrapper:
    """Ignores a broken pipe when the wrapped stream is flushed, as happens
    when the interpreter flushes the standard streams at shutdown.
    """

    wrapped: t.IO[t.Any]

    def __init__(self, wrapped: t.IO[t.Any]) -> None:
        self.wrapped = wrapped

    def flush(self) -> None:
        try:
            self.wrapped.flush()
        except OSError as e:
            import errno

            if e.errno != errno.EPIPE:
                raise

    def __getattr__(self, attr: str) -> t.Any:
        return getattr(self.wrapped, attr)


def _detect_program_name(
    path: str | None = None, _main: ModuleType | None = None
) -> str:
    if _main is None:
        _main = sys.modules["__main__"]

    if not path:
        path = sys.argv[0]

    # __package__ is None or "" when a file was executed ("python app.py",
    # an entry point, a zipapp) and names the package for "python -m".
    package = getattr(_main, "__package__", None)

    if package in {None, ""} or (
        os.name == "nt"
        and _main.__package__ == ""
        and not os.path.exists(path)
        and os.path.exists(f"{path}.exe")
    ):
        return os.path.basename(path)

    py_module = t.cast(str, package)
    name = os.path.splitext(os.path.basename(path))[0]

    # A submodule like "example.cli", not the package's __main__.
    if name != "__main__":
        py_module = f"{py_module}.{name}"

    return f"python -m {py_module.lstrip('.')}"


def _expand_args(
    args: cabc.Iterable[str],
    *,
    user: bool = True,
    env: bool = True,
    glob_recursive: bool = True,
) -> list[str]:
    from glob import glob

    out = []

    for arg in args:
        if user:
            arg = os.path.expanduser(arg)

        if env:
            arg = os.path.expandvars(arg)

        try:
            matches = glob(arg, recursive=glob_recursive)
        except re.error:
            matches = []

        out.extend(matches or [arg])

    return out


def __getattr__(name: str) -> object:
    import warnings

    if name in {
        "LazyFile",
        "KeepOpenFile",
        "make_default_short_help",
        "PacifyFlushWrapper",
        "safecall",
        "get_text_stream",
        "get_binary_stream",
    }:
        warnings.warn(
            f"'click.utils.{name}' is deprecated and will be removed in Click 9.0.",
            DeprecationWarning,
            stacklevel=2,
        )
        return globals()[f"_{name}"]

    raise AttributeError(name)
