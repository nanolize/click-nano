import math
import random
import time

import click


@click.group()
def cli():
    """This script showcases different terminal UI helpers in Click."""


@cli.command()
def colordemo():
    """Demonstrates ANSI color support."""
    for color in "red", "green", "blue":
        click.secho(f"I am colored {color}", fg=color)
        click.secho(f"I am background colored {color}", bg=color)


@cli.command()
def pager():
    """Demonstrates using the pager."""
    lines = (f"{click.style(str(x), fg='green')}. Hello World!" for x in range(200))
    click.echo_via_pager("\n".join(lines))


@cli.command()
@click.option(
    "--count",
    default=8000,
    type=click.IntRange(1, 100000),
    help="The number of items to process.",
)
def progress(count):
    """Demonstrates the progress bar."""
    items = range(count)

    def process_slowly(item):
        time.sleep(0.002 * random.random())

    def process_all(bar):
        with bar:
            for item in bar:
                process_slowly(item)

    process_all(
        click.progressbar(
            items, label="Processing accounts", fill_char=click.style("#", fg="green")
        )
    )

    def show_item(item):
        if item is not None:
            return f"Item #{item}"

    # A generator has no length, so this bar cannot show a percentage.
    process_all(
        click.progressbar(
            (item for item in items if random.random() > 0.3),
            label="Committing transaction",
            fill_char=click.style("#", fg="yellow"),
            item_show_func=show_item,
        )
    )
    process_all(
        click.progressbar(
            length=count,
            label="Counting",
            bar_template="%(label)s  %(bar)s | %(info)s",
            fill_char=click.style("█", fg="cyan"),
            empty_char=" ",
        )
    )
    process_all(
        click.progressbar(
            length=count,
            width=0,
            show_percent=False,
            show_eta=False,
            fill_char=click.style("#", fg="magenta"),
        )
    )

    # Steps of growing size, reported with update().
    steps = [math.exp(x * 1.0 / 20) - 1 for x in range(20)]

    with click.progressbar(
        length=int(sum(steps)),
        show_percent=False,
        label="Slowing progress bar",
        fill_char=click.style("█", fg="green"),
    ) as bar:
        for step in steps:
            time.sleep(step)
            bar.update(step)


@cli.command()
@click.argument("url")
def open(url):
    """Opens a file or URL In the default application."""
    click.launch(url)


@cli.command()
@click.argument("url")
def locate(url):
    """Opens a file or URL In the default application."""
    click.launch(url, locate=True)


@cli.command()
def edit():
    """Opens an editor with some text in it."""
    marker = "# Everything below is ignored\n"
    message = click.edit(f"\n\n{marker}")

    if message is None:
        click.echo("You did not enter anything!")
        return

    msg = message.split(marker, 1)[0].rstrip("\n")
    click.echo(f"Message:\n{msg}" if msg else "Empty message!")


@cli.command()
def clear():
    """Clears the entire screen."""
    click.clear()


@cli.command()
def pause():
    """Waits for the user to press a button."""
    click.pause()


@cli.command()
def menu():
    """Shows a simple menu."""
    # Per menu: what to show, and where each key leads (None quits).
    menus = {
        "main": ("Main menu:\n  d: debug menu\n  q: quit", {"d": "debug", "q": None}),
        "debug": ("Debug menu\n  b: back", {"b": "main"}),
    }
    current = "main"

    while current:
        text, keys = menus[current]
        click.echo(text)
        char = click.getchar()

        if char in keys:
            current = keys[char]
        else:
            click.echo("Invalid input")
