"""Tests taken over from the original suite: a command that copies binary stdin.

The binary streams are opened with ``click.open_file("-")``.
"""
import pytest

import click
from click.testing import CliRunner


def test_runner():
    @click.command()
    def test():
        i = click.open_file("-", "rb")
        o = click.open_file("-", "wb")
        while True:
            chunk = i.read(4096)
            if not chunk:
                break
            o.write(chunk)
            o.flush()

    runner = CliRunner()
    result = runner.invoke(test, input="Hello World!\n")
    assert not result.exception
    assert result.output == "Hello World!\n"


def test_echo_stdin_stream():
    @click.command()
    def test():
        i = click.open_file("-", "rb")
        o = click.open_file("-", "wb")
        while True:
            chunk = i.read(4096)
            if not chunk:
                break
            o.write(chunk)
            o.flush()

    runner = CliRunner(echo_stdin=True)
    result = runner.invoke(test, input="Hello World!\n")
    assert not result.exception
    assert result.output == "Hello World!\nHello World!\n"


@pytest.mark.parametrize(
    ("data", "echo", "read"),
    [
        pytest.param("bar\n\x04", "bar\n^D\n", b"bar\n", id="eot-ends-input"),
        pytest.param("bar\n\x1a", "bar\n^Z\n", b"bar\n", id="sub-ends-input"),
        pytest.param("\x04", "^D\n", b"", id="eot-alone"),
        pytest.param("bar\x04baz\n", "bar^D\nbaz\n", b"barbaz\n", id="eot-mid-chunk"),
        pytest.param("bar\n", "bar\n", b"bar\n", id="no-control-byte"),
    ],
)
def test_echo_stdin_control_bytes(data, echo, read):
    """A control byte of `<stdin>` is echoed to `<stdout>` in caret notation and
    removed from the command.
    """

    @click.command()
    def test():
        click.echo(repr(click.open_file("-", "rb").read()))

    result = CliRunner(echo_stdin=True).invoke(test, input=data)
    assert not result.exception
    assert result.output == f"{echo}{read!r}\n"
