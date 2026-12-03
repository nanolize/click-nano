import io
import os

import click
from click.testing import CliRunner


class TtyStringIO(io.StringIO):
    def isatty(self):
        return True


def scenario_echo_osc_title_sequence_to_plain_file():
    f = io.StringIO()
    click.echo("\x1b]0;title\x07text\x1b[0m", file=f)
    return f.getvalue()



def scenario_echo_escape_without_bracket_to_plain_file():
    f = io.StringIO()
    click.echo("\x1bcreset \x1b(B \x1b[", file=f, nl=False)
    return f.getvalue()



def scenario_echo_csi_with_intermediate_bytes_to_plain_file():
    f = io.StringIO()
    click.echo("a\x1b[1 qb\x1b[>0cc\x1b[!pd", file=f, nl=False)
    return f.getvalue()



def scenario_echo_unterminated_csi_at_end_of_text():
    f = io.StringIO()
    click.echo("tail\x1b[31", file=f)
    return f.getvalue()



def scenario_echo_styled_text_to_terminal_file():
    f = TtyStringIO()
    click.echo(click.style("ok", fg="green", bold=True), file=f)
    return f.getvalue()



def scenario_echo_styled_text_to_plain_file():
    f = io.StringIO()
    click.echo(click.style("ok", fg="green", bold=True), file=f)
    return f.getvalue()



def scenario_echo_none_with_nl_false_to_bytes_io():
    f = io.BytesIO()
    click.echo(None, file=f, nl=False)
    return f.getvalue()



def scenario_echo_memoryview_to_string_io():
    f = io.StringIO()
    click.echo(memoryview(b"ab"), file=f, nl=False)
    return f.getvalue()[:8]



def scenario_echo_text_printed_to_stdout_and_stderr():
    click.echo("out line")
    click.echo("err line", err=True)
    click.echo(42, nl=False)
    click.echo(None)
    click.echo("no newline", err=True, nl=False)


def scenario_echo_bytes_in_cli_runner_output():
    @click.command()
    def cli():
        click.echo(b"\xf6")
        click.echo("text", err=True)
        click.echo(bytearray(b"\x1b[31mx\x1b[39m"), nl=False)

    result = CliRunner().invoke(cli, [])
    return [result.stdout_bytes, result.stderr_bytes, result.exit_code]



def scenario_open_file_lazy_directory_for_writing(tmp_path):
    f = click.open_file(tmp_path, "w", lazy=True)
    prefix = "Could not open file " + repr(str(tmp_path)) + ": "
    try:
        f.write("x")
    except click.ClickException as e:
        return [type(e).__name__, e.format_message().startswith(prefix)]
    return "written"


def scenario_open_file_atomic_append_binary(tmp_path):
    click.open_file(tmp_path / "f.bin", "ab", atomic=True)



def scenario_open_file_atomic_read_plus(tmp_path):
    click.open_file(tmp_path / "f.txt", "r+", atomic=True)



def scenario_open_file_atomic_write_plus_roundtrip(tmp_path):
    path = tmp_path / "f.txt"
    with click.open_file(path, "w+", encoding="utf-8", atomic=True) as f:
        f.write("abc")
        f.seek(0)
        seen = f.read()
    return [seen, path.read_bytes(), sorted(os.listdir(tmp_path))]



def scenario_open_file_atomic_error_inside_with_block(tmp_path):
    path = tmp_path / "f.txt"
    path.write_bytes(b"old")
    try:
        with click.open_file(path, "w", encoding="utf-8", atomic=True) as f:
            f.write("partial")
            raise RuntimeError("stop")
    except RuntimeError:
        pass
    return [path.read_bytes(), sorted(os.listdir(tmp_path))]



def scenario_open_file_lazy_closed_twice_then_written(tmp_path):
    path = tmp_path / "f.txt"
    f = click.open_file(path, "w", encoding="utf-8", lazy=True)
    f.write("a")
    f.close()
    f.close()
    try:
        f.write("b")
    except ValueError as e:
        return [type(e).__name__, path.read_bytes()]
    return ["written", path.read_bytes()]



def scenario_open_file_lazy_newline_handling(tmp_path):
    path = tmp_path / "f.txt"
    path.write_bytes(b"a\r\nb\rc\n")
    with click.open_file(path, encoding="utf-8", lazy=True) as f:
        return f.readlines()



def scenario_open_file_dash_read_twice_in_cli_runner():
    @click.command()
    def cli():
        with click.open_file("-") as f:
            first = f.readline()
        with click.open_file("-") as f:
            rest = f.read()
        click.echo(repr([first, rest]))

    result = CliRunner().invoke(cli, [], input="one\ntwo\nthree\n")
    return [result.output, result.exit_code]



def scenario_open_file_dash_ascii_replace_invalid_input_in_cli_runner():
    @click.command()
    def cli():
        with click.open_file("-", encoding="ascii", errors="replace") as f:
            click.echo(f.read())

    result = CliRunner().invoke(cli, [], input=b"a\xffb")
    return [result.output, result.exit_code]



def scenario_format_filename_backslash_and_spaces():
    return [
        click.format_filename("C:\\dir\\my file.txt"),
        click.format_filename("  spaced name  ", shorten=True),
        click.format_filename("/x/.hidden", shorten=True),
        click.format_filename("/", shorten=True),
        click.format_filename(".", shorten=True),
    ]



def scenario_format_filename_mixed_surrogates_shortened():
    return click.format_filename("/d\udcff/n\udc80\u00e9\udcffm.txt", shorten=True)
