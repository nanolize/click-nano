from __future__ import annotations

import collections.abc as cabc
import contextlib
import io
import os
import pdb
import shlex
import sys
import tempfile
import typing as t
from types import TracebackType

from . import _compat
from . import formatting
from . import termui
from . import utils
from ._compat import _find_binary_reader

if t.TYPE_CHECKING:
    from _typeshed import ReadableBuffer

    from .core import Command

if sys.platform == "win32":
    CaptureMode: t.TypeAlias = t.Literal["sys"]  # pyright: ignore[reportRedeclaration]
else:
    CaptureMode: t.TypeAlias = t.Literal["sys", "fd"]  # pyright: ignore[reportRedeclaration]
ExceptionInfo: t.TypeAlias = tuple[type[BaseException], BaseException, TracebackType]

# How EchoingStdin shows the bytes that end stdin in a terminal: Ctrl+D on
# Unix and Ctrl+Z on Windows, both recognized everywhere.
_CONTROL_ECHO = {b"\x04": b"^D\n", b"\x1a": b"^Z\n"}


class EchoingStdin:
    """Copies what is read from ``input`` to ``output``, unless paused."""

    def __init__(self, input: t.BinaryIO, output: t.BinaryIO) -> None:
        self._input = input
        self._output = output
        self._paused = False

    def __getattr__(self, x: str) -> t.Any:
        return getattr(self._input, x)

    def _echo(self, rv: bytes) -> bytes:
        """Echoes ``rv`` with its control bytes in caret notation and returns
        it without them, for the reader."""
        shown = rv

        for char, caret in _CONTROL_ECHO.items():
            shown = shown.replace(char, caret)
            rv = rv.replace(char, b"")

        if not self._paused:
            self._output.write(shown)

        return rv

    def read(self, n: int = -1) -> bytes:
        return self._echo(self._input.read(n))

    def read1(self, n: int = -1) -> bytes:
        return self._echo(self._input.read1(n))  # type: ignore

    def readline(self, n: int = -1) -> bytes:
        return self._echo(self._input.readline(n))

    def __iter__(self) -> cabc.Iterator[bytes]:
        # A line of control bytes alone ends stdin and is not a line.
        return (rv for line in self._input if (rv := self._echo(line)))

    def readlines(self) -> list[bytes]:
        return [rv for line in self._input.readlines() if (rv := self._echo(line))]

    def __repr__(self) -> str:
        return repr(self._input)


@contextlib.contextmanager
def _pause_echo(stream: EchoingStdin | None) -> cabc.Generator[None]:
    if stream is None:
        yield
    else:
        stream._paused = True
        yield
        stream._paused = False


@contextlib.contextmanager
def _patched(target: object, **values: t.Any) -> cabc.Iterator[None]:
    saved = {name: getattr(target, name) for name in values}

    try:
        for name, value in values.items():
            setattr(target, name, value)

        yield
    finally:
        for name, value in saved.items():
            setattr(target, name, value)


def _update_environ(values: cabc.Mapping[str, str | None]) -> None:
    for key, value in values.items():
        if value is not None:
            os.environ[key] = value
        else:
            with contextlib.suppress(Exception):
                del os.environ[key]


class _FDCapture:
    """Points a file descriptor at a temporary file between ``start`` and
    ``stop``, which returns what was written to it. ``saved_fd`` is a
    duplicate of the original target meanwhile, and -1 otherwise.
    """

    def __init__(self, targetfd: int) -> None:
        self._targetfd = targetfd
        self.saved_fd = -1
        self._tmpfile: t.BinaryIO | None = None

    def start(self) -> None:
        self.saved_fd = os.dup(self._targetfd)
        self._tmpfile = tempfile.TemporaryFile(buffering=0)
        os.dup2(self._tmpfile.fileno(), self._targetfd)

    def stop(self) -> bytes:
        assert self._tmpfile is not None, "_FDCapture.start() was not called"
        os.dup2(self.saved_fd, self._targetfd)
        os.close(self.saved_fd)
        self.saved_fd = -1

        with self._tmpfile as tmpfile:
            self._tmpfile = None
            tmpfile.seek(0)
            return tmpfile.read()


class BytesIOCopy(io.BytesIO):
    """A ``BytesIO`` whose writes also go to ``copy_to``."""

    def __init__(self, copy_to: io.BytesIO) -> None:
        super().__init__()
        self.copy_to = copy_to

    def flush(self) -> None:
        super().flush()
        self.copy_to.flush()

    def write(self, b: ReadableBuffer) -> int:
        self.copy_to.write(b)
        return super().write(b)


class StreamMixer:
    """``stdout`` and ``stderr`` buffers whose writes are also collected, in
    the order they happen, in ``output``."""

    def __init__(self) -> None:
        self.output = io.BytesIO()
        self.stdout = BytesIOCopy(copy_to=self.output)
        self.stderr = BytesIOCopy(copy_to=self.output)


class _NamedTextIOWrapper(io.TextIOWrapper):
    """A text wrapper with a ``name`` and ``mode`` of its own that leaves
    its buffer open.

    ``fileno`` is unsupported, so that user code cannot redirect the real
    stdout through it, except in the runner's ``fd`` mode, which sets
    ``_original_fd`` to the saved descriptor.
    """

    def __init__(
        self,
        buffer: t.BinaryIO,
        name: str,
        mode: str,
        **kwargs: t.Any,
    ) -> None:
        super().__init__(buffer, **kwargs)
        self._name = name
        self._mode = mode
        self._original_fd = -1

    def close(self) -> None:
        # The buffer is someone else's; this also keeps __del__ off it.
        pass

    def fileno(self) -> int:
        if self._original_fd >= 0:
            return self._original_fd

        return super().fileno()

    @property
    def name(self) -> str:
        return self._name

    @property
    def mode(self) -> str:
        return self._mode


def make_input_stream(
    input: str | bytes | t.IO[t.Any] | None, charset: str
) -> t.BinaryIO:
    if hasattr(input, "read"):
        rv = _find_binary_reader(t.cast("t.IO[t.Any]", input))

        if rv is None:
            raise TypeError("Could not find binary reader for input stream.")

        return rv

    if input is None:
        input = b""
    elif isinstance(input, str):
        input = input.encode(charset)

    return io.BytesIO(input)


class Result:
    """What an invoked command left behind. ``output_bytes`` is stdout and
    stderr mixed as a terminal would show them; ``exc_info`` is that of
    ``exception``, also for a ``SystemExit`` with exit code 0.
    """

    def __init__(
        self,
        runner: CliRunner,
        stdout_bytes: bytes,
        stderr_bytes: bytes,
        output_bytes: bytes,
        return_value: t.Any,
        exit_code: int,
        exception: BaseException | None,
        exc_info: ExceptionInfo | None = None,
    ) -> None:
        self.runner = runner
        self.stdout_bytes = stdout_bytes
        self.stderr_bytes = stderr_bytes
        self.output_bytes = output_bytes
        self.return_value = return_value
        self.exit_code = exit_code
        self.exception = exception
        self.exc_info = exc_info

    def _text(self, data: bytes) -> str:
        return data.decode(self.runner.charset, "replace").replace("\r\n", "\n")

    @property
    def output(self) -> str:
        return self._text(self.output_bytes)

    @property
    def stdout(self) -> str:
        return self._text(self.stdout_bytes)

    @property
    def stderr(self) -> str:
        return self._text(self.stderr_bytes)

    def __repr__(self) -> str:
        exc_str = repr(self.exception) if self.exception else "okay"
        return f"<{type(self).__name__} {exc_str}>"


class CliRunner:
    """Runs commands with the standard streams, the environment and some of
    Click's internals replaced. This changes global interpreter state, so it
    is for single-threaded use only.

    ``capture="fd"`` also redirects file descriptors 1 and 2, which catches
    output of subprocesses and C code; it is not available on Windows.
    """

    def __init__(
        self,
        charset: str = "utf-8",
        env: cabc.Mapping[str, str | None] | None = None,
        echo_stdin: bool = False,
        catch_exceptions: bool = True,
        capture: CaptureMode = "sys",
    ) -> None:
        if capture not in {"sys", "fd"}:
            raise ValueError(
                f"capture={capture!r} is not valid. Choose from 'sys' or 'fd'."
            )

        if capture == "fd" and sys.platform == "win32":
            raise ValueError(
                f"capture={capture!r} is not supported on Windows. Use 'sys'."
            )

        self.charset = charset
        self.env: cabc.Mapping[str, str | None] = env or {}
        self.echo_stdin = echo_stdin
        self.catch_exceptions = catch_exceptions
        self.capture = capture

    def get_default_prog_name(self, cli: Command) -> str:
        return cli.name or "root"

    def make_env(
        self, overrides: cabc.Mapping[str, str | None] | None = None
    ) -> cabc.Mapping[str, str | None]:
        return {**self.env, **(overrides or {})}

    @contextlib.contextmanager
    def isolation(
        self,
        input: str | bytes | t.IO[t.Any] | None = None,
        env: cabc.Mapping[str, str | None] | None = None,
        color: bool = False,
    ) -> cabc.Generator[tuple[io.BytesIO, io.BytesIO, io.BytesIO]]:
        """Replaces the standard streams, the environment variables of ``env``
        (``None`` removes one), the prompt functions, color detection and the
        help width, and yields the stdout, stderr and mixed output buffers.
        """
        bytes_input = make_input_stream(input, self.charset)
        env = self.make_env(env)
        mixer = StreamMixer()
        echo_input = None

        if self.echo_stdin:
            bytes_input = echo_input = t.cast(
                "t.BinaryIO", EchoingStdin(bytes_input, mixer.stdout)
            )

        text_input = _NamedTextIOWrapper(
            bytes_input, encoding=self.charset, name="<stdin>", mode="r"
        )

        if self.echo_stdin:
            # Otherwise the wrapper reads ahead, and the echo comes too early.
            text_input._CHUNK_SIZE = 1  # type: ignore

        def read_line() -> str:
            try:
                return next(text_input).rstrip("\r\n")
            except StopIteration as e:
                raise EOFError() from e

        @_pause_echo(echo_input)  # type: ignore
        def visible_input(prompt: str | None = None) -> str:
            sys.stdout.write(prompt or "")
            val = read_line()
            sys.stdout.write(f"{val}\n")
            sys.stdout.flush()
            return val

        @_pause_echo(echo_input)  # type: ignore
        def hidden_input(prompt: str | None = None) -> str:
            sys.stdout.write(f"{prompt or ''}\n")
            sys.stdout.flush()
            return read_line()

        @_pause_echo(echo_input)  # type: ignore
        def _getchar(echo: bool) -> str:
            char = sys.stdin.read(1)

            if echo:
                sys.stdout.write(char)

            sys.stdout.flush()
            return char

        default_color = color

        def should_strip_ansi(
            stream: t.IO[t.Any] | None = None, color: bool | None = None
        ) -> bool:
            return not (default_color if color is None else color)

        old_pdb_init = pdb.Pdb.__init__

        def pdb_init(
            self: pdb.Pdb,
            completekey: str = "tab",
            stdin: t.IO[str] | None = None,
            stdout: t.IO[str] | None = None,
            **kwargs: t.Any,
        ) -> None:
            # A debugger started inside the command talks to the real
            # terminal, not to the captured streams, unless told otherwise.
            if stdin is None:
                stdin = sys.__stdin__

            if stdout is None:
                stdout = sys.__stdout__

            old_pdb_init(
                self, completekey=completekey, stdin=stdin, stdout=stdout, **kwargs
            )

        def text_output(buffer: io.BytesIO, name: str, **kwargs: t.Any) -> t.TextIO:
            return _NamedTextIOWrapper(
                buffer, encoding=self.charset, name=name, mode="w", **kwargs
            )

        patches: list[tuple[object, dict[str, t.Any]]] = [
            (
                sys,
                {
                    "stdin": text_input,
                    "stdout": text_output(mixer.stdout, "<stdout>"),
                    "stderr": text_output(
                        mixer.stderr, "<stderr>", errors="backslashreplace"
                    ),
                },
            ),
            (formatting, {"FORCED_WIDTH": 80}),
            (
                termui,
                {
                    "visible_prompt_func": visible_input,
                    "hidden_prompt_func": hidden_input,
                    "_getchar": _getchar,
                },
            ),
            (utils, {"should_strip_ansi": should_strip_ansi}),
            (_compat, {"should_strip_ansi": should_strip_ansi}),
            (pdb.Pdb, {"__init__": pdb_init}),
        ]

        with contextlib.ExitStack() as stack:
            for target, values in patches:
                stack.enter_context(_patched(target, **values))

            stack.callback(_update_environ, {key: os.environ.get(key) for key in env})
            _update_environ(env)
            yield (mixer.stdout, mixer.stderr, mixer.output)

    def invoke(
        self,
        cli: Command,
        args: str | cabc.Sequence[str] | None = None,
        input: str | bytes | t.IO[t.Any] | None = None,
        env: cabc.Mapping[str, str | None] | None = None,
        catch_exceptions: bool | None = None,
        color: bool = False,
        context_settings: cabc.Mapping[str, t.Any] | None = None,
        **extra: t.Any,
    ) -> Result:
        """Runs ``cli.main`` in :meth:`isolation` and returns a
        :class:`Result`. ``args`` given as a string is split like a shell
        command line. ``extra`` goes to ``main``, as does
        ``context_settings``, which may hold settings named like parameters
        of this method. ``catch_exceptions=None`` takes the runner's value.
        """
        if catch_exceptions is None:
            catch_exceptions = self.catch_exceptions

        captures = None

        # Before isolation replaces sys.stdout and sys.stderr.
        if self.capture == "fd":
            captures = (_FDCapture(1), _FDCapture(2))

            try:
                for capture in captures:
                    capture.start()
            except OSError:
                captures = None

        with self.isolation(input=input, env=env, color=color) as outstreams:
            if captures:
                # C-level users of fileno(), such as faulthandler, keep
                # writing to the real streams.
                sys.stdout._original_fd = captures[0].saved_fd  # type: ignore[union-attr]
                sys.stderr._original_fd = captures[1].saved_fd  # type: ignore[union-attr]

            return_value = None
            exception: BaseException | None = None
            exc_info = None
            exit_code = 0

            if isinstance(args, str):
                args = shlex.split(args)

            if "prog_name" in extra:
                prog_name = extra.pop("prog_name")
            else:
                prog_name = self.get_default_prog_name(cli)

            try:
                return_value = cli.main(
                    args=args or (),
                    prog_name=prog_name,
                    **extra,
                    **(context_settings or {}),
                )
            except SystemExit as e:
                exc_info = sys.exc_info()
                exit_code = 0 if e.code is None else e.code

                if exit_code != 0:
                    exception = e

                if not isinstance(exit_code, int):
                    sys.stdout.write(f"{exit_code!s}\n")
                    exit_code = 1
            except Exception as e:
                if not catch_exceptions:
                    raise

                exception = e
                exit_code = 1
                exc_info = sys.exc_info()
            finally:
                sys.stdout.flush()
                sys.stderr.flush()

                if captures:
                    # BytesIOCopy passes these on to the mixed output.
                    for capture, stream in zip(captures, outstreams):
                        if data := capture.stop():
                            stream.write(data)

                stdout, stderr, output = (s.getvalue() for s in outstreams)

        return Result(
            runner=self,
            stdout_bytes=stdout,
            stderr_bytes=stderr,
            output_bytes=output,
            return_value=return_value,
            exit_code=exit_code,
            exception=exception,
            exc_info=exc_info,  # type: ignore
        )

    @contextlib.contextmanager
    def isolated_filesystem(
        self, temp_dir: str | os.PathLike[str] | None = None
    ) -> cabc.Generator[str]:
        """Deprecated. Changes into a new temporary directory, which is
        removed afterwards unless ``temp_dir`` was given to create it in.
        """
        import warnings

        # Frames up to the caller's with statement: this one, contextlib's.
        warnings.warn(
            "'isolated_filesystem' is deprecated and will be removed in Click"
            " 9.0. Use 'tempfile.TemporaryDirectory' or pytest's 'tmp_path'"
            " fixture with absolute paths instead.",
            DeprecationWarning,
            stacklevel=3,
        )
        cwd = os.getcwd()
        dt = tempfile.mkdtemp(dir=temp_dir)
        os.chdir(dt)

        try:
            yield dt
        finally:
            os.chdir(cwd)

            if temp_dir is None:
                import shutil

                with contextlib.suppress(OSError):
                    shutil.rmtree(dt)
