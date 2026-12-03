import importlib
import os
import sys

import click

CONTEXT_SETTINGS = dict(auto_envvar_prefix="COMPLEX")


class Environment:
    def __init__(self):
        self.verbose = False
        self.home = os.getcwd()

    def log(self, msg, *args):
        """Logs a %-formatted message to stderr."""
        click.echo(msg % args if args else msg, file=sys.stderr)

    def vlog(self, msg, *args):
        if self.verbose:
            self.log(msg, *args)


pass_environment = click.make_pass_decorator(Environment, ensure=True)
cmd_folder = os.path.abspath(os.path.join(os.path.dirname(__file__), "commands"))


class ComplexCLI(click.Group):
    """Each commands/cmd_NAME.py module provides the command NAME as ``cli``."""

    def list_commands(self, ctx):
        return sorted(
            filename[4:-3]
            for filename in os.listdir(cmd_folder)
            if filename.endswith(".py") and filename.startswith("cmd_")
        )

    def get_command(self, ctx, name):
        try:
            return importlib.import_module(f"complex.commands.cmd_{name}").cli
        except ImportError:
            return None


@click.command(cls=ComplexCLI, context_settings=CONTEXT_SETTINGS)
@click.option(
    "--home",
    type=click.Path(exists=True, file_okay=False, resolve_path=True),
    help="Changes the folder to operate on.",
)
@click.option("-v", "--verbose", is_flag=True, help="Enables verbose mode.")
@pass_environment
def cli(ctx, verbose, home):
    """A complex command line interface."""
    ctx.verbose = verbose

    if home is not None:
        ctx.home = home
