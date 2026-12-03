import gc
import io
import platform
import shutil
import sys

import pytest

import click

WINDOWS = platform.system() == "Windows"
MISSING_PAGER = "click-tests-nonexistent-pager-9b3f2"


class TtyStringIO(io.StringIO):
    def isatty(self):
        return True


class TtyTextIOWrapper(io.TextIOWrapper):
    def isatty(self):
        return True


@pytest.fixture
def std_streams():
    """Let a test put its own streams in the place of the standard ones."""
    saved = (sys.stdin, sys.stdout)

    class Streams:
        def use(self, stdin=None, stdout=None, keep_stdout=False):
            sys.stdin = stdin
            if not keep_stdout:
                sys.stdout = stdout

    try:
        yield Streams()
    finally:
        sys.stdin, sys.stdout = saved


def get_real_pager_command():
    pager_path = shutil.which("cat")
    assert pager_path is not None, "cat not available"
    return pager_path


def run_get_pager_file_with_real_pager(
    monkeypatch, capfd, std_streams, writer, color=False
):
    monkeypatch.setenv("PAGER", get_real_pager_command())
    std_streams.use(stdin=TtyStringIO(), stdout=TtyStringIO())

    with click.get_pager_file(color=color) as pager:
        writer(pager)

    # The real pager writes to the process stdout; stderr should stay quiet.
    out, err = capfd.readouterr()
    assert err == ""
    return out


def write_pager_from_multiple_sites(pager):
    pager.write("prefix\n")
    click.echo("middle", file=pager)
    pager.write("suffix\n")


@pytest.mark.skipif(WINDOWS, reason="Exercises the pipe pager path.")
@pytest.mark.parametrize(
    ("writer", "color", "expected"),
    [
        pytest.param(
            write_pager_from_multiple_sites,
            False,
            "prefix\nmiddle\nsuffix\n",
            id="multiple write sites",
        ),
        pytest.param(
            lambda pager: pager.write("hello\n"), False, "hello\n", id="plain text"
        ),
        pytest.param(
            lambda pager: pager.write(click.style("hello", fg="red") + "\n"),
            False,
            "hello\n",
            id="strip ansi",
        ),
        pytest.param(
            lambda pager: pager.write(click.style("hello", fg="red") + "\n"),
            True,
            "\x1b[31mhello\x1b[0m\n",
            id="preserve ansi",
        ),
        pytest.param(lambda pager: pager.write(""), False, "", id="empty string"),
    ],
)
def test_get_pager_file_with_real_pager_binary_stream(
    monkeypatch, capfd, std_streams, writer, color, expected
):
    output = run_get_pager_file_with_real_pager(
        monkeypatch, capfd, std_streams, writer, color=color
    )

    assert output == expected


@pytest.mark.skipif(WINDOWS, reason="Exercises the pipe pager path.")
@pytest.mark.parametrize(
    ("color", "expected"),
    [
        pytest.param(False, "hello\n", id="strip ansi"),
        pytest.param(True, "\x1b[31mhello\x1b[0m\n", id="preserve ansi"),
    ],
)
def test_echo_via_pager_real_pager_handles_ansi(
    monkeypatch, capfd, std_streams, color, expected
):
    monkeypatch.setenv("PAGER", get_real_pager_command())
    std_streams.use(stdin=TtyStringIO(), stdout=TtyStringIO())

    click.echo_via_pager(click.style("hello", fg="red"), color=color)

    out, err = capfd.readouterr()
    assert err == ""
    assert out == expected


@pytest.mark.skipif(WINDOWS, reason="The fake pager is a shell script.")
@pytest.mark.parametrize(
    ("pager_name", "expected_color"),
    [
        pytest.param("less", True, id="less"),
        pytest.param("less.exe", True, id="less.exe"),
        pytest.param("LESS.EXE", False, id="upper case stays unmatched on POSIX"),
        pytest.param("cat", False, id="not less"),
    ],
)
def test_pipepager_less_detection_matches_stem(
    monkeypatch, tmp_path, std_streams, pager_name, expected_color
):
    fake_pager = tmp_path / pager_name
    fake_pager.write_text("#!/bin/sh\ncat\n", encoding="UTF-8")
    fake_pager.chmod(0o755)

    monkeypatch.setenv("PAGER", str(fake_pager))
    monkeypatch.delenv("LESS", raising=False)
    std_streams.use(stdin=TtyStringIO(), stdout=TtyStringIO())

    with click.get_pager_file() as pager:
        assert pager.color is expected_color


def test_echo_via_pager_streams_each_write(std_streams):
    calls = []

    class RecordingStream(io.StringIO):
        def __init__(self):
            super().__init__()
            self.color = None

        def write(self, s):
            # An empty write carries no chunk of the paged text.
            if s:
                calls.append("write")
            return super().write(s)

        def flush(self):
            calls.append("flush")

    stream = RecordingStream()
    std_streams.use(stdin=io.StringIO(), stdout=stream)

    def generate():
        yield "a\n"
        yield "b\n"
        yield "c\n"

    click.echo_via_pager(generate())

    # No two writes are adjacent: every chunk is flushed before the next one,
    # so the pager sees output as it is produced.
    assert not any(
        calls[i] == "write" and calls[i + 1] == "write" for i in range(len(calls) - 1)
    )
    assert calls.count("write") == 4  # three chunks plus the trailing newline
    assert stream.getvalue() == "a\nb\nc\n\n"


def test_get_pager_file_pager_missing_binary_falls_back(
    monkeypatch, tmp_path, std_streams
):
    pager_out = tmp_path / "pager_out.txt"

    monkeypatch.setenv("PAGER", MISSING_PAGER)

    with TtyTextIOWrapper(pager_out.open("wb"), encoding="utf-8") as text_stream:
        std_streams.use(stdin=TtyStringIO(), stdout=text_stream)

        with click.get_pager_file() as pager:
            pager.write("hello\n")

    assert pager_out.read_text(encoding="utf-8") == "hello\n"


def test_get_pager_file_pager_unset_falls_back_when_no_default(
    monkeypatch, tmp_path, std_streams
):
    pager_out = tmp_path / "pager_out.txt"
    empty_path = tmp_path / "empty"
    empty_path.mkdir()

    monkeypatch.delenv("PAGER", raising=False)
    monkeypatch.delenv("TERM", raising=False)
    # No command resolves on an empty search path, the platform default neither.
    monkeypatch.setenv("PATH", str(empty_path))

    with TtyTextIOWrapper(pager_out.open("wb"), encoding="utf-8") as text_stream:
        std_streams.use(stdin=TtyStringIO(), stdout=text_stream)

        with click.get_pager_file() as pager:
            pager.write("hello\n")

    assert pager_out.read_text(encoding="utf-8") == "hello\n"


def test_get_pager_file_missing_pager_keeps_borrowed_stream_open(
    monkeypatch, std_streams
):
    buffer = io.BytesIO()
    stream = TtyTextIOWrapper(buffer, encoding="utf-8")

    monkeypatch.setenv("PAGER", MISSING_PAGER)
    std_streams.use(stdin=TtyStringIO(), stdout=stream)

    with click.get_pager_file() as pager:
        pager.write("hello\n")

    # Drop the wrapper reference and force finalization.
    del pager
    gc.collect()

    assert not buffer.closed
    assert not stream.closed
    assert buffer.getvalue().replace(b"\r\n", b"\n") == b"hello\n"


@pytest.mark.parametrize(
    ("color", "expected"),
    [
        pytest.param(False, "hello\n", id="strip ansi"),
        pytest.param(True, "\x1b[31mhello\x1b[0m\n", id="preserve ansi"),
    ],
)
def test_get_pager_file_nullpager_wraps_textio_stream(
    tmp_path, std_streams, color, expected
):
    pager_out = tmp_path / "pager_out.txt"

    with TtyTextIOWrapper(pager_out.open("wb"), encoding="utf-8") as text_stream:
        # Standard output is a terminal and standard input is not.
        std_streams.use(stdin=io.StringIO(), stdout=text_stream)

        with click.get_pager_file(color=color) as pager:
            pager.write(click.style("hello", fg="red") + "\n")

    assert pager_out.read_text(encoding="utf-8") == expected


def test_get_pager_file_nullpager_keeps_stringio_stream(std_streams):
    std_streams.use(stdin=io.StringIO(), stdout=None)

    with click.get_pager_file(color=False) as pager:
        pager.write(click.style("hello", fg="red"))

    # The wrapper must not close a stream it does not own.
    assert not pager.closed
    # With colors disabled, ANSI styling is stripped.
    assert pager.getvalue() == "hello"


def test_get_pager_file_flushes_stream_on_exception(std_streams):
    class FlushableTextStream(io.StringIO):
        def __init__(self):
            super().__init__()
            self.flush_calls = 0

        def flush(self):
            self.flush_calls += 1

    stream = FlushableTextStream()
    std_streams.use(stdin=io.StringIO(), stdout=stream)

    with pytest.raises(RuntimeError, match="boom"):
        with click.get_pager_file() as pager:
            pager.write("partial")
            raise RuntimeError("boom")

    assert stream.flush_calls == 1
    assert stream.getvalue() == "partial"


def test_get_pager_file_close_does_not_close_borrowed_stream(
    monkeypatch, std_streams
):
    stream = TtyStringIO()
    monkeypatch.setenv("PAGER", MISSING_PAGER)
    std_streams.use(stdin=TtyStringIO(), stdout=stream)

    with click.get_pager_file() as pager:
        pager.write("hello\n")
        pager.close()
        assert not stream.closed

    assert not stream.closed
    assert stream.getvalue() == "hello\n"
