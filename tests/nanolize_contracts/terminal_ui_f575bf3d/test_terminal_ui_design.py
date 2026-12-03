import io
import platform
import sys

import pytest

import click
from click.testing import CliRunner


class TtyStringIO(io.StringIO):
    def isatty(self):
        return True


def test_style_codes_and_reset():
    assert click.style("x", fg="red") == "\x1b[31mx\x1b[0m"
    assert click.style("x", bg="blue", bold=True) == "\x1b[44m\x1b[1mx\x1b[0m"
    assert click.style("x", fg="green", reset=False) == "\x1b[32mx"
    assert click.style("x", fg=200) == "\x1b[38;5;200mx\x1b[0m"
    assert click.style("x", fg=(1, 2, 3)) == "\x1b[38;2;1;2;3mx\x1b[0m"
    assert click.style("x", bold=False, underline=True) == "\x1b[22m\x1b[4mx\x1b[0m"
    assert click.style("") == "\x1b[0m"
    assert click.style(12) == "12\x1b[0m"


def test_style_unknown_color_is_rejected():
    with pytest.raises(ValueError, match="Unknown color 'nocolor'"):
        click.style("x", fg="nocolor")


def test_unstyle_removes_what_style_added():
    styled = click.style("hello", fg="red", bold=True, underline=True)
    assert styled != "hello"
    assert click.unstyle(styled) == "hello"
    assert click.unstyle("plain") == "plain"
    assert click.unstyle("") == ""


def test_secho_styles_and_strips_by_color():
    runner = CliRunner()
    with runner.isolation() as (out, err, _):
        click.secho("hi", fg="red", color=True)
        click.secho("no", fg="red", color=False)
        click.secho("e", bold=True, err=True, color=True, nl=False)
        assert out.getvalue() == b"\x1b[31mhi\x1b[0m\nno\n"
        assert err.getvalue() == b"\x1b[1me\x1b[0m"


def test_prompt_default_type_conversion_and_retry():
    runner = CliRunner()
    with runner.isolation(input="\nabc\n7\n") as (out, _, _):
        assert click.prompt("Name", default="joe") == "joe"
        value = click.prompt("Count", type=int)
        assert value == 7
        assert out.getvalue() == (
            b"Name [joe]: \nCount: abc\n"
            b"Error: 'abc' is not a valid integer.\nCount: 7\n"
        )


def test_prompt_confirmation_repeats_until_match():
    runner = CliRunner()
    with runner.isolation(input="a\nb\nc\nc\n") as (out, _, _):
        assert click.prompt("Pw", confirmation_prompt=True) == "c"
        assert out.getvalue() == (
            b"Pw: a\nRepeat for confirmation: b\n"
            b"Error: The two entered values do not match.\n"
            b"Pw: c\nRepeat for confirmation: c\n"
        )


def test_prompt_hidden_input_aborts_at_end_of_input():
    runner = CliRunner()
    with runner.isolation(input="") as (out, _, _):
        with pytest.raises(click.Abort):
            click.prompt("Password", hide_input=True)
        assert out.getvalue() == b"Password: \n\n"


def test_confirm_answers_defaults_and_abort():
    runner = CliRunner()
    with runner.isolation(input="y\nNO\n\n\nmaybe\nyes\nn\n") as (out, _, _):
        assert click.confirm("A") is True
        assert click.confirm("B") is False
        assert click.confirm("C") is False
        assert click.confirm("D", default=True) is True
        assert click.confirm("E") is True
        with pytest.raises(click.Abort):
            click.confirm("F", abort=True)
        assert out.getvalue() == (
            b"A [y/N]: y\nB [y/N]: NO\nC [y/N]: \nD [Y/n]: \n"
            b"E [y/N]: maybe\nError: invalid input\nE [y/N]: yes\nF [y/N]: n\n"
        )


def test_visible_prompt_func_reads_a_line_and_shows_the_prompt(capsys):
    saved = sys.stdin
    sys.stdin = io.StringIO("typed\n")
    try:
        value = click.termui.visible_prompt_func("Name: ")
    finally:
        sys.stdin = saved
    assert value == "typed"
    assert capsys.readouterr().out == "Name: "


def test_progressbar_without_terminal_prints_label_once():
    stream = io.StringIO()
    with click.progressbar(range(3), label="working", file=stream) as bar:
        assert list(bar) == [0, 1, 2]
    assert stream.getvalue() == "working\n"

    hidden = TtyStringIO()
    with click.progressbar(length=2, label="x", hidden=True, file=hidden) as bar:
        bar.update(2)
    assert hidden.getvalue() == ""


def test_progressbar_fresh_and_finished_state():
    with click.progressbar(length=2, file=io.StringIO()) as bar:
        assert bar.time_per_iteration == 0.0
        assert bar.format_eta() == ""
        assert bar.finished is False
        bar.update(2)
        assert bar.finished is True
        assert bar.eta == 0
        assert bar.format_pct() == "100%"


def test_progressbar_terminal_line_uses_chars_and_template():
    stream = TtyStringIO()
    with click.progressbar(
        length=4,
        label="L",
        fill_char="=",
        empty_char=".",
        width=4,
        show_eta=False,
        bar_template="%(label)s <%(bar)s> %(info)s",
        file=stream,
    ) as bar:
        bar.update(2)
        assert bar.format_progress_line() == "L <==..>  50%"
    assert "L <....>   0%" in stream.getvalue()
    assert "L <==..>  50%" in stream.getvalue()


def test_pause_and_clear_do_nothing_without_terminal():
    runner = CliRunner()
    with runner.isolation(input="x") as (out, err, _):
        assert click.pause("press") is None
        assert click.clear() is None
        assert out.getvalue() == b""
        assert err.getvalue() == b""


@pytest.mark.skipif(platform.system() == "Windows", reason="The editor is sed.")
def test_edit_uses_visual_then_editor_and_require_save(monkeypatch):
    monkeypatch.setenv("VISUAL", "sed -i~ 's/$/V/'")
    monkeypatch.setenv("EDITOR", "sed -i~ 's/$/E/'")
    assert click.edit("a\n") == "aV\n"
    monkeypatch.delenv("VISUAL")
    assert click.edit("a\n") == "aE\n"
    assert click.edit(b"a\n") == b"aE\n"
    # An editor that leaves the file as it was saved nothing.
    assert click.edit("a\n", editor="true") is None
    assert click.edit("a\n", editor="true", require_save=False) == "a\n"


@pytest.mark.skipif(platform.system() == "Windows", reason="The editor is false.")
def test_edit_reports_failing_editor():
    with pytest.raises(click.ClickException) as info:
        click.edit("a\n", editor="false")
    assert info.value.message == "false: Editing failed"


@pytest.mark.skipif(platform.system() == "Windows", reason="The pager is head.")
def test_echo_via_pager_runs_pager_command_with_its_parameters(monkeypatch, capfd):
    saved = (sys.stdin, sys.stdout)
    monkeypatch.setenv("PAGER", "head -n 1")
    sys.stdin, sys.stdout = TtyStringIO(), TtyStringIO()
    try:
        click.echo_via_pager(["line one\n", "line two\n"])
    finally:
        sys.stdin, sys.stdout = saved
    out, err = capfd.readouterr()
    assert out == "line one\n"
    assert err == ""


def test_echo_via_pager_without_terminal_writes_text_and_newline():
    runner = CliRunner()
    with runner.isolation() as (out, _, _):
        click.echo_via_pager("text")
        click.echo_via_pager(["a", 1, "b"])
        click.echo_via_pager(click.style("c", fg="red"), color=False)
        assert out.getvalue() == b"text\na1b\nc\n"
