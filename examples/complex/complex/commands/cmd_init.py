from complex.cli import pass_environment

import click


@click.command("init", short_help="Initializes a repo.")
@click.argument("path", required=False, type=click.Path(resolve_path=True))
@pass_environment
def cli(ctx, path):
    """Initializes a repository."""
    path = click.format_filename(ctx.home if path is None else path)
    ctx.log(f"Initialized the repository in {path}")
