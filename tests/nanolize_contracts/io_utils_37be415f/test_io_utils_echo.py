import io

import pytest

import click
from click.testing import CliRunner

RED = "\x1b[31mred\x1b[0m"


class TtyStringIO(io.StringIO):
    """A text stream that reports being an interactive terminal."""

    def isatty(self):
        return True


class RecordingStream:
    """A minimal text stream that records what is done with it."""

    def __init__(self):
        self.events = []

    def write(self, data):
        self.events.append(("write", data))
        return len(data)

    def flush(self):
        self.events.append(("flush",))

    def isatty(self):
        return False


def test_echo_text_appends_newline_and_returns_none():
    f = io.StringIO()
    rv = click.echo("hello", file=f)
    assert rv is None
    assert f.getvalue() == "hello\n"


def test_echo_nl_false_omits_newline():
    f = io.StringIO()
    click.echo("hello", file=f, nl=False)
    assert f.getvalue() == "hello"


def test_echo_without_message_writes_only_newline():
    f = io.StringIO()
    click.echo(file=f)
    assert f.getvalue() == "\n"

    g = io.StringIO()
    click.echo(None, file=g)
    assert g.getvalue() == "\n"


def test_echo_empty_string_writes_only_newline():
    f = io.StringIO()
    click.echo("", file=f)
    assert f.getvalue() == "\n"


@pytest.mark.parametrize("message", [None, "", b"", bytearray()])
def test_echo_nothing_to_write_still_flushes(message):
    f = RecordingStream()
    click.echo(message, file=f, nl=False)
    assert ("flush",) in f.events
    assert [e for e in f.events if e[0] == "write" and e[1]] == []


def test_echo_flushes_after_writing_text():
    f = RecordingStream()
    click.echo("abc", file=f)
    assert f.events[-1] == ("flush",)
    assert "".join(e[1] for e in f.events if e[0] == "write") == "abc\n"


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        (42, "42\n"),
        (0, "0\n"),
        (1.5, "1.5\n"),
        (False, "False\n"),
        ([1, "a"], "[1, 'a']\n"),
        ({"k": 1}, "{'k': 1}\n"),
        ((), "()\n"),
    ],
)
def test_echo_converts_other_objects_with_str(message, expected):
    f = io.StringIO()
    click.echo(message, file=f)
    assert f.getvalue() == expected


def test_echo_uses_str_not_repr_of_object():
    class Thing:
        def __str__(self):
            return "as-str"

        def __repr__(self):
            return "as-repr"

    f = io.StringIO()
    click.echo(Thing(), file=f)
    assert f.getvalue() == "as-str\n"


def test_echo_unicode_text_to_text_file():
    f = io.StringIO()
    click.echo("\N{SNOWMAN} caf\xe9", file=f)
    assert f.getvalue() == "☃ caf\xe9\n"


def test_echo_multiline_text_is_kept():
    f = io.StringIO()
    click.echo("a\nb\n", file=f)
    assert f.getvalue() == "a\nb\n\n"


def test_echo_bytes_to_binary_file():
    b = io.BytesIO()
    click.echo(b"\x00\xff data", file=b)
    assert b.getvalue() == b"\x00\xff data\n"


def test_echo_bytes_nl_false_to_binary_file():
    b = io.BytesIO()
    click.echo(b"abc", file=b, nl=False)
    assert b.getvalue() == b"abc"


def test_echo_bytearray_to_binary_file():
    b = io.BytesIO()
    click.echo(bytearray(b"ab"), file=b)
    assert b.getvalue() == b"ab\n"


def test_echo_bytes_are_never_stripped_of_ansi_codes():
    b = io.BytesIO()
    click.echo(b"\x1b[31mx\x1b[39m", file=b, nl=False)
    click.echo(b"\x1b[1my\x1b[0m", file=b, nl=False, color=False)
    assert b.getvalue() == b"\x1b[31mx\x1b[39m\x1b[1my\x1b[0m"


def test_echo_bytes_to_text_file_go_to_its_binary_buffer_unencoded():
    raw = io.BytesIO()
    f = io.TextIOWrapper(raw, encoding="ascii", errors="strict")
    # These bytes are not valid in the wrapper's encoding; they pass untouched.
    click.echo(b"\xff\xfe", file=f)
    assert raw.getvalue() == b"\xff\xfe\n"
    f.detach()


def test_echo_text_and_bytes_keep_their_order_on_a_text_file():
    raw = io.BytesIO()
    f = io.TextIOWrapper(raw, encoding="utf-8", newline="", write_through=False)
    click.echo("a\xe9", file=f, nl=False)
    click.echo(b"b", file=f, nl=False)
    click.echo("c", file=f)
    click.echo(b"d", file=f)
    assert raw.getvalue() == b"a\xc3\xa9bc\nd\n"
    f.detach()


def test_echo_repeated_calls_append():
    f = io.StringIO()
    click.echo("one", file=f)
    click.echo("two", file=f, nl=False)
    click.echo(file=f)
    click.echo(3, file=f)
    assert f.getvalue() == "one\ntwo\n3\n"


def test_echo_strips_ansi_codes_for_non_terminal_file():
    f = io.StringIO()
    click.echo(RED, file=f)
    assert f.getvalue() == "red\n"


def test_echo_keeps_ansi_codes_for_terminal_file():
    f = TtyStringIO()
    click.echo(RED, file=f)
    assert f.getvalue() == RED + "\n"


def test_echo_color_true_keeps_codes_for_non_terminal_file():
    f = io.StringIO()
    click.echo(RED, file=f, color=True)
    assert f.getvalue() == RED + "\n"


def test_echo_color_false_strips_codes_for_terminal_file():
    f = TtyStringIO()
    click.echo(RED, file=f, color=False)
    assert f.getvalue() == "red\n"


def test_echo_file_whose_isatty_fails_counts_as_non_terminal():
    class BrokenTty(io.StringIO):
        def isatty(self):
            raise RuntimeError("no terminal information")

    f = BrokenTty()
    click.echo(RED, file=f)
    assert f.getvalue() == "red\n"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("\x1b[1;31mbold\x1b[0m plain", "bold plain"),
        ("\x1b[38;2;1;2;3mrgb\x1b[39m", "rgb"),
        ("\x1b[38:2:1:2:3mcolon\x1b[m", "colon"),
        ("a\x1b[2Kb\x1b[?25lc\x1b[10;20Hd", "abcd"),
        ("\x1b[0m", ""),
        ("no codes [31m here", "no codes [31m here"),
    ],
)
def test_echo_strips_whole_csi_sequences(text, expected):
    f = io.StringIO()
    click.echo(text, file=f, nl=False)
    assert f.getvalue() == expected


def test_echo_color_follows_the_current_context():
    command = click.Command("cli")

    with click.Context(command, color=True):
        f = io.StringIO()
        click.echo(RED, file=f, nl=False)
        assert f.getvalue() == RED

        # An explicit argument wins over the context.
        g = io.StringIO()
        click.echo(RED, file=g, nl=False, color=False)
        assert g.getvalue() == "red"

    with click.Context(command, color=False):
        f = TtyStringIO()
        click.echo(RED, file=f, nl=False)
        assert f.getvalue() == "red"

        g = TtyStringIO()
        click.echo(RED, file=g, nl=False, color=True)
        assert g.getvalue() == RED

    # Outside of any context the file decides again.
    f = io.StringIO()
    click.echo(RED, file=f, nl=False)
    assert f.getvalue() == "red"


def test_echo_defaults_to_standard_output(capsys):
    click.echo("to stdout")
    out, err = capsys.readouterr()
    assert out == "to stdout\n"
    assert err == ""


def test_echo_err_writes_to_standard_error(capsys):
    click.echo("to stderr", err=True)
    out, err = capsys.readouterr()
    assert out == ""
    assert err == "to stderr\n"


def test_echo_explicit_file_wins_over_err(capsys):
    f = io.StringIO()
    click.echo("to file", file=f, err=True)
    out, err = capsys.readouterr()
    assert f.getvalue() == "to file\n"
    assert out == ""
    assert err == ""


def test_echo_sequence_on_standard_streams(capsys):
    click.echo("a", nl=False)
    click.echo(1, err=True)
    click.echo(b"b")
    click.echo()
    click.echo("c", err=True, nl=False)
    out, err = capsys.readouterr()
    assert out == "ab\n\n"
    assert err == "1\nc"

    # A second round after the captured text was read starts empty.
    click.echo("again")
    out, err = capsys.readouterr()
    assert out == "again\n"
    assert err == ""


def test_echo_strips_ansi_codes_on_captured_standard_streams(capsys):
    click.echo(RED)
    click.echo(RED, err=True)
    click.echo(RED, color=True)
    out, err = capsys.readouterr()
    assert out == "red\n" + RED + "\n"
    assert err == "red\n"


def test_echo_bytes_survive_on_standard_output(capsysbinary):
    click.echo(b"\xf6\x00")
    click.echo(b"\xff", err=True, nl=False)
    out, err = capsysbinary.readouterr()
    assert out == b"\xf6\x00\n"
    assert err == b"\xff"


def test_echo_inside_command_run_by_cli_runner():
    @click.command()
    def cli():
        click.echo("\N{SNOWMAN}")
        click.echo(b"DD")
        click.echo(42, nl=False)
        click.echo(b"a", nl=False)
        click.echo("\x1b[31mx\x1b[39m", nl=False)
        click.echo("problem", err=True)

    result = CliRunner().invoke(cli, [])
    assert result.exception is None
    # The text echoes pass through the runner's text streams: normalise the
    # line endings of the platform before comparing the bytes.
    assert result.stdout_bytes.replace(b"\r\n", b"\n") == b"\xe2\x98\x83\nDD\n42ax"
    assert result.stderr_bytes.replace(b"\r\n", b"\n") == b"problem\n"
