import io
import sys

import click


def test_prompt_and_confirm_write_to_chosen_stream(capfd):
    saved = (sys.stdin, sys.stdout)

    def emulate_input(text):
        """Emulate keyboard input."""
        sys.stdin = io.StringIO(text)

    try:
        click.echo("Echo to standard output")
        out, err = capfd.readouterr()
        assert out == "Echo to standard output\n"
        assert err == ""

        click.echo("Echo to standard error", err=True)
        out, err = capfd.readouterr()
        assert out == ""
        assert err == "Echo to standard error\n"

        emulate_input("asdlkj\n")
        click.prompt("Prompt to stdin")
        out, err = capfd.readouterr()
        assert out == "Prompt to stdin: "
        assert err == ""

        emulate_input("asdlkj\n")
        click.prompt("Prompt to stdin with no suffix", prompt_suffix="")
        out, err = capfd.readouterr()
        assert out == "Prompt to stdin with no suffix"
        assert err == ""

        emulate_input("asdlkj\n")
        click.prompt("Prompt to stderr", err=True)
        out, err = capfd.readouterr()
        assert out == ""
        assert err == "Prompt to stderr: "

        emulate_input("asdlkj\n")
        click.prompt("Prompt to stderr with no suffix", prompt_suffix="", err=True)
        out, err = capfd.readouterr()
        assert out == ""
        assert err == "Prompt to stderr with no suffix"

        emulate_input("y\n")
        click.confirm("Prompt to stdin")
        out, err = capfd.readouterr()
        assert out == "Prompt to stdin [y/N]: "
        assert err == ""

        emulate_input("y\n")
        click.confirm("Prompt to stdin with no suffix", prompt_suffix="")
        out, err = capfd.readouterr()
        assert out == "Prompt to stdin with no suffix [y/N]"
        assert err == ""

        emulate_input("y\n")
        click.confirm("Prompt to stderr", err=True)
        out, err = capfd.readouterr()
        assert out == ""
        assert err == "Prompt to stderr [y/N]: "

        emulate_input("y\n")
        click.confirm("Prompt to stderr with no suffix", prompt_suffix="", err=True)
        out, err = capfd.readouterr()
        assert out == ""
        assert err == "Prompt to stderr with no suffix [y/N]"
    finally:
        sys.stdin, sys.stdout = saved
