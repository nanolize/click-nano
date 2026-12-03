import io
import os
import pathlib
import sys

import pytest

import click

WINDOWS = sys.platform.startswith("win")
XDG_PLATFORM = not WINDOWS and sys.platform != "darwin"

needs_xdg = pytest.mark.skipif(
    not XDG_PLATFORM, reason="XDG_CONFIG_HOME is honored on other POSIX systems only."
)
needs_posix = pytest.mark.skipif(WINDOWS, reason="force_posix is for POSIX systems.")


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("foo.txt", "foo.txt"),
        ("/x/foo.txt", "/x/foo.txt"),
        ("rel/dir/foo.txt", "rel/dir/foo.txt"),
        (b"foo.txt", "foo.txt"),
        (b"/x/foo.txt", "/x/foo.txt"),
        ("", ""),
        (b"", ""),
        ("/x/sn☃w \xe9.txt", "/x/sn☃w \xe9.txt"),
        ("/x/�.txt", "/x/�.txt"),
    ],
)
def test_format_filename_keeps_full_name(filename, expected):
    rv = click.format_filename(filename)
    assert isinstance(rv, str)
    assert rv == expected


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("foo.txt", "foo.txt"),
        ("/x/foo.txt", "foo.txt"),
        ("/x/y/z/foo.txt", "foo.txt"),
        ("rel/foo.txt", "foo.txt"),
        (b"/x/foo.txt", "foo.txt"),
        ("/x/y/", ""),
        ("", ""),
        ("/x/�.txt", "�.txt"),
    ],
)
def test_format_filename_shorten_strips_leading_path(filename, expected):
    rv = click.format_filename(filename, shorten=True)
    assert isinstance(rv, str)
    assert rv == expected


def test_format_filename_shorten_false_is_the_default():
    assert click.format_filename("/x/foo.txt", False) == "/x/foo.txt"
    assert click.format_filename("/x/foo.txt", True) == "foo.txt"
    assert click.format_filename("/x/foo.txt") == "/x/foo.txt"


def test_format_filename_path_objects():
    path = pathlib.PurePosixPath("/x/y/foo.txt")
    assert click.format_filename(path) == "/x/y/foo.txt"
    assert click.format_filename(path, shorten=True) == "foo.txt"


def test_format_filename_bytes_path_object():
    class BytesPath:
        def __fspath__(self):
            return b"/x/foo.txt"

    assert click.format_filename(BytesPath()) == "/x/foo.txt"
    assert click.format_filename(BytesPath(), shorten=True) == "foo.txt"


def test_format_filename_replaces_surrogate_escapes():
    # The name of a file whose bytes could not be decoded, as os.listdir gives it.
    assert click.format_filename("/x/foo\udcff.txt") == "/x/foo�.txt"
    assert click.format_filename("/x/foo\udcff.txt", shorten=True) == "foo�.txt"
    assert click.format_filename("\udc80\udcfe") == "��"


def test_format_filename_result_can_be_echoed_strictly():
    raw = io.BytesIO()
    out = io.TextIOWrapper(raw, encoding="utf-8", errors="strict", newline="")
    click.echo(click.format_filename("bad\udcff.txt"), file=out)
    assert raw.getvalue() == b"bad\xef\xbf\xbd.txt\n"
    out.detach()


@pytest.mark.parametrize("value", [123, None, 1.5, ["a"]])
def test_format_filename_rejects_what_is_no_path(value):
    with pytest.raises(TypeError):
        click.format_filename(value)

    with pytest.raises(TypeError):
        click.format_filename(value, shorten=True)


@needs_xdg
def test_get_app_dir_uses_xdg_config_home(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    rv = click.get_app_dir("Foo Bar")
    assert isinstance(rv, str)
    assert rv == os.path.join(str(tmp_path), "foo-bar")


@needs_xdg
def test_get_app_dir_defaults_to_dot_config_in_home(monkeypatch, tmp_path):
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    assert click.get_app_dir("Foo Bar") == os.path.join(
        str(tmp_path), ".config", "foo-bar"
    )


@needs_xdg
def test_get_app_dir_follows_changes_of_the_environment(monkeypatch, tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    monkeypatch.setenv("HOME", str(tmp_path))

    monkeypatch.setenv("XDG_CONFIG_HOME", str(first))
    assert click.get_app_dir("app") == os.path.join(str(first), "app")

    monkeypatch.setenv("XDG_CONFIG_HOME", str(second))
    assert click.get_app_dir("app") == os.path.join(str(second), "app")

    monkeypatch.delenv("XDG_CONFIG_HOME")
    assert click.get_app_dir("app") == os.path.join(str(tmp_path), ".config", "app")

    # Asking for a folder creates nothing.
    assert os.listdir(tmp_path) == []


@needs_xdg
@pytest.mark.parametrize(
    ("app_name", "folder"),
    [
        ("Foo Bar", "foo-bar"),
        ("foo", "foo"),
        ("UPPER", "upper"),
        ("  My   App\tName\n", "my-app-name"),
        ("already-dashed", "already-dashed"),
        ("Dotted.Name_1", "dotted.name_1"),
        ("", ""),
    ],
)
def test_get_app_dir_posixifies_the_name(monkeypatch, tmp_path, app_name, folder):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert click.get_app_dir(app_name) == os.path.join(str(tmp_path), folder)


@needs_xdg
def test_get_app_dir_roaming_has_no_effect_outside_windows(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    expected = os.path.join(str(tmp_path), "foo-bar")
    assert click.get_app_dir("Foo Bar", roaming=True) == expected
    assert click.get_app_dir("Foo Bar", roaming=False) == expected
    assert click.get_app_dir("Foo Bar", False) == expected


@needs_posix
def test_get_app_dir_force_posix_uses_dot_folder_in_home(monkeypatch, tmp_path):
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))

    expected = os.path.join(str(home), ".foo-bar")
    assert click.get_app_dir("Foo Bar", force_posix=True) == expected
    assert click.get_app_dir("Foo Bar", False, True) == expected
    assert click.get_app_dir("x", force_posix=True) == os.path.join(str(home), ".x")
