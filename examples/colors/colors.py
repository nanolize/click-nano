import click

_base = ("black", "red", "green", "yellow", "blue", "magenta", "cyan", "white")
all_colors = _base + tuple(f"bright_{color}" for color in _base)


@click.command()
def cli():
    """This script prints some colors. It will also automatically remove
    all ANSI styles if data is piped into a file.

    Give it a try!
    """
    for text, styles in (
        ("I am colored {}", {}),
        ("I am colored {} and bold", {"bold": True}),
        ("I am reverse colored {}", {"reverse": True}),
    ):
        for color in all_colors:
            click.secho(text.format(color), fg=color, **styles)

    click.secho("I am blinking", blink=True)
    click.secho("I am underlined", underline=True)
