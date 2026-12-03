import os
import stat
import sys

import pytest

import click
from click.testing import CliRunner

WIN = sys.platform.startswith("win")


@pytest.fixture(scope="function")
def runner(request):
    return CliRunner()


@pytest.mark.skipif(WIN, reason="os.chmod() is not fully supported on Windows.")
@pytest.mark.parametrize("permissions", [0o400, 0o444, 0o600, 0o644])
def test_open_file_atomic_permissions_existing_file(runner, tmp_path, permissions):
    existing = tmp_path / "existing.txt"
    existing.write_text("content")
    os.chmod(existing, permissions)

    @click.command()
    @click.argument("filename")
    def cli(filename):
        click.open_file(filename, "w", atomic=True).close()

    result = runner.invoke(cli, [str(existing)])
    assert result.exception is None
    assert stat.S_IMODE(os.stat(existing).st_mode) == permissions


@pytest.mark.skipif(WIN, reason="os.stat() is not fully supported on Windows.")
def test_open_file_atomic_permissions_new_file(runner, tmp_path):
    @click.command()
    @click.argument("filename")
    def cli(filename):
        click.open_file(filename, "w", atomic=True).close()

    # Create a test file to get the expected permissions for new files
    # according to the current umask.
    probe = tmp_path / "test.txt"
    with open(probe, "w"):
        pass
    permissions = stat.S_IMODE(os.stat(probe).st_mode)

    new = tmp_path / "new.txt"
    result = runner.invoke(cli, [str(new)])
    assert result.exception is None
    assert stat.S_IMODE(os.stat(new).st_mode) == permissions
