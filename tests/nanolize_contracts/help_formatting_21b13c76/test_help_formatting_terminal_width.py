"""``click.HelpFormatter`` without a width: it takes the terminal's width.

The terminal's width is fixed for each test with the COLUMNS environment
variable.
"""

import pytest

import click


def measured_width(formatter):
    """The widest line ``write_text`` fills: found by writing lines that are
    one column apart."""
    for width in range(1, 200):
        formatter.write_text("a" * (width - 1) + " b")
    lines = formatter.getvalue().splitlines()
    return max(len(line) for line in lines if line.endswith(" b"))


@pytest.mark.parametrize(
    ("columns", "kwargs", "expected"),
    [
        # The terminal's width less a margin of two.
        pytest.param("60", {}, 58, id="narrow-terminal"),
        pytest.param("79", {}, 77, id="terminal-one-below-default-maximum"),
        # Clamped to the default max_width of 80, less the margin.
        pytest.param("80", {}, 78, id="terminal-at-default-maximum"),
        pytest.param("200", {}, 78, id="wide-terminal"),
        # A larger max_width lets a wide terminal be used.
        pytest.param("200", {"max_width": 100}, 98, id="max-width-100"),
        pytest.param("90", {"max_width": 100}, 88, id="terminal-below-max-width"),
        pytest.param("200", {"max_width": 60}, 58, id="max-width-60"),
        # Never below 50.
        pytest.param("52", {}, 50, id="terminal-at-minimum"),
        pytest.param("51", {}, 50, id="terminal-one-below-minimum"),
        pytest.param("20", {}, 50, id="tiny-terminal"),
        pytest.param("200", {"max_width": 30}, 50, id="tiny-max-width"),
        # A given width wins over the terminal and over max_width.
        pytest.param("200", {"width": 30}, 30, id="explicit-width"),
        pytest.param("60", {"width": 120, "max_width": 70}, 120, id="width-above-max"),
    ],
)
def test_width_follows_the_terminal(monkeypatch, columns, kwargs, expected):
    monkeypatch.setenv("COLUMNS", columns)
    monkeypatch.setenv("LINES", "24")
    assert measured_width(click.HelpFormatter(**kwargs)) == expected


def test_usage_and_definition_list_use_the_terminal_width(monkeypatch):
    monkeypatch.setenv("COLUMNS", "62")
    monkeypatch.setenv("LINES", "24")
    f = click.HelpFormatter()
    f.write_usage("forecast", "[OPTIONS] " + " ".join(["CITY"] * 12))
    f.write_dl([("--city", " ".join(["word"] * 14))])
    assert f.getvalue() == (
        "Usage: forecast [OPTIONS] CITY CITY CITY CITY CITY CITY CITY\n"
        "                CITY CITY CITY CITY CITY\n"
        "--city  word word word word word word word word word word\n"
        "        word word word word\n"
    )
