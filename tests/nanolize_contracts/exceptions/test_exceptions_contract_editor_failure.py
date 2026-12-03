import sys

import pytest

import click


def test_editor_failure_exception(tmp_path):
    editor = f'"{sys.executable}" -c "import sys; sys.exit(1)"'
    target = str(tmp_path / "f.txt")
    with pytest.raises(click.ClickException, match="Editing failed") as info:
        click.edit(filename=target, editor=editor)
    assert info.value.format_message() == f"{editor}: Editing failed"
    assert str(info.value) == f"{editor}: Editing failed"
    assert info.value.exit_code == 1
