> [!IMPORTANT]
> **This repository is a [*nanolized*](https://nanolize.github.io/nanolize-project-page/) rewrite of [`pallets/click`](https://github.com/pallets/click/tree/e38188e9e205005d5af5f9e59df51904c984586a)** (`e38188e9`).
> **−39.1% rewritten tokens** (`113,981 → 69,387`, excl. `uv.lock`) · **14 / 14 capabilities kept** (`scope=all`) · **102 / 102 frozen behavior checks pass** · **2 / 2 installation checks pass**
>
> 👉 **Read [`README_NANO.md`](README_NANO.md)** for full nanolization metrics, verification evidence, differences from upstream, and known gaps.
> The original upstream README is preserved below.

---

<div align="center"><img src="https://raw.githubusercontent.com/pallets/click/refs/heads/stable/docs/_static/click-name.svg" alt="" height="150"></div>

# Click

Click is a Python package for creating beautiful command line interfaces
in a composable way with as little code as necessary. It's the "Command
Line Interface Creation Kit". It's highly configurable but comes with
sensible defaults out of the box.

It aims to make the process of writing command line tools quick and fun
while also preventing any frustration caused by the inability to
implement an intended CLI API.

Click in three points:

-   Arbitrary nesting of commands
-   Automatic help page generation
-   Supports lazy loading of subcommands at runtime


## A Simple Example

```python
import click

@click.command()
@click.option("--count", default=1, help="Number of greetings.")
@click.option("--name", prompt="Your name", help="The person to greet.")
def hello(count, name):
    """Simple program that greets NAME for a total of COUNT times."""
    for _ in range(count):
        click.echo(f"Hello, {name}!")

if __name__ == '__main__':
    hello()
```

```
$ python hello.py --count=3
Your name: Click
Hello, Click!
Hello, Click!
Hello, Click!
```


## Donate

The Pallets organization develops and supports Click and other popular
packages. In order to grow the community of contributors and users, and
allow the maintainers to devote more time to the projects, [please
donate today][].

[please donate today]: https://palletsprojects.com/donate

## Contributing

See our [detailed contributing documentation][contrib] for many ways to
contribute, including reporting issues, requesting features, asking or answering
questions, and making PRs.

[contrib]: https://palletsprojects.com/contributing/
