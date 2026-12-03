from __future__ import annotations

import collections.abc as cabc
import os
import re
import typing as t
from gettext import gettext as _

from .core import Argument
from .core import Command
from .core import Context
from .core import Group
from .core import Option
from .core import Parameter
from .core import ParameterSource
from .utils import echo


def shell_complete(
    cli: Command,
    ctx_args: cabc.MutableMapping[str, t.Any],
    prog_name: str,
    complete_var: str,
    instruction: str,
) -> t.Literal[0, 1]:
    """Carries out ``instruction`` (``<shell>_source`` or
    ``<shell>_complete``, the value of ``complete_var``) and returns the
    exit status."""
    shell, _, action = instruction.partition("_")
    comp_cls = get_completion_class(shell)

    if comp_cls is None:
        return 1

    comp = comp_cls(cli, ctx_args, prog_name, complete_var)

    # Bytes, because a Windows text stdout would turn LF into CRLF.
    if action == "source":
        echo(comp.source().encode(), nl=False)
    elif action == "complete":
        echo(comp.complete().encode())
    else:
        return 1

    return 0


if t.TYPE_CHECKING:
    from typing_extensions import TypeVar

    _ValueT_co = TypeVar("_ValueT_co", covariant=True, default=t.Any)
else:
    _ValueT_co = t.TypeVar("_ValueT_co", covariant=True)


class CompletionItem(t.Generic[_ValueT_co]):
    """A suggestion. ``type`` is ``"plain"``, or ``"dir"`` or ``"file"`` to
    have the shell complete paths. Further keyword arguments are readable as
    attributes; one that was not given reads as ``None``.
    """

    __slots__ = ("value", "type", "help", "_info")

    def __init__(
        self,
        value: _ValueT_co,
        type: str = "plain",
        help: str | None = None,
        **kwargs: t.Any,
    ) -> None:
        self.value: _ValueT_co = value
        self.type: str = type
        self.help: str | None = help
        self._info = kwargs

    def __getattr__(self, name: str) -> t.Any:
        return self._info.get(name)


# The nosort option needs Bash 4.4.
_SOURCE_BASH = """\
%(complete_func)s() {
    local IFS=$'\\n'
    local response

    response=$(env COMP_WORDS="${COMP_WORDS[*]}" COMP_CWORD=$COMP_CWORD \
%(complete_var)s=bash_complete $1)

    for completion in $response; do
        IFS=',' read type value <<< "$completion"

        if [[ $type == 'dir' ]]; then
            COMPREPLY=()
            compopt -o dirnames
        elif [[ $type == 'file' ]]; then
            COMPREPLY=()
            compopt -o default
        elif [[ $type == 'plain' ]]; then
            COMPREPLY+=($value)
        fi
    done

    return 0
}

%(complete_func)s_setup() {
    complete -o nosort -F %(complete_func)s %(prog_name)s
}

%(complete_func)s_setup;
"""

# Frozen: copies of this script are installed widely, so its handling of
# colons is worked around in ZshComplete.format_completion instead.
_SOURCE_ZSH = """\
#compdef %(prog_name)s

%(complete_func)s() {
    local -a completions
    local -a completions_with_descriptions
    local -a response
    (( ! $+commands[%(prog_name)s] )) && return 1

    response=("${(@f)$(env COMP_WORDS="${words[*]}" COMP_CWORD=$((CURRENT-1)) \
%(complete_var)s=zsh_complete %(prog_name)s)}")

    for type key descr in ${response}; do
        if [[ "$type" == "plain" ]]; then
            if [[ "$descr" == "_" ]]; then
                completions+=("$key")
            else
                completions_with_descriptions+=("$key":"$descr")
            fi
        elif [[ "$type" == "dir" ]]; then
            _path_files -/
        elif [[ "$type" == "file" ]]; then
            _path_files -f
        fi
    done

    if [ -n "$completions_with_descriptions" ]; then
        _describe -V unsorted completions_with_descriptions -U
    fi

    if [ -n "$completions" ]; then
        compadd -U -V unsorted -a completions
    fi
}

if [[ $zsh_eval_context[-1] == loadautofunc ]]; then
    # autoload from fpath, call function directly
    %(complete_func)s "$@"
else
    # eval/source/. command, register function for later
    compdef %(complete_func)s %(prog_name)s
fi
"""

_SOURCE_FISH = """\
function %(complete_func)s;
    set -l response (env %(complete_var)s=fish_complete COMP_WORDS=(commandline -cp) \
COMP_CWORD=(commandline -t) %(prog_name)s);

    for completion in $response;
        set -l metadata (string split "," $completion);

        if test $metadata[1] = "dir";
            __fish_complete_directories $metadata[2];
        else if test $metadata[1] = "file";
            __fish_complete_path $metadata[2];
        else if test $metadata[1] = "plain";
            echo $metadata[2];
        end;
    end;
end;

complete --no-files --command %(prog_name)s --arguments \
"(%(complete_func)s)";
"""

# For Windows PowerShell 5.1+ and pwsh 7+. The command line is handed over
# whole in COMP_WORDS and split on the Python side, as for bash and zsh.
_SOURCE_POWERSHELL = """\
Register-ArgumentCompleter -Native -CommandName %(prog_name)s -ScriptBlock {
    param($wordToComplete, $commandAst, $cursorPosition)

    $prev_complete = $env:%(complete_var)s
    $prev_words = $env:COMP_WORDS
    $prev_cword = $env:COMP_CWORD

    $env:%(complete_var)s = 'powershell_complete'
    $env:COMP_WORDS = $commandAst.ToString()
    if ($wordToComplete) {
        $env:COMP_CWORD = $commandAst.CommandElements.Count - 1
    } else {
        $env:COMP_CWORD = $commandAst.CommandElements.Count
    }

    try {
        $response = & %(prog_name)s 2>$null
    } finally {
        $env:%(complete_var)s = $prev_complete
        $env:COMP_WORDS = $prev_words
        $env:COMP_CWORD = $prev_cword
    }

    if (-not $response) { return }

    $prefix = "$wordToComplete*"
    $lines = $response -split "`n"
    for ($i = 0; $i + 2 -lt $lines.Count; $i += 3) {
        $type = $lines[$i]
        $value = $lines[$i + 1]
        $descr = $lines[$i + 2]
        if (-not $type) { continue }

        if ($type -eq 'plain') {
            $tip = if ($descr -and $descr -ne '_') { $descr } else { $value }
            [System.Management.Automation.CompletionResult]::new(
                $value, $value, 'ParameterValue', $tip)
        } elseif ($type -eq 'dir') {
            Get-ChildItem -Directory -Path $prefix -ErrorAction SilentlyContinue |
                ForEach-Object {
                    [System.Management.Automation.CompletionResult]::new(
                        $_.FullName, $_.Name, 'ProviderContainer', $_.FullName)
                }
        } elseif ($type -eq 'file') {
            Get-ChildItem -Path $prefix -ErrorAction SilentlyContinue |
                ForEach-Object {
                    $kind = 'ProviderItem'
                    if ($_.PSIsContainer) { $kind = 'ProviderContainer' }
                    [System.Management.Automation.CompletionResult]::new(
                        $_.FullName, $_.Name, $kind, $_.FullName)
                }
        }
    }
}
"""


class _SourceVarsDict(t.TypedDict):
    complete_func: str
    complete_var: str
    prog_name: str


class ShellComplete:
    """Base for one shell's support. A subclass sets ``name`` and
    ``source_template`` and implements ``get_completion_args`` and
    ``format_completion``.
    """

    # The shell's name in instructions, and for add_completion_class.
    name: t.ClassVar[str]
    # %-formatted with source_vars().
    source_template: t.ClassVar[str]

    def __init__(
        self,
        cli: Command,
        ctx_args: cabc.MutableMapping[str, t.Any],
        prog_name: str,
        complete_var: str,
    ) -> None:
        self.cli = cli
        self.ctx_args = ctx_args
        self.prog_name = prog_name
        self.complete_var = complete_var

    @property
    def func_name(self) -> str:
        """Name of the shell function that the script defines."""
        safe_name = re.sub(r"\W*", "", self.prog_name.replace("-", "_"), flags=re.ASCII)
        return f"_{safe_name}_completion"

    def source_vars(self) -> _SourceVarsDict:
        return {
            "complete_func": self.func_name,
            "complete_var": self.complete_var,
            "prog_name": self.prog_name,
        }

    def source(self) -> str:
        return self.source_template % self.source_vars()

    def get_completion_args(self) -> tuple[list[str], str]:
        """The complete args and the incomplete word, from the environment
        variables that the shell's script sets."""
        raise NotImplementedError

    def get_completions(
        self, args: list[str], incomplete: str
    ) -> list[CompletionItem[str]]:
        ctx = _resolve_context(self.cli, self.ctx_args, self.prog_name, args)
        obj, incomplete = _resolve_incomplete(ctx, args, incomplete)
        return obj.shell_complete(ctx, incomplete)

    def format_completion(self, item: CompletionItem[str]) -> str:
        """One item in the form that the shell's script reads."""
        raise NotImplementedError

    def complete(self) -> str:
        items = self.get_completions(*self.get_completion_args())
        return "\n".join(map(self.format_completion, items))


def _words_before_cursor() -> tuple[list[str], str]:
    """For the shells that send the command line in COMP_WORDS and the index
    of the word under the cursor in COMP_CWORD."""
    cwords = split_arg_string(os.environ["COMP_WORDS"])
    cword = int(os.environ["COMP_CWORD"])

    try:
        incomplete = cwords[cword]
    except IndexError:
        incomplete = ""

    return cwords[1:cword], incomplete


class BashComplete(ShellComplete):
    name: t.ClassVar[str] = "bash"
    source_template: t.ClassVar[str] = _SOURCE_BASH

    @staticmethod
    def _check_version() -> None:
        import shutil
        import subprocess

        bash_exe = shutil.which("bash")
        match = None

        if bash_exe is not None:
            output = subprocess.run(
                [bash_exe, "--norc", "-c", 'echo "${BASH_VERSION}"'],
                stdout=subprocess.PIPE,
            )
            match = re.search(r"^(\d+)\.(\d+)\.\d+", output.stdout.decode())

        if match is None:
            message = _(
                "Couldn't detect Bash version, shell completion is not supported."
            )
        elif match.groups() < ("4", "4"):
            message = _(
                "Shell completion is not supported for Bash versions older than 4.4."
            )
        else:
            return

        echo(message, err=True)

    def source(self) -> str:
        self._check_version()
        return super().source()

    def get_completion_args(self) -> tuple[list[str], str]:
        return _words_before_cursor()

    def format_completion(self, item: CompletionItem[t.Any]) -> str:
        return f"{item.type},{item.value}"


class ZshComplete(ShellComplete):
    name: t.ClassVar[str] = "zsh"
    source_template: t.ClassVar[str] = _SOURCE_ZSH

    def get_completion_args(self) -> tuple[list[str], str]:
        return _words_before_cursor()

    def format_completion(self, item: CompletionItem[str]) -> str:
        if not item.help:
            return f"{item.type}\n{item.value}\n_"

        # The script passes items with a help text to _describe, which reads
        # the value up to the first unescaped colon.
        value = item.value.replace(":", r"\:") if item.help != "_" else item.value
        return f"{item.type}\n{value}\n{item.help}"


class FishComplete(ShellComplete):
    name: t.ClassVar[str] = "fish"
    source_template: t.ClassVar[str] = _SOURCE_FISH

    def get_completion_args(self) -> tuple[list[str], str]:
        args = split_arg_string(os.environ["COMP_WORDS"])[1:]
        incomplete = os.environ["COMP_CWORD"]

        if incomplete:
            incomplete = split_arg_string(incomplete)[0]

        # Fish puts the partial word at the end of COMP_WORDS as well.
        if incomplete and args and args[-1] == incomplete:
            args.pop()

        return args, incomplete

    def format_completion(self, item: CompletionItem[str]) -> str:
        if not item.help:
            return f"{item.type},{item.value}"

        # Fish reads one item per line, the description after a tab.
        help_ = item.help.replace("\n", "\\n").replace("\t", " ")
        return f"{item.type},{item.value}\t{help_}"


class PowerShellComplete(ShellComplete):
    name: t.ClassVar[str] = "powershell"
    source_template: t.ClassVar[str] = _SOURCE_POWERSHELL

    def get_completion_args(self) -> tuple[list[str], str]:
        return _words_before_cursor()

    def format_completion(self, item: CompletionItem[str]) -> str:
        # The script reads three lines per item, so the help must be one line.
        help_ = (item.help or "_").replace("\r", " ").replace("\n", " ")
        return f"{item.type}\n{item.value}\n{help_}"


_available_shells: t.Final[dict[str, type[ShellComplete]]] = {
    "bash": BashComplete,
    "fish": FishComplete,
    "powershell": PowerShellComplete,
    "zsh": ZshComplete,
}

_ShellCompleteT = t.TypeVar("_ShellCompleteT", bound="ShellComplete")


def add_completion_class(
    cls: type[_ShellCompleteT], name: str | None = None
) -> type[_ShellCompleteT]:
    _available_shells[cls.name if name is None else name] = cls
    return cls


def get_completion_class(shell: str) -> type[ShellComplete] | None:
    return _available_shells.get(shell)


def split_arg_string(string: str) -> list[str]:
    """``shlex.split`` that keeps the partial last token of a string that
    ends inside a quote or after a backslash."""
    import shlex

    lex = shlex.shlex(string, posix=True)
    lex.whitespace_split = True
    lex.commenters = ""
    out: list[str] = []

    try:
        out.extend(lex)
    except ValueError:
        # The unfinished token; its quote or escape character is not in it.
        out.append(lex.token)

    return out


def _start_of_option(ctx: Context, value: str) -> bool:
    return bool(value) and value[0] in ctx._opt_prefixes


def _resolve_context(
    cli: Command,
    ctx_args: cabc.MutableMapping[str, t.Any],
    prog_name: str,
    args: list[str],
) -> Context:
    """The context of the innermost command that the complete ``args`` reach,
    parsed resiliently: no prompts and no callbacks."""
    ctx_args["resilient_parsing"] = True

    def descend(parent: Context, args: list[str], **extra: t.Any) -> Context | None:
        name, cmd, rest = parent.command.resolve_command(parent, args)

        if cmd is None:
            return None

        with cmd.make_context(
            name, rest, parent=parent, resilient_parsing=True, **extra
        ) as sub_ctx:
            return sub_ctx

    with cli.make_context(prog_name, args.copy(), **ctx_args) as ctx:
        args = ctx._protected_args + ctx.args

        while args and isinstance(ctx.command, Group):
            if not ctx.command.chain:
                sub_ctx = descend(ctx, args)

                if sub_ctx is None:
                    return ctx
            else:
                sub_ctx = ctx

                # Chained commands are siblings: each parses what the one
                # before it left over.
                while args:
                    sub_ctx = descend(
                        ctx, args, allow_extra_args=True, allow_interspersed_args=False
                    )

                    if sub_ctx is None:
                        return ctx

                    args = sub_ctx.args

            ctx = sub_ctx
            args = [*ctx._protected_args, *ctx.args]

    return ctx


def _resolve_incomplete(
    ctx: Context, args: list[str], incomplete: str
) -> tuple[Command | Parameter, str]:
    """The command or parameter whose ``shell_complete`` handles the
    incomplete word, and that word without an option name it was joined to."""
    # Shells differ in how they pass "--name=value": as one word, with "="
    # as a word of its own, or already split. Make it name and value.
    if incomplete == "=":
        incomplete = ""
    elif "=" in incomplete and _start_of_option(ctx, incomplete):
        name, _, incomplete = incomplete.partition("=")
        args.append(name)

    # After "--" nothing is an option name any more.
    if "--" not in args and _start_of_option(ctx, incomplete):
        return ctx.command, incomplete

    params = ctx.command.get_params(ctx)

    for param in params:
        if not isinstance(param, Option) or param.is_flag or param.count:
            continue

        # An option that still takes values: the nearest option name among
        # the last nargs words is one of its own.
        recent = args[::-1][: max(param.nargs, 0)]
        last_option = next((a for a in recent if _start_of_option(ctx, a)), None)

        if last_option in param.opts:
            return param, incomplete

    for param in params:
        if not isinstance(param, Argument):
            continue

        value = ctx.params.get(param.name)

        if (
            param.nargs == -1
            or ctx.get_parameter_source(param.name) is not ParameterSource.COMMANDLINE
            or param.nargs > 1
            and isinstance(value, (tuple, list))
            and len(value) < param.nargs
        ):
            return param, incomplete

    return ctx.command, incomplete
