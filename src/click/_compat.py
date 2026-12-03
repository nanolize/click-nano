from __future__ import annotations

import codecs
import collections.abc as cabc
import io
import os
import re
import sys
import typing as t
from types import TracebackType
from weakref import WeakKeyDictionary

CYGWIN = sys.platform.startswith("cygwin")
WIN = sys.platform.startswith("win")
# Any CSI escape sequence (ECMA-48): parameter bytes, intermediate bytes, final byte.
_ansi_re = re.compile(r"\033\[[0-?]*[ -/]*[@-~]")


def _make_text_stream(
    stream: t.BinaryIO,
    encoding: str | None,
    errors: str | None,
    force_readable: bool = False,
    force_writable: bool = False,
) -> t.TextIO:
    return _NonClosingTextIOWrapper(
        stream,
        get_best_encoding(stream) if encoding is None else encoding,
        "replace" if errors is None else errors,
        line_buffering=True,
        force_readable=force_readable,
        force_writable=force_writable,
    )


def is_ascii_encoding(encoding: str) -> bool:
    try:
        return codecs.lookup(encoding).name == "ascii"
    except LookupError:
        return False


def get_best_encoding(stream: t.IO[t.Any]) -> str:
    encoding = getattr(stream, "encoding", None) or sys.getdefaultencoding()
    return "utf-8" if is_ascii_encoding(encoding) else encoding


class _NonClosingTextIOWrapper(io.TextIOWrapper):
    def __init__(
        self,
        stream: t.BinaryIO,
        encoding: str | None,
        errors: str | None,
        force_readable: bool = False,
        force_writable: bool = False,
        **extra: t.Any,
    ) -> None:
        self._stream = t.cast(
            t.BinaryIO, _FixupStream(stream, force_readable, force_writable)
        )
        super().__init__(self._stream, encoding, errors, **extra)

    def __del__(self) -> None:
        # Detach so that collecting the wrapper leaves the wrapped stream open.
        try:
            self.detach()
        except Exception:
            pass

    def isatty(self) -> bool:
        return self._stream.isatty()


class _FixupStream:
    """Gives a raw stream the methods ``io.TextIOWrapper`` requires of its buffer."""

    def __init__(
        self,
        stream: t.BinaryIO,
        force_readable: bool = False,
        force_writable: bool = False,
    ):
        self._stream = stream
        self._force_readable = force_readable
        self._force_writable = force_writable

    def __getattr__(self, name: str) -> t.Any:
        return getattr(self._stream, name)

    def read1(self, size: int) -> bytes:
        read = getattr(self._stream, "read1", None) or self._stream.read
        return t.cast(bytes, read(size))

    def _supports(self, name: str, probe: t.Callable[[], t.Any]) -> bool:
        check = getattr(self._stream, name, None)
        if check is not None:
            return t.cast(bool, check())
        try:
            probe()
        except Exception:
            return False
        return True

    def readable(self) -> bool:
        return self._force_readable or self._supports(
            "readable", lambda: self._stream.read(0)
        )

    def writable(self) -> bool:
        return self._force_writable or self._supports(
            "writable", lambda: self._stream.write(b"")
        )

    def seekable(self) -> bool:
        return self._supports(
            "seekable", lambda: self._stream.seek(self._stream.tell())
        )


# ``default`` answers for a stream that cannot be probed, such as a closed one.
def _is_binary_reader(stream: t.IO[t.Any], default: bool = False) -> bool:
    try:
        return isinstance(stream.read(0), bytes)
    except Exception:
        return default


def _is_binary_writer(stream: t.IO[t.Any], default: bool = False) -> bool:
    try:
        stream.write(b"")
        return True
    except Exception:
        pass
    try:
        stream.write("")
        return False
    except Exception:
        return default


def _find_binary(
    stream: t.IO[t.Any], is_binary: t.Callable[[t.IO[t.Any], bool], bool]
) -> t.BinaryIO | None:
    # The stream may already be binary, for example after detaching.
    if is_binary(stream, False):
        return t.cast(t.BinaryIO, stream)

    buffer = getattr(stream, "buffer", None)
    if buffer is not None and is_binary(buffer, True):
        return t.cast(t.BinaryIO, buffer)
    return None


def _find_binary_reader(stream: t.IO[t.Any]) -> t.BinaryIO | None:
    return _find_binary(stream, _is_binary_reader)


def _find_binary_writer(stream: t.IO[t.Any]) -> t.BinaryIO | None:
    return _find_binary(stream, _is_binary_writer)


def _stream_is_misconfigured(stream: t.TextIO) -> bool:
    # A stream without an encoding is taken to be ASCII.
    return is_ascii_encoding(getattr(stream, "encoding", None) or "ascii")


def _is_compat_stream_attr(stream: t.TextIO, attr: str, value: str | None) -> bool:
    actual = getattr(stream, attr, None)
    return actual == value or (value is None and actual is not None)


def _is_compatible_text_stream(
    stream: t.TextIO, encoding: str | None, errors: str | None
) -> bool:
    return _is_compat_stream_attr(
        stream, "encoding", encoding
    ) and _is_compat_stream_attr(stream, "errors", errors)


def _force_correct_text_stream(
    text_stream: t.IO[t.Any],
    encoding: str | None,
    errors: str | None,
    is_binary: t.Callable[[t.IO[t.Any], bool], bool],
    find_binary: t.Callable[[t.IO[t.Any]], t.BinaryIO | None],
    force_readable: bool = False,
    force_writable: bool = False,
) -> t.TextIO:
    binary: t.BinaryIO | None

    if is_binary(text_stream, False):
        binary = t.cast(t.BinaryIO, text_stream)
    else:
        text = t.cast(t.TextIO, text_stream)
        usable = _is_compatible_text_stream(text, encoding, errors) and not (
            encoding is None and _stream_is_misconfigured(text)
        )
        binary = None if usable else find_binary(text)

        # Without an underlying binary stream, mojibake beats an exception.
        if binary is None:
            return text

    return _make_text_stream(
        binary,
        encoding,
        errors,
        force_readable=force_readable,
        force_writable=force_writable,
    )


def _force_correct_text_reader(
    text_reader: t.IO[t.Any],
    encoding: str | None,
    errors: str | None,
    force_readable: bool = False,
) -> t.TextIO:
    return _force_correct_text_stream(
        text_reader,
        encoding,
        errors,
        _is_binary_reader,
        _find_binary_reader,
        force_readable=force_readable,
    )


def _force_correct_text_writer(
    text_writer: t.IO[t.Any],
    encoding: str | None,
    errors: str | None,
    force_writable: bool = False,
) -> t.TextIO:
    return _force_correct_text_stream(
        text_writer,
        encoding,
        errors,
        _is_binary_writer,
        _find_binary_writer,
        force_writable=force_writable,
    )


def _binary_std(
    name: str, find: t.Callable[[t.IO[t.Any]], t.BinaryIO | None]
) -> t.BinaryIO:
    stream = find(getattr(sys, name))
    if stream is None:
        raise RuntimeError(
            f"Was not able to determine binary stream for sys.{name}."
        )
    return stream


def get_binary_stdin() -> t.BinaryIO:
    return _binary_std("stdin", _find_binary_reader)


def get_binary_stdout() -> t.BinaryIO:
    return _binary_std("stdout", _find_binary_writer)


def get_binary_stderr() -> t.BinaryIO:
    return _binary_std("stderr", _find_binary_writer)


def get_text_stdin(encoding: str | None = None, errors: str | None = None) -> t.TextIO:
    console = _get_windows_console_stream(sys.stdin, encoding, errors)
    if console is not None:
        return console
    return _force_correct_text_reader(sys.stdin, encoding, errors, force_readable=True)


def _text_std_writer(
    stream: t.TextIO, encoding: str | None, errors: str | None
) -> t.TextIO:
    console = _get_windows_console_stream(stream, encoding, errors)
    if console is not None:
        return console
    return _force_correct_text_writer(stream, encoding, errors, force_writable=True)


def get_text_stdout(encoding: str | None = None, errors: str | None = None) -> t.TextIO:
    return _text_std_writer(sys.stdout, encoding, errors)


def get_text_stderr(encoding: str | None = None, errors: str | None = None) -> t.TextIO:
    return _text_std_writer(sys.stderr, encoding, errors)


def _wrap_io_open(
    file: str | os.PathLike[str] | int,
    mode: str,
    encoding: str | None,
    errors: str | None,
) -> t.IO[t.Any]:
    if "b" in mode:
        return open(file, mode)
    return open(file, mode, encoding=encoding, errors=errors)


def open_stream(
    filename: str | os.PathLike[str],
    mode: str = "r",
    encoding: str | None = None,
    errors: str | None = "strict",
    atomic: bool = False,
) -> tuple[t.IO[t.Any], bool]:
    """Returns the opened file and whether the caller should close it:
    ``"-"`` gives a standard stream, which stays open.
    """
    binary = "b" in mode
    filename = os.fspath(filename)

    if os.fsdecode(filename) == "-":
        writing = any(m in mode for m in "wax")
        if binary:
            return (get_binary_stdout if writing else get_binary_stdin)(), False
        text_std = get_text_stdout if writing else get_text_stdin
        return text_std(encoding=encoding, errors=errors), False

    if not atomic:
        return _wrap_io_open(filename, mode, encoding, errors), True

    if "a" in mode:
        raise ValueError(
            "Appending to an existing file is not supported, because that"
            " would involve an expensive `copy`-operation to a temporary"
            " file. Open the file in normal `w`-mode and copy explicitly"
            " if that's what you're after."
        )
    if "x" in mode:
        raise ValueError("Use the `overwrite`-parameter instead.")
    if "w" not in mode:
        raise ValueError("Atomic writes only make sense with `w`-mode.")

    # Write to a temporary file in the target's folder, which replaces the
    # target when the file is closed.
    import errno
    import random

    try:
        perm: int | None = os.stat(filename).st_mode
    except OSError:
        perm = None

    flags = os.O_RDWR | os.O_CREAT | os.O_EXCL
    if binary:
        flags |= getattr(os, "O_BINARY", 0)

    folder = os.path.dirname(filename)
    while True:
        tmp_filename = os.path.join(
            folder, f".__atomic-write{random.randrange(1 << 32):08x}"
        )
        try:
            fd = os.open(tmp_filename, flags, 0o666 if perm is None else perm)
            break
        except OSError as e:
            name_taken = e.errno == errno.EEXIST or (
                os.name == "nt"
                and e.errno == errno.EACCES
                and os.path.isdir(e.filename)
                and os.access(e.filename, os.W_OK)
            )
            if not name_taken:
                raise

    if perm is not None:
        # os.open applies the umask to the mode it is given.
        os.chmod(tmp_filename, perm)

    f = _wrap_io_open(fd, mode, encoding, errors)
    atomic_file = _AtomicFile(f, tmp_filename, os.path.realpath(filename))
    return t.cast(t.IO[t.Any], atomic_file), True


class _AtomicFile:
    def __init__(self, f: t.IO[t.Any], tmp_filename: str, real_filename: str) -> None:
        self._f = f
        self._tmp_filename = tmp_filename
        self._real_filename = real_filename
        self.closed = False

    @property
    def name(self) -> str:
        return self._real_filename

    def close(self, delete: bool = False) -> None:
        if not self.closed:
            self._f.close()
            os.replace(self._tmp_filename, self._real_filename)
            self.closed = True

    def __getattr__(self, name: str) -> t.Any:
        return getattr(self._f, name)

    def __enter__(self) -> _AtomicFile:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close(delete=exc_type is not None)

    def __repr__(self) -> str:
        return repr(self._f)


def strip_ansi(value: str) -> str:
    return _ansi_re.sub("", value)


def _is_jupyter_kernel_output(stream: t.IO[t.Any]) -> bool:
    while isinstance(stream, (_FixupStream, _NonClosingTextIOWrapper)):
        stream = stream._stream

    return type(stream).__module__.startswith("ipykernel.")


def should_strip_ansi(
    stream: t.IO[t.Any] | None = None, color: bool | None = None
) -> bool:
    if color is not None:
        return not color
    if stream is None:
        stream = sys.stdin
    elif hasattr(stream, "color"):
        # The pager writer of _termui_impl strips codes itself.
        return False
    return not isatty(stream) and not _is_jupyter_kernel_output(stream)


# Checking both keeps mypy from analyzing the branch on Linux.
if sys.platform.startswith("win") and WIN:
    from ._winconsole import _get_windows_console_stream

    def _get_argv_encoding() -> str:
        import locale

        return locale.getpreferredencoding()

else:

    def _get_argv_encoding() -> str:
        return getattr(sys.stdin, "encoding", None) or sys.getfilesystemencoding()

    def _get_windows_console_stream(
        f: t.TextIO, encoding: str | None, errors: str | None
    ) -> t.TextIO | None:
        return None


def term_len(x: str) -> int:
    return len(strip_ansi(x))


def isatty(stream: t.IO[t.Any]) -> bool:
    try:
        return stream.isatty()
    except Exception:
        return False


def _make_cached_stream_func(
    src_func: t.Callable[[], t.TextIO | None],
    wrapper_func: t.Callable[[], t.TextIO],
) -> t.Callable[[], t.TextIO | None]:
    """The returned function wraps the current source stream once and
    returns that wrapper until the source is replaced.
    """
    cache: cabc.MutableMapping[t.TextIO, t.TextIO] = WeakKeyDictionary()

    def func() -> t.TextIO | None:
        stream = src_func()
        if stream is None:
            return None

        # Some streams can be neither hashed nor weakly referenced.
        try:
            wrapped = cache.get(stream)
        except Exception:
            wrapped = None

        if wrapped is None:
            wrapped = wrapper_func()
            try:
                cache[stream] = wrapped
            except Exception:
                pass

        return wrapped

    return func


_default_text_stdin = _make_cached_stream_func(lambda: sys.stdin, get_text_stdin)
_default_text_stdout = _make_cached_stream_func(lambda: sys.stdout, get_text_stdout)
_default_text_stderr = _make_cached_stream_func(lambda: sys.stderr, get_text_stderr)

binary_streams: cabc.Mapping[str, t.Callable[[], t.BinaryIO]] = {
    "stdin": get_binary_stdin,
    "stdout": get_binary_stdout,
    "stderr": get_binary_stderr,
}
text_streams: cabc.Mapping[str, t.Callable[[str | None, str | None], t.TextIO]] = {
    "stdin": get_text_stdin,
    "stdout": get_text_stdout,
    "stderr": get_text_stderr,
}
