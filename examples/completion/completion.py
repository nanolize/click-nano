import os

import click
from click.shell_completion import CompletionItem


@click.group()
def cli():
    pass


@cli.command()
@click.option("--dir", type=click.Path(file_okay=False))
def ls(dir):
    click.echo("\n".join(os.listdir(dir)))


def get_env_vars(ctx, param, incomplete):
    # Plain strings are short for CompletionItem(value).
    return [name for name in os.environ if incomplete in name]


@cli.command(help="A command to print environment variables")
@click.argument("envvar", shell_complete=get_env_vars)
def show_env(envvar):
    click.echo(f"Environment variable: {envvar}")
    click.echo(f"Value: {os.environ[envvar]}")


@cli.group(help="A group that holds a subcommand")
def group():
    pass


USERS = {"bob": "butcher", "alice": "baker", "jerry": "candlestick maker"}


def list_users(ctx, param, incomplete):
    # Items can carry a help text, and may be matched on it as well.
    return [
        CompletionItem(name, help=trade)
        for name, trade in USERS.items()
        if incomplete in name or incomplete in trade
    ]


@group.command(help="Choose a user")
@click.argument("user", shell_complete=list_users)
def select_user(user):
    click.echo(f"Chosen user is {user}")


cli.add_command(group)
