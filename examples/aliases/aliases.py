import configparser
import os

import click


class Config:
    def __init__(self):
        self.path = os.getcwd()
        self.aliases = {}

    def add_alias(self, alias, cmd):
        self.aliases[alias] = cmd

    def read_config(self, filename):
        parser = configparser.RawConfigParser()
        parser.read([filename])

        if parser.has_section("aliases"):
            self.aliases.update(parser.items("aliases"))

    def write_config(self, filename):
        parser = configparser.RawConfigParser()
        parser["aliases"] = self.aliases

        with open(filename, "wb") as file:
            parser.write(file)


pass_config = click.make_pass_decorator(Config, ensure=True)


class AliasedGroup(click.Group):
    """Finds a command by its name, by an alias from the config file, or by
    an unambiguous prefix of its name.
    """

    def get_command(self, ctx, cmd_name):
        rv = super().get_command(ctx, cmd_name)

        if rv is not None:
            return rv

        aliases = ctx.ensure_object(Config).aliases

        if cmd_name in aliases:
            return super().get_command(ctx, aliases[cmd_name])

        prefix = cmd_name.lower()
        matches = [x for x in self.list_commands(ctx) if x.lower().startswith(prefix)]

        if len(matches) > 1:
            ctx.fail(f"Too many matches: {', '.join(sorted(matches))}")

        return super().get_command(ctx, matches[0]) if matches else None

    def resolve_command(self, ctx, args):
        # The command's own name, never the alias it was found by.
        _, cmd, args = super().resolve_command(ctx, args)
        return cmd.name, cmd, args


def read_config(ctx, param, value):
    # A callback, so that the aliases are loaded even when the group itself
    # never runs.
    if value is None:
        value = os.path.join(os.path.dirname(__file__), "aliases.ini")

    ctx.ensure_object(Config).read_config(value)
    return value


@click.command(cls=AliasedGroup)
@click.option(
    "--config",
    type=click.Path(exists=True, dir_okay=False),
    callback=read_config,
    expose_value=False,
    help="The config file to use instead of the default.",
)
def cli():
    """An example application that supports aliases."""


@cli.command()
def push():
    """Pushes changes."""
    click.echo("Push")


@cli.command()
def pull():
    """Pulls changes."""
    click.echo("Pull")


@cli.command()
def clone():
    """Clones a repository."""
    click.echo("Clone")


@cli.command()
def commit():
    """Commits pending changes."""
    click.echo("Commit")


@cli.command()
@pass_config
def status(config):
    """Shows the status."""
    click.echo(f"Status for {config.path}")


@cli.command()
@pass_config
@click.argument("alias_", metavar="ALIAS", type=click.STRING)
@click.argument("cmd", type=click.STRING)
@click.option(
    "--config_file", type=click.Path(exists=True, dir_okay=False), default="aliases.ini"
)
def alias(config, alias_, cmd, config_file):
    """Adds an alias to the specified configuration file."""
    config.add_alias(alias_, cmd)
    config.write_config(config_file)
    click.echo(f"Added '{alias_}' as alias for '{cmd}'")
