import os
import pathlib

import pytest

import click
from click.testing import CliRunner


def test_open_file_reads_text_by_default(tmp_path):
    path = tmp_path / "hello.txt"
    path.write_text("Cool stuff\nmore\n", encoding="utf-8")

    with click.open_file(str(path)) as f:
        assert f.read() == "Cool stuff\nmore\n"

    assert f.closed is True


def test_open_file_accepts_path_objects(tmp_path):
    path = tmp_path / "hello.txt"
    path.write_text("from a path", encoding="utf-8")

    with click.open_file(path) as f:
        assert f.read() == "from a path"

    assert f.closed is True


def test_open_file_empty_file(tmp_path):
    path = tmp_path / "empty.txt"
    path.write_bytes(b"")

    with click.open_file(path) as f:
        assert f.read() == ""

    with click.open_file(path, "rb") as f:
        assert f.read() == b""


def test_open_file_binary_read_and_write(tmp_path):
    path = tmp_path / "data.bin"

    with click.open_file(path, "wb") as f:
        f.write(b"\x00\xff\r\n")

    assert path.read_bytes() == b"\x00\xff\r\n"

    with click.open_file(path, "rb") as f:
        assert f.read() == b"\x00\xff\r\n"


def test_open_file_write_then_append(tmp_path):
    path = tmp_path / "out.txt"

    with click.open_file(path, "w", encoding="utf-8") as f:
        f.write("one")

    with click.open_file(path, "a", encoding="utf-8") as f:
        f.write("two")

    assert path.read_bytes() == b"onetwo"

    # Opening for writing again truncates what was there.
    with click.open_file(path, "w", encoding="utf-8") as f:
        f.write("3")

    assert path.read_bytes() == b"3"


def test_open_file_encoding_is_used_for_writing_and_reading(tmp_path):
    path = tmp_path / "enc.txt"

    with click.open_file(path, "w", encoding="utf-16-le") as f:
        f.write("h\xe9")

    assert path.read_bytes() == b"h\x00\xe9\x00"

    with click.open_file(path, encoding="utf-16-le") as f:
        assert f.read() == "h\xe9"

    with click.open_file(path, encoding="latin-1") as f:
        assert f.read() == "h\x00\xe9\x00"


def test_open_file_errors_modes_on_invalid_bytes(tmp_path):
    path = tmp_path / "bad.txt"
    path.write_bytes(b"a\xffb")

    with click.open_file(path, encoding="utf-8", errors="replace") as f:
        assert f.read() == "a�b"

    with click.open_file(path, encoding="utf-8", errors="ignore") as f:
        assert f.read() == "ab"

    # The default is strict.
    with click.open_file(path, encoding="utf-8") as f:
        with pytest.raises(UnicodeDecodeError):
            f.read()


def test_open_file_missing_file_raises_os_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        click.open_file(str(tmp_path / "missing.txt"))


def test_open_file_exclusive_mode_refuses_existing_file(tmp_path):
    path = tmp_path / "there.txt"
    path.write_bytes(b"keep")

    with pytest.raises(FileExistsError):
        click.open_file(path, "x")

    assert path.read_bytes() == b"keep"


def test_open_file_lazy_write_creates_file_on_first_use(tmp_path):
    path = tmp_path / "lazy.txt"

    f = click.open_file(str(path), "w", encoding="utf-8", lazy=True)
    assert not path.exists()
    assert f.name == str(path)
    assert f.mode == "w"

    f.write("x")
    assert path.exists()
    f.write("y")
    f.close()
    assert path.read_bytes() == b"xy"


def test_open_file_lazy_write_never_used_creates_nothing(tmp_path):
    path = tmp_path / "unused.txt"

    with click.open_file(path, "w", lazy=True):
        pass

    assert not path.exists()
    assert os.listdir(tmp_path) == []


def test_open_file_lazy_write_keeps_existing_content_until_used(tmp_path):
    path = tmp_path / "old.txt"
    path.write_bytes(b"old")

    f = click.open_file(path, "w", encoding="utf-8", lazy=True)
    assert path.read_bytes() == b"old"

    with f:
        f.write("new")

    assert path.read_bytes() == b"new"


def test_open_file_lazy_read_missing_file_fails_early(tmp_path):
    with pytest.raises(FileNotFoundError):
        click.open_file(str(tmp_path / "missing.txt"), lazy=True)


def test_open_file_lazy_read_and_iterate(tmp_path):
    path = tmp_path / "lines.txt"
    path.write_bytes(b"a\nb\n")

    with click.open_file(path, encoding="utf-8", lazy=True) as f:
        assert list(f) == ["a\n", "b\n"]
        # The file stays the same open file: it is at its end now.
        assert f.read() == ""

    assert f.closed is True

    with click.open_file(path, "rb", lazy=True) as f:
        assert f.read() == b"a\nb\n"


def test_open_file_lazy_write_failure_is_a_file_error(tmp_path):
    path = str(tmp_path / "nodir" / "x.txt")

    # Nothing is checked for a file to write until it is used.
    f = click.open_file(path, "w", lazy=True)

    with pytest.raises(click.FileError) as exc_info:
        f.write("x")

    assert isinstance(exc_info.value, click.ClickException)
    assert exc_info.value.format_message().startswith(
        f"Could not open file '{path}': "
    )
    assert isinstance(exc_info.value.__cause__, FileNotFoundError)
    assert not os.path.exists(os.path.dirname(path))


def test_open_file_atomic_replaces_target_only_on_close(tmp_path):
    path = tmp_path / "at.txt"
    path.write_bytes(b"old")

    f = click.open_file(str(path), "w", encoding="utf-8", atomic=True)
    f.write("new")
    f.flush()

    # The target is untouched while a second file in its directory is written.
    assert path.read_bytes() == b"old"
    assert len(os.listdir(tmp_path)) == 2
    assert f.name == os.path.realpath(path)
    assert f.closed is False

    f.close()
    assert path.read_bytes() == b"new"
    assert os.listdir(tmp_path) == ["at.txt"]
    assert f.closed is True

    # Closing a second time changes nothing.
    f.close()
    assert path.read_bytes() == b"new"
    assert os.listdir(tmp_path) == ["at.txt"]


def test_open_file_atomic_creates_new_file_in_with_block(tmp_path):
    path = tmp_path / "new.txt"

    with click.open_file(path, "w", encoding="utf-8", atomic=True) as f:
        f.write("ctx")
        assert not path.exists()

    assert f.closed is True
    assert path.read_bytes() == b"ctx"
    assert os.listdir(tmp_path) == ["new.txt"]


def test_open_file_atomic_binary(tmp_path):
    path = tmp_path / "at.bin"

    with click.open_file(path, "wb", atomic=True) as f:
        f.write(b"\x00\xff")

    assert path.read_bytes() == b"\x00\xff"
    assert os.listdir(tmp_path) == ["at.bin"]


def test_open_file_atomic_without_writing_leaves_empty_target(tmp_path):
    path = tmp_path / "at.txt"
    path.write_bytes(b"old")

    click.open_file(path, "w", atomic=True).close()

    assert path.read_bytes() == b""
    assert os.listdir(tmp_path) == ["at.txt"]


@pytest.mark.parametrize(
    ("mode", "message"),
    [
        (
            "a",
            "Appending to an existing file is not supported, because that"
            " would involve an expensive `copy`-operation to a temporary"
            " file. Open the file in normal `w`-mode and copy explicitly"
            " if that's what you're after.",
        ),
        ("x", "Use the `overwrite`-parameter instead."),
        ("r", "Atomic writes only make sense with `w`-mode."),
        ("rb", "Atomic writes only make sense with `w`-mode."),
    ],
)
def test_open_file_atomic_rejects_other_modes(tmp_path, mode, message):
    path = tmp_path / "at.txt"
    path.write_bytes(b"old")

    with pytest.raises(ValueError) as exc_info:
        click.open_file(path, mode, atomic=True)

    assert str(exc_info.value) == message
    assert path.read_bytes() == b"old"
    assert os.listdir(tmp_path) == ["at.txt"]


def test_open_file_lazy_and_atomic_together(tmp_path):
    path = tmp_path / "at.txt"
    path.write_bytes(b"old")

    f = click.open_file(path, "w", encoding="utf-8", lazy=True, atomic=True)
    assert os.listdir(tmp_path) == ["at.txt"]

    f.write("la")
    f.flush()
    assert path.read_bytes() == b"old"
    assert len(os.listdir(tmp_path)) == 2

    f.close()
    assert path.read_bytes() == b"la"
    assert os.listdir(tmp_path) == ["at.txt"]


def test_open_file_dash_reads_standard_input():
    @click.command()
    def cli():
        with click.open_file("-") as f:
            click.echo(f.read().upper())

        click.echo("meep")

    result = CliRunner().invoke(cli, [], input="foobar")
    assert result.exception is None
    assert result.output == "FOOBAR\nmeep\n"


def test_open_file_dash_reads_standard_input_as_bytes():
    @click.command()
    def cli():
        with click.open_file("-", "rb") as f:
            data = f.read()

        click.echo(repr(data))

    result = CliRunner().invoke(cli, [], input=b"\x00\xffz")
    assert result.exception is None
    assert result.output == "b'\\x00\\xffz'\n"


def test_open_file_dash_writes_standard_output_and_keeps_it_open():
    @click.command()
    def cli():
        with click.open_file("-", "w") as f:
            f.write("first\n")
            f.flush()

        # Leaving the block did not close standard output.
        with click.open_file("-", "w") as f:
            f.write("second\n")
            f.flush()

        with click.open_file("-", "wb") as f:
            f.write(b"\xf6\n")
            f.flush()

        with click.open_file("-", "a") as f:
            f.write("appended\n")
            f.flush()

        click.echo("meep")

    result = CliRunner().invoke(cli, [])
    assert result.exception is None
    # The text writes pass through the runner's text stream: normalise the line
    # endings of the platform before comparing the bytes.
    assert (
        result.stdout_bytes.replace(b"\r\n", b"\n")
        == b"first\nsecond\n\xf6\nappended\nmeep\n"
    )


def test_open_file_dash_ignores_lazy_and_atomic():
    @click.command()
    def cli():
        with click.open_file("-", "w", lazy=True) as f:
            f.write("lazy\n")
            f.flush()

        with click.open_file("-", "w", atomic=True) as f:
            f.write("atomic\n")
            f.flush()

        with click.open_file("-", lazy=True) as f:
            click.echo(f.read())

        click.echo("meep")

    result = CliRunner().invoke(cli, [], input="in")
    assert result.exception is None
    assert result.output == "lazy\natomic\nin\nmeep\n"


def test_open_file_dash_as_path_object():
    @click.command()
    def cli():
        with click.open_file(pathlib.Path("-")) as f:
            click.echo(f.read())

    result = CliRunner().invoke(cli, [], input="value")
    assert result.exception is None
    assert result.output == "value\n"


def test_open_file_dash_iterates_lines_of_standard_input():
    @click.command()
    def cli():
        with click.open_file("-") as f:
            for line in f:
                click.echo(line.rstrip("\n")[::-1])

    result = CliRunner().invoke(cli, [], input="ab\ncd\n")
    assert result.exception is None
    assert result.output == "ba\ndc\n"


def test_open_file_dash_errors_mode_applies_to_standard_input():
    @click.command()
    def cli():
        with click.open_file("-", encoding="utf-8", errors="ignore") as f:
            click.echo(f.read())

        click.echo("meep")

    result = CliRunner().invoke(cli, [], input=b"a\xffb")
    assert result.exception is None
    assert result.output == "ab\nmeep\n"
