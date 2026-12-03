import io

import pytest

import click
from click.testing import CliRunner


class TtyStringIO(io.StringIO):
    def isatty(self):
        return True


@pytest.fixture
def runner():
    return CliRunner()


@pytest.mark.parametrize("update_min_steps", [1, 2, 3, 7, 20, 25])
@pytest.mark.parametrize("drive", ["iterate", "update"])
def test_progressbar_lands_on_final_position(update_min_steps, drive):
    stream = TtyStringIO()

    if drive == "iterate":
        with click.progressbar(
            range(20), show_pos=True, update_min_steps=update_min_steps, file=stream
        ) as bar:
            for _ in bar:
                pass
    else:
        with click.progressbar(
            length=20, show_pos=True, update_min_steps=update_min_steps, file=stream
        ) as bar:
            for _ in range(20):
                bar.update(1)

    assert bar.pos == 20
    assert bar.finished
    assert "20/20" in stream.getvalue()


@pytest.mark.parametrize("pos, length", [(0, 5), (5, 5), (6, 5), (4, 0)])
def test_progressbar_format_pos(runner, pos, length):
    with click.progressbar(tuple(range(length)), file=io.StringIO()) as progress:
        if pos:
            progress.update(pos)
        result = progress.format_pos()
        assert result == f"{pos}/{length}"


@pytest.mark.parametrize(
    "length, pos, expected",
    [
        (8, 7, "#######-"),
        (0, 8, "########"),
    ],
)
def test_progressbar_format_bar(runner, length, pos, expected):
    with click.progressbar(
        tuple(range(length)), width=8, file=io.StringIO()
    ) as progress:
        progress.update(pos)
        assert progress.format_bar() == expected


@pytest.mark.parametrize(
    "length, show_percent, show_pos, pos, expected",
    [
        (0, True, True, 0, "  [--------]  0/0    0%"),
        (0, False, True, 0, "  [--------]  0/0"),
        (0, False, False, 0, "  [--------]"),
        (0, False, False, 0, "  [--------]"),
        (8, True, True, 8, "  [########]  8/8  100%"),
    ],
)
def test_progressbar_format_progress_line(
    runner, length, show_percent, show_pos, pos, expected
):
    with click.progressbar(
        tuple(range(length)),
        width=8,
        show_percent=show_percent,
        show_pos=show_pos,
        file=io.StringIO(),
    ) as progress:
        if pos:
            progress.update(pos)
        assert progress.format_progress_line() == expected


@pytest.mark.parametrize("test_item", ["test", None])
def test_progressbar_format_progress_line_with_show_func(runner, test_item):
    def item_show_func(item):
        return item

    with click.progressbar(
        tuple(range(10)), item_show_func=item_show_func, file=io.StringIO()
    ) as progress:
        progress.update(0, test_item)
        if test_item:
            assert progress.format_progress_line().endswith(test_item)
        else:
            assert progress.format_progress_line().endswith(progress.format_pct())


def test_progressbar_init_exceptions(runner):
    with pytest.raises(TypeError, match="iterable or length is required"):
        click.progressbar()


def test_progressbar_iter_outside_with_exceptions(runner):
    progress = click.progressbar(length=2)

    with pytest.raises(RuntimeError, match="with block"):
        iter(progress)


def test_progressbar_yields_all_items(runner):
    with click.progressbar(range(3)) as progress:
        assert len(list(progress)) == 3


def test_progress_bar_update_min_steps(runner):
    bar = click.progressbar(tuple(range(10)), update_min_steps=5)
    bar.update(3)
    assert bar.pos == 0
    bar.update(2)
    assert bar.pos == 5
