import pytest

import click


def test_editor_nonexistent_exception(tmp_path):
    editor = "nanolize-editor-that-does-not-exist"
    target = str(tmp_path / "f.txt")
    with pytest.raises(click.ClickException, match="Editing failed") as info:
        click.edit(filename=target, editor=editor)
    cause = info.value.__context__
    assert isinstance(cause, FileNotFoundError)
    assert info.value.format_message() == f"{editor}: Editing failed: {cause}"
    assert str(info.value) == f"{editor}: Editing failed: {cause}"
    assert info.value.exit_code == 1
