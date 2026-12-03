"""CliRunner.isolation, make_env and isolated_filesystem, and the stream
classes BytesIOCopy and StreamMixer of ``click.testing``."""

import io
import os
import sys

import pytest

import click
from click.testing import BytesIOCopy
from click.testing import CliRunner
from click.testing import StreamMixer

DEPRECATION = (
    "'isolated_filesystem' is deprecated and will be removed in Click 9.0. Use"
    " 'tempfile.TemporaryDirectory' or pytest's 'tmp_path' fixture with absolute"
    " paths instead."
)


# --- BytesIOCopy -----------------------------------------------------------


def test_bytesiocopy_write_returns_count_and_reaches_both_buffers():
    target = io.BytesIO()
    copier = BytesIOCopy(copy_to=target)

    assert isinstance(copier, io.BytesIO)
    assert copier.getvalue() == b""
    assert copier.write(b"abc") == 3
    assert copier.write(b"") == 0
    assert copier.write(bytearray(b"de")) == 2
    assert copier.write(memoryview(b"fgh")) == 3

    assert copier.getvalue() == b"abcdefgh"
    assert target.getvalue() == b"abcdefgh"
    assert copier.tell() == 8
    copier.seek(0)
    assert copier.read() == b"abcdefgh"


def test_bytesiocopy_keeps_only_its_own_writes_when_target_is_shared():
    target = io.BytesIO()
    target.write(b"[start]")
    first = BytesIOCopy(target)
    second = BytesIOCopy(target)

    first.write(b"1a")
    second.write(b"2a")
    first.write(b"1b")

    assert first.getvalue() == b"1a1b"
    assert second.getvalue() == b"2a"
    assert target.getvalue() == b"[start]1a2a1b"


def test_bytesiocopy_flush_reaches_the_target():
    target = io.BytesIO()
    copier = BytesIOCopy(copy_to=target)
    copier.write(b"abc")

    assert copier.flush() is None
    assert copier.getvalue() == b"abc"
    assert target.getvalue() == b"abc"

    # A closed buffer refuses to be flushed: the target's refusal shows that
    # the flush of the copy is handed on to it.
    target.close()
    with pytest.raises(ValueError):
        copier.flush()
    assert not copier.closed
    assert copier.getvalue() == b"abc"


def test_bytesiocopy_requires_a_target():
    with pytest.raises(TypeError):
        BytesIOCopy()


# --- StreamMixer -----------------------------------------------------------


def test_streammixer_starts_empty_and_mixes_in_write_order():
    mixer = StreamMixer()

    assert isinstance(mixer.stdout, BytesIOCopy)
    assert isinstance(mixer.stderr, BytesIOCopy)
    assert isinstance(mixer.output, io.BytesIO)
    assert mixer.stdout.getvalue() == b""
    assert mixer.stderr.getvalue() == b""
    assert mixer.output.getvalue() == b""

    mixer.stdout.write(b"out 1\n")
    mixer.stderr.write(b"err 1\n")
    mixer.stdout.write(b"out 2\n")
    mixer.stderr.write(b"err 2\n")

    assert mixer.stdout.getvalue() == b"out 1\nout 2\n"
    assert mixer.stderr.getvalue() == b"err 1\nerr 2\n"
    assert mixer.output.getvalue() == b"out 1\nerr 1\nout 2\nerr 2\n"


def test_streammixer_instances_do_not_share_buffers():
    first = StreamMixer()
    second = StreamMixer()

    first.stdout.write(b"first")
    second.stderr.write(b"second")

    assert first.output.getvalue() == b"first"
    assert first.stderr.getvalue() == b""
    assert second.output.getvalue() == b"second"
    assert second.stdout.getvalue() == b""


# --- CliRunner.make_env ----------------------------------------------------


def test_make_env_without_runner_env_or_overrides_is_empty():
    runner = CliRunner()

    assert runner.make_env() == {}
    assert runner.make_env(None) == {}
    assert runner.make_env({}) == {}
    assert CliRunner(env=None).make_env() == {}
    assert CliRunner(env={}).make_env({"A": "1"}) == {"A": "1"}


def test_make_env_overrides_win_and_none_values_are_kept():
    runner = CliRunner(env={"A": "runner", "B": "runner", "GONE": None})

    assert runner.make_env() == {"A": "runner", "B": "runner", "GONE": None}
    assert runner.make_env({"B": "call", "C": None}) == {
        "A": "runner",
        "B": "call",
        "C": None,
        "GONE": None,
    }


def test_make_env_result_is_independent_of_the_runner():
    runner = CliRunner(env={"A": "runner"})

    made = runner.make_env({"B": "call"})
    made["A"] = "changed"
    made["D"] = "added"

    # Neither the overrides of the first call nor what was done to its result
    # shows in a second call.
    assert made == {"A": "changed", "B": "call", "D": "added"}
    assert runner.make_env() == {"A": "runner"}


# --- CliRunner.isolation ---------------------------------------------------


def test_isolation_yields_stdout_stderr_and_mixed_buffers():
    runner = CliRunner()

    with runner.isolation() as streams:
        assert len(streams) == 3
        click.echo("out 1")
        click.echo("err 1", err=True)
        print("out 2")
        sys.stdout.flush()
        sys.stderr.write("err 2\n")
        sys.stderr.flush()

    out, err, mixed = streams
    assert out.getvalue() == b"out 1\nout 2\n"
    assert err.getvalue() == b"err 1\nerr 2\n"
    assert mixed.getvalue() == b"out 1\nerr 1\nout 2\nerr 2\n"


def test_isolation_without_writes_leaves_buffers_empty():
    with CliRunner().isolation() as (out, err, mixed):
        inside = (out.getvalue(), err.getvalue(), mixed.getvalue())

    assert inside == (b"", b"", b"")
    assert (out.getvalue(), err.getvalue(), mixed.getvalue()) == (b"", b"", b"")


def test_isolation_replaces_standard_streams_and_puts_them_back():
    before = (sys.stdin, sys.stdout, sys.stderr)

    with CliRunner().isolation(input="given\n"):
        inside = (sys.stdin, sys.stdout, sys.stderr)
        names = (sys.stdin.name, sys.stdout.name, sys.stderr.name)
        modes = (sys.stdin.mode, sys.stdout.mode, sys.stderr.mode)
        read = sys.stdin.read()

    assert names == ("<stdin>", "<stdout>", "<stderr>")
    assert modes == ("r", "w", "w")
    assert read == "given\n"
    assert inside[0] != before[0]
    assert inside[1] != before[1]
    assert inside[2] != before[2]
    assert (sys.stdin, sys.stdout, sys.stderr) == before


def test_isolation_puts_streams_and_env_back_after_an_error(monkeypatch):
    monkeypatch.delenv("NANOLIZE_ISOLATED", raising=False)
    monkeypatch.setenv("NANOLIZE_OUTER", "outer")
    before = (sys.stdin, sys.stdout, sys.stderr)
    seen = []

    with pytest.raises(KeyError, match="inside"):
        with CliRunner(env={"NANOLIZE_ISOLATED": "1"}).isolation(
            env={"NANOLIZE_OUTER": None}
        ):
            seen.append(os.environ.get("NANOLIZE_ISOLATED"))
            seen.append(os.environ.get("NANOLIZE_OUTER"))
            raise KeyError("inside")

    assert seen == ["1", None]
    assert (sys.stdin, sys.stdout, sys.stderr) == before
    assert "NANOLIZE_ISOLATED" not in os.environ
    assert os.environ["NANOLIZE_OUTER"] == "outer"


def test_isolation_env_overrides_runner_env_for_the_block(monkeypatch):
    monkeypatch.delenv("NANOLIZE_A", raising=False)
    monkeypatch.delenv("NANOLIZE_B", raising=False)
    runner = CliRunner(env={"NANOLIZE_A": "runner", "NANOLIZE_B": "runner"})

    with runner.isolation(env={"NANOLIZE_B": "call"}):
        inside = (os.environ.get("NANOLIZE_A"), os.environ.get("NANOLIZE_B"))

    with runner.isolation():
        second = (os.environ.get("NANOLIZE_A"), os.environ.get("NANOLIZE_B"))

    assert inside == ("runner", "call")
    assert second == ("runner", "runner")
    assert os.environ.get("NANOLIZE_A") is None
    assert os.environ.get("NANOLIZE_B") is None


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        (None, ""),
        ("", ""),
        ("text \xe9\n", "text \xe9\n"),
        (b"bytes \xc3\xa9\n", "bytes \xe9\n"),
        (io.BytesIO(b"stream\nline 2"), "stream\nline 2"),
    ],
    ids=["none", "empty", "text", "bytes", "binary-stream"],
)
def test_isolation_input_becomes_stdin(given, expected):
    with CliRunner().isolation(input=given):
        read = sys.stdin.read()

    assert read == expected


def test_isolation_charset_applies_to_all_three_streams():
    runner = CliRunner(charset="latin-1")

    with runner.isolation(input="\xe9\n") as (out, err, mixed):
        raw = sys.stdin.buffer.read()
        sys.stdout.write("\xe8")
        sys.stdout.flush()
        sys.stderr.write("\xe0")
        sys.stderr.flush()

    assert raw == b"\xe9\n"
    assert out.getvalue() == b"\xe8"
    assert err.getvalue() == b"\xe0"
    assert mixed.getvalue() == b"\xe8\xe0"


def test_isolation_prompts_read_the_input_and_show_only_visible_answers():
    with CliRunner().isolation(input="Ann\nsecret\nyz") as (out, err, mixed):
        name = click.prompt("Name")
        password = click.prompt("Secret", hide_input=True)
        silent_char = click.getchar()
        echoed_char = click.getchar(echo=True)

    assert name == "Ann"
    assert password == "secret"
    assert silent_char == "y"
    assert echoed_char == "z"
    assert out.getvalue() == b"Name: Ann\nSecret: \nz"
    assert err.getvalue() == b""
    assert mixed.getvalue() == b"Name: Ann\nSecret: \nz"


def test_isolation_prompt_at_end_of_input_aborts():
    with CliRunner().isolation(input="only\n") as (out, err, mixed):
        first = click.prompt("First")
        with pytest.raises(click.Abort):
            click.prompt("Second")
        sys.stdout.flush()

    assert first == "only"
    assert out.getvalue() == b"First: only\nSecond: "
    assert err.getvalue() == b""


def test_isolation_echo_stdin_copies_reads_but_not_prompt_answers():
    runner = CliRunner(echo_stdin=True)

    with runner.isolation(input="Ann\nrest\n") as (out, err, mixed):
        name = click.prompt("Name")
        rest = sys.stdin.read()

    assert name == "Ann"
    assert rest == "rest\n"
    assert out.getvalue() == b"Name: Ann\nrest\n"
    assert err.getvalue() == b""


def test_isolation_color_argument_decides_whether_styles_are_kept():
    runner = CliRunner()

    with runner.isolation() as (plain_out, plain_err, plain_mixed):
        click.secho("red", fg="red")
        click.secho("bold", bold=True, err=True)
        # What the application asks for explicitly wins over the argument.
        click.secho("forced", fg="red", color=True)

    with runner.isolation(color=True) as (color_out, color_err, color_mixed):
        click.secho("red", fg="red")
        click.secho("bold", bold=True, err=True)
        click.secho("stripped", fg="red", color=False)

    assert plain_out.getvalue() == b"red\n\x1b[31mforced\x1b[0m\n"
    assert plain_err.getvalue() == b"bold\n"
    assert color_out.getvalue() == b"\x1b[31mred\x1b[0m\nstripped\n"
    assert color_err.getvalue() == b"\x1b[1mbold\x1b[0m\n"


def test_isolation_forces_formatter_width_to_80_for_the_block():
    def wrapped():
        # Without a forced width a formatter with max_width=40 is 50 columns
        # wide, whatever the terminal is.
        formatter = click.HelpFormatter(max_width=40)
        formatter.write_text("word " * 20)
        return formatter.getvalue()

    with CliRunner().isolation():
        inside = wrapped()

    assert inside == ("word " * 16).strip() + "\n" + ("word " * 4).strip() + "\n"
    assert wrapped() == ("word " * 10).strip() + "\n" + ("word " * 10).strip() + "\n"


def test_isolation_input_stream_without_binary_reader_is_refused():
    before = (sys.stdin, sys.stdout, sys.stderr)

    with pytest.raises(TypeError) as excinfo:
        with CliRunner().isolation(input=io.StringIO("text")):
            pass

    assert str(excinfo.value) == "Could not find binary reader for input stream."
    assert (sys.stdin, sys.stdout, sys.stderr) == before


# --- CliRunner.isolated_filesystem -----------------------------------------


def test_isolated_filesystem_warns_that_it_is_deprecated(tmp_path):
    runner = CliRunner()

    with pytest.warns(DeprecationWarning) as record:
        with runner.isolated_filesystem(temp_dir=tmp_path):
            pass

    assert [str(warning.message) for warning in record] == [DEPRECATION]


def test_isolated_filesystem_under_temp_dir_changes_cwd_and_keeps_directory(
    tmp_path,
):
    runner = CliRunner()
    cwd_before = os.getcwd()

    with pytest.warns(DeprecationWarning):
        with runner.isolated_filesystem(temp_dir=tmp_path) as directory:
            assert isinstance(directory, str)
            assert os.path.realpath(os.getcwd()) == os.path.realpath(directory)
            assert os.path.realpath(os.path.dirname(directory)) == os.path.realpath(
                tmp_path
            )
            assert os.listdir(directory) == []
            with open("relative.txt", "w", encoding="utf-8") as stream:
                stream.write("content")

    assert os.getcwd() == cwd_before
    # A directory made under a given temp_dir is left in place.
    assert os.listdir(tmp_path) == [os.path.basename(directory)]
    assert os.listdir(directory) == ["relative.txt"]
    kept = os.path.join(directory, "relative.txt")
    with open(kept, encoding="utf-8") as stream:
        assert stream.read() == "content"


def test_isolated_filesystem_accepts_temp_dir_as_string_and_makes_new_ones(tmp_path):
    runner = CliRunner()

    with pytest.warns(DeprecationWarning):
        with runner.isolated_filesystem(temp_dir=str(tmp_path)) as first:
            pass
    with pytest.warns(DeprecationWarning):
        with runner.isolated_filesystem(temp_dir=str(tmp_path)) as second:
            pass

    assert first != second
    assert sorted(os.listdir(tmp_path)) == sorted(
        [os.path.basename(first), os.path.basename(second)]
    )


def test_isolated_filesystem_default_directory_is_removed_with_its_content():
    runner = CliRunner()
    cwd_before = os.getcwd()

    with pytest.warns(DeprecationWarning):
        with runner.isolated_filesystem() as directory:
            assert os.path.isdir(directory)
            assert os.path.realpath(os.getcwd()) == os.path.realpath(directory)
            os.mkdir("sub")
            with open(os.path.join("sub", "file.txt"), "w", encoding="utf-8") as f:
                f.write("content")
            assert os.path.exists(os.path.join(directory, "sub", "file.txt"))

    assert os.getcwd() == cwd_before
    assert not os.path.exists(directory)


def test_isolated_filesystem_restores_cwd_and_cleans_up_after_an_error(tmp_path):
    runner = CliRunner()
    cwd_before = os.getcwd()
    seen = []

    with pytest.warns(DeprecationWarning):
        with pytest.raises(RuntimeError, match="inside"):
            with runner.isolated_filesystem() as directory:
                seen.append(directory)
                raise RuntimeError("inside")

    assert os.getcwd() == cwd_before
    assert not os.path.exists(seen[0])

    with pytest.warns(DeprecationWarning):
        with pytest.raises(RuntimeError, match="inside"):
            with runner.isolated_filesystem(temp_dir=tmp_path) as directory:
                seen.append(directory)
                raise RuntimeError("inside")

    assert os.getcwd() == cwd_before
    assert os.path.isdir(seen[1])


def test_isolated_filesystem_with_invoke_writes_relative_files_inside(tmp_path):
    @click.command()
    @click.argument("name")
    def touch(name):
        with open(name, "w", encoding="utf-8") as stream:
            stream.write("made")
        click.echo(os.path.basename(os.getcwd()))

    runner = CliRunner()

    with pytest.warns(DeprecationWarning):
        with runner.isolated_filesystem(temp_dir=tmp_path) as directory:
            result = runner.invoke(touch, ["made.txt"])

    assert result.exception is None
    assert result.output == os.path.basename(directory) + "\n"
    assert os.listdir(directory) == ["made.txt"]
