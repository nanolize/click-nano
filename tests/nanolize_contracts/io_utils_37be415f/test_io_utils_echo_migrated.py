import sys
from io import BytesIO
from io import StringIO

import pytest

import click
from click.testing import CliRunner


@pytest.fixture(scope="function")
def runner(request):
    return CliRunner()


def test_echo_custom_file():
    f = StringIO()
    click.echo("hello", file=f)
    assert f.getvalue() == "hello\n"

    b = BytesIO()
    click.echo(b"", b)
    assert b.getvalue() == b"\n"


def test_echo_no_streams(monkeypatch, runner):
    """echo should not fail when stdout and stderr are None with pythonw on Windows."""
    with runner.isolation():
        sys.stdout = None
        sys.stderr = None
        click.echo("test")
        click.echo("test", err=True)


def test_echo_with_capsys(capsys):
    click.echo("Capture me.")
    out, err = capsys.readouterr()
    assert out == "Capture me.\n"
