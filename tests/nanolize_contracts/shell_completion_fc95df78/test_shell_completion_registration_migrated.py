"""Registering further shells with ``add_completion_class``.

These stand for the three ``test_add_completion_class*`` tests of
``tests/test_shell_completion.py``. The originals look a shell up in the
module's private table. Here the same facts are read the way a user sees
them: ``shell_complete`` returns ``1`` and prints nothing for a shell that
is not available, and returns ``0`` and prints the registered class's
source for one that is.

The originals empty and restore the private table around each test, so all
three could register ``mysh``. No public call takes a shell out again, so
each test here registers a name of its own. The names hold no underscore:
an instruction is split at its first underscore into shell and action.
"""

from click.core import Command
from click.shell_completion import add_completion_class
from click.shell_completion import shell_complete
from click.shell_completion import ShellComplete


def source_status(shell):
    """Status of the ``<shell>_source`` instruction for a small command."""
    return shell_complete(Command("cli"), {}, "cli", "_CLI_COMPLETE", f"{shell}_source")


def test_add_completion_class(capsys):
    # At first, "mysh" is not in available shells
    assert source_status("mysh") == 1

    class MyshComplete(ShellComplete):
        name = "mysh"
        source_template = "dummy source"

    # "mysh" still not in available shells because it is not registered
    assert source_status("mysh") == 1
    assert capsys.readouterr().out == ""

    # Adding a completion class should return that class
    assert add_completion_class(MyshComplete) is MyshComplete

    # Now, "mysh" is finally in available shells
    assert source_status("mysh") == 0
    # ... and it is MyshComplete that answers for it
    assert capsys.readouterr().out == "dummy source"


def test_add_completion_class_with_name(capsys):
    # At first, "myshnamed" is not in available shells
    assert source_status("myshnamed") == 1
    assert source_status("notmyshnamed") == 1

    class MyshComplete(ShellComplete):
        name = "notmyshnamed"
        source_template = "dummy source"

    # "myshnamed" and "notmyshnamed" are still not in available shells
    # because it is not registered yet
    assert source_status("myshnamed") == 1
    assert source_status("notmyshnamed") == 1
    assert capsys.readouterr().out == ""

    # Adding a completion class should return that class.
    # Because we are using the "name" parameter, the name isn't taken
    # from the class.
    assert add_completion_class(MyshComplete, name="myshnamed") is MyshComplete

    # Now, "myshnamed" is finally in available shells
    assert source_status("myshnamed") == 0
    assert capsys.readouterr().out == "dummy source"
    assert source_status("notmyshnamed") == 1
    assert capsys.readouterr().out == ""


def test_add_completion_class_decorator(capsys):
    # At first, "myshdecorated" is not in available shells
    assert source_status("myshdecorated") == 1
    assert capsys.readouterr().out == ""

    @add_completion_class
    class MyshComplete(ShellComplete):
        name = "myshdecorated"
        source_template = "dummy source"

    # Using `add_completion_class` as a decorator adds the new shell immediately
    assert source_status("myshdecorated") == 0
    assert capsys.readouterr().out == "dummy source"
    # The decorator hands the class back, so the name is still bound to it.
    assert issubclass(MyshComplete, ShellComplete)
    assert MyshComplete.name == "myshdecorated"
