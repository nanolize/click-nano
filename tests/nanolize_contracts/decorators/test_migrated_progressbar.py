"""Tests taken over from the original suite: progress bars drawn inside commands.

The original tests made every stream look like a terminal. Here the bar is given,
through its ``file`` argument, a stream that says it is a terminal.
"""
import io

import pytest

import click
from click.testing import CliRunner


class TerminalStream(io.StringIO):
    def isatty(self):
        return True


@pytest.fixture
def runner():
    return CliRunner()


def create_progress(length=10, **kwargs):
    return click.progressbar(tuple(range(length)), **kwargs)


def test_progressbar_strip_regression(runner):
    label = "    padded line"
    stream = TerminalStream()

    @click.command()
    def cli():
        with create_progress(label=label, file=stream) as progress:
            for _ in progress:
                pass

    result = runner.invoke(cli, [], standalone_mode=False, catch_exceptions=False)
    assert result.output == ""
    assert label in stream.getvalue()


def test_progressbar_length_hint(runner):
    class Hinted:
        def __init__(self, n):
            self.items = list(range(n))

        def __length_hint__(self):
            return len(self.items)

        def __iter__(self):
            return self

        def __next__(self):
            if self.items:
                return self.items.pop()
            else:
                raise StopIteration

        next = __next__

    stream = TerminalStream()

    @click.command()
    def cli():
        with click.progressbar(Hinted(10), label="test", file=stream) as progress:
            for _ in progress:
                pass

    result = runner.invoke(cli, [])
    assert result.exception is None


def test_progressbar_no_tty(runner):
    @click.command()
    def cli():
        with create_progress(label="working") as progress:
            for _ in progress:
                pass

    assert runner.invoke(cli, []).output == "working\n"


def test_progressbar_hidden_manual(runner):
    stream = TerminalStream()

    @click.command()
    def cli():
        with create_progress(
            label="see nothing", hidden=True, file=stream
        ) as progress:
            for _ in progress:
                pass

    assert runner.invoke(cli, []).output == ""
    assert stream.getvalue() == ""


def test_progressbar_is_iterator(runner):
    stream = TerminalStream()

    @click.command()
    def cli():
        with click.progressbar(range(10), label="test", file=stream) as progress:
            while True:
                try:
                    next(progress)
                except StopIteration:
                    break

    result = runner.invoke(cli, [])
    assert result.exception is None


def test_progressbar_item_show_func(runner):
    """item_show_func should show the current item being yielded."""
    stream = TerminalStream()

    @click.command()
    def cli():
        with click.progressbar(
            range(3), item_show_func=lambda x: str(x), file=stream
        ) as progress:
            for item in progress:
                click.echo(f" item {item}", file=stream)

    result = runner.invoke(cli)
    assert result.exception is None
    lines = stream.getvalue().splitlines()
    shown = [x for x in lines if "item" in x]
    assert len(shown) == 3

    for i, line in enumerate(shown):
        assert f"{i}    item {i}" in line


def test_progressbar_update_with_item_show_func(runner):
    stream = TerminalStream()

    @click.command()
    def cli():
        with click.progressbar(
            length=6, item_show_func=lambda x: f"Custom {x}", file=stream
        ) as progress:
            while not progress.finished:
                progress.update(2, progress.pos)
                click.echo(file=stream)

    result = runner.invoke(cli, [])
    assert result.exception is None
    output = stream.getvalue()
    lines = [line for line in output.split("\n") if "[" in line]

    assert "Custom 0" in lines[0]
    assert "Custom 2" in lines[1]
    assert "Custom 4" in lines[2]
