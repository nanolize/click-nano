<p>
  <img src="https://raw.githubusercontent.com/pallets/click/e38188e9e205005d5af5f9e59df51904c984586a/docs/_static/click-name.svg" alt="Click" height="120" />
</p>

# click-nano

[![nanolized by nanolize](https://img.shields.io/badge/nanolized_by-nanolize-76B900?style=flat&labelColor=050607)](https://nvlabs.github.io/nanolize/)
[![Upstream](https://img.shields.io/badge/upstream-pallets%2Fclick%40e38188e9-050607?style=flat&labelColor=16181B)](https://github.com/pallets/click/tree/e38188e9e205005d5af5f9e59df51904c984586a)
[![Rewritten Tokens](https://img.shields.io/badge/rewritten_tokens-%E2%88%9239.1%25-76B900?style=flat&labelColor=050607)](#2-size--scope-breakdown)
[![Behavior Checks](https://img.shields.io/badge/behavior_checks-102%2F102_pass-76B900?style=flat&labelColor=050607)](#3-verification--benchmarks)
[![License](https://img.shields.io/badge/license-BSD--3--Clause-4C7614?style=flat&labelColor=050607)](LICENSE.txt)

A [*nanolize*](https://nvlabs.github.io/nanolize/) rewrite of [`pallets/click`](https://github.com/pallets/click/tree/e38188e9e205005d5af5f9e59df51904c984586a) at commit `e38188e9` — **39.1% fewer rewritten tokens** (`113,981 → 69,387`, excluding `uv.lock`; `−31.1%` code lines), keeping all **14 / 14 capabilities** and passing all **102 / 102 frozen behavior checks** (`3,178` test cases) and **2 / 2 installation checks**.

> The original upstream README is preserved in [`README.md`](README.md). To inspect the exact rewrite diff against the upstream snapshot, run `git diff f1b5045d c47af700` (the upstream snapshot and the rewrite, the first two commits of this repository).

---

## 1. Nanolization Summary

| Field | Value |
|---|---|
| **Upstream Repository** | [`pallets/click`](https://github.com/pallets/click) |
| **Base Commit** | [`e38188e9e205005d5af5f9e59df51904c984586a`](https://github.com/pallets/click/tree/e38188e9e205005d5af5f9e59df51904c984586a) (`e38188e9`) |
| **License** | BSD 3-Clause License ([`LICENSE.txt`](LICENSE.txt)) |
| **Domain / Language** | Composable command-line interface creation kit · Python (`>=3.11`) |
| **Scope** | `all` — **14 / 14** capabilities retained (`14` accounted/verified; note `windows-console` internal capability rewritten under `untested=rewrite`; `0` dropped) |
| **Rewritten Code Size (unified, excl. `uv.lock`)** | `113,981 → 69,387` tokens (**−39.1%**, 60.88% retained; source `68,491`, config `896`) · `13,913 → 9,584` lines (**−31.1%**) · `28 → 27` rewritten files |
| **Job-Reported Size (incl. `uv.lock`)** | `215,144 → 75,181` tokens (**−65.1%**, 34.94% retained — upstream includes `94,781`-token `uv.lock` absent in delivery) |
| **Kept Verbatim** | `0` carried library files (`3` small example files unchanged) |
| **Behavior Checks** | **102 / 102 passed** (`3,178` test cases; `39` designed test files + `10` scenario files with `307` cases; `79` nanolize test files under `tests/`) |
| **Installation Checks** | **2 / 2 passed** (build, install, import) |
| **Performance Criteria** | Not measured (`performance=off`) |
| **Run Status** | `completed_with_gaps` (see [Section 4](#4-verification-scope--known-gaps)) |
| **Run Cost & Wall Time** | `$101.96` · `57min` |
| **Harness & Agent** | *nanolize* (`main@e79de5dd`, v0.8.0) · Claude Fable 5.2 (`effort=high`, `scope=all`, `unattended=on`, `pair=on`, `parallel=on`, `untested=rewrite`) · `2026-12-02` |

---

## 2. Size & Scope Breakdown

Measured across source and configuration files (excluding tests; tiktoken `cl100k_base`):

| Category | Files (Orig → Nano) | Lines (Orig → Nano) | Tokens (Orig → Nano) | Token Change |
|---|---:|---:|---:|---:|
| **Rewritten source & config (unified, excl. `uv.lock`)** (nano: `68,491` source, `896` config) | 28 → 27 (code) | 13,913 → 9,584 | 113,981 → 69,387 | **−39.1%** |
| **Job-reported total (incl. `uv.lock` `94,781` tokens in orig)** | — | — | 215,144 → 75,181 | **−65.1%** |
| **Unchanged example files** (`examples/complex/...`) | 3 → 3 | — | — | 0.0% |

- `src/click/_textwrap.py` was consolidated into the remaining modules under `src/click/`.

---

## 3. Verification & Benchmarks

### 3.1 Run Verification Summary

| Verification Track | Result | Notes |
|---|---|---|
| **Frozen behavior checks** | **102 / 102 pass** | `3,178` test cases (`39` designed test files + `10` scenario files with `307` cases under `tests/nanolize_contracts/`, plus migrated/retained upstream tests) |
| **Installation checks** | **2 / 2 pass** | Package builds, installs, and imports `click` cleanly |
| **Performance criteria** | Not measured | `performance=off` for the 2026-12-02 benchmark batch |
| **Run cost & wall time** | `$101.96` · `57min` | End-to-end *nanolize* rewrite run (queueing not counted) |

---

## 4. Verification Scope & Known Gaps

*nanolize* reports verification outcomes and boundaries explicitly rather than claiming complete equivalence:

- **Recorded run gap (`completed_with_gaps`)**:
  - `original_checks_not_verified`: Of `503` original tests across `23` checks, `347` were kept verbatim, `101` migrated, `35` excluded with reason, and `20` left acceptance at conversion (`17` coupled to private/clock internals across `terminal-ui`, `decorators`, `commands`, plus `3` in `1` check left out for `private_structure`; `0` use only the public interface).
- **Windows-only module**: `click._winconsole` (`windows-console` internal capability) asserts `sys.platform == "win32"` on Linux and was rewritten under `untested=rewrite` without Windows runtime execution.
- **No performance checks**: Run executed with `performance=off`.
- **Advisory size target**: `60.88%` retained on unified non-lockfile files (`−39.1%`); raw job-reported ratio was `34.94%` due to upstream `uv.lock`.

---

## 5. Quick Start

### Installation

Requires Python 3.11+.

```bash
git clone https://github.com/nanolize/click-nano.git
cd click-nano

python -m pip install -e .
```

### Basic Usage

```python
import click

@click.command()
@click.option("--count", default=1, help="Number of greetings.")
@click.option("--name", prompt="Your name", help="The person to greet.")
def hello(count, name):
    for _ in range(count):
        click.echo(f"Hello, {name}!")

if __name__ == "__main__":
    hello()
```

### Running Tests

```bash
# Run frozen nanolize contract tests
python -m pytest tests/nanolize_contracts

# Run full test suite
python -m pytest tests
```

---

## 6. Repository Layout & Differences from Upstream

### Layout

- `src/click/` — Rewritten CLI framework (`core.py`, `decorators.py`, `formatting.py`, `parser.py`, `shell_completion.py`, `termui.py`, `testing.py`, `types.py`, `utils.py`, `exceptions.py`, `globals.py`, `_compat.py`, `_termui_impl.py`, `_winconsole.py`)
- `examples/` — Reference Click CLI applications
- `docs/` — Sphinx docs config & static logo assets
- `tests/` — Upstream unit tests plus `79` frozen contract, scenario, and recovered test files under `tests/`
- `pyproject.toml` — Packaging configuration

### Key Differences from Upstream (`e38188e9`)

- **Consolidated modules**: `src/click/_textwrap.py` was folded into the remaining Click modules (`28 → 27` rewritten code files, `13,913 → 9,584` lines, `−31.1%`).
- **Non-functional repo files trimmed**: `.github/`, `.devcontainer/`, `.pre-commit-config.yaml`, `.readthedocs.yaml`, `CHANGES.md`, and `uv.lock` were removed during nanolization.
- **Preserved documentation**: Upstream [`README.md`](README.md) is kept at the repository root with a top notice linking here, and [`LICENSE.txt`](LICENSE.txt) is preserved verbatim.
- **Inspecting exact changes**: Commit 1 (`f1b5045d`) is the unmodified upstream snapshot at `e38188e9`; Commit 2 (`c47af700`) applies the nanolized rewrite and documentation. Later commits change this document only.

---

## 7. About *nanolize*, License & Citation

[*nanolize*](https://nvlabs.github.io/nanolize/) rewrites a repository from scratch into a nano one — cutting code tokens while preserving selected behaviors under frozen verification.

- **Project Page**: [nvlabs.github.io/nanolize/](https://nvlabs.github.io/nanolize/)
- **Documentation**: [ggeeyyi.github.io/nanolize-docs/](https://ggeeyyi.github.io/nanolize-docs/)
- **Organization**: [github.com/nanolize](https://github.com/nanolize)

### License & Attribution

This repository is a derivative work of [Click](https://github.com/pallets/click) and remains licensed under the **BSD 3-Clause License** (see [`LICENSE.txt`](LICENSE.txt)). All original copyrights belong to Pallets.

### Citation

```bibtex
@misc{pallets_click,
  title        = {Click: Python composable command line interface toolkit},
  author       = {{Pallets Projects}},
  howpublished = {\url{https://github.com/pallets/click}},
  year         = {2014}
}

@techreport{nanolize2026,
  title  = {nanolize Code with Agents},
  author = {{nanolize Contributors}},
  year   = {2026}
}
```
