import sys
from io import BytesIO

import pytest

import click
from click.testing import CliRunner

# The original tests reach the binary standard streams through the private
# ``click.utils._get_binary_stream``.  ``click.open_file("-", ...)`` in a
# binary mode is the public way to the same streams.


@pytest.mark.parametrize(
    "read_lines",
    [
        pytest.param(lambda: list(sys.stdin), id="text"),
        pytest.param(lambda: list(click.open_file("-", "rb")), id="binary"),
        pytest.param(lambda: click.open_file("-", "rb").readlines(), id="readlines"),
    ],
)
def test_echo_stdin_control_byte_is_not_a_line(read_lines):
    """A control byte that ends `<stdin>` is not handed over as a last line."""

    @click.command()
    def test():
        click.echo(len(read_lines()))

    result = CliRunner(echo_stdin=True).invoke(test, input="bar\nbaz\n\x04")
    assert not result.exception
    assert result.output == "bar\nbaz\n^D\n2\n"


def test_runner_with_stream():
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
    result = runner.invoke(test, input=BytesIO(b"Hello World!\n"))
    assert not result.exception
    assert result.output == "Hello World!\n"

    runner = CliRunner(echo_stdin=True)
    result = runner.invoke(test, input=BytesIO(b"Hello World!\n"))
    assert not result.exception
    assert result.output == "Hello World!\nHello World!\n"
