"""The mixer's buffers stay open once the text wrappers over them are gone.

Stands for ``tests/test_stream_lifecycle.py::test_mixer_buffers_survive_wrapper_gc``.
The original built the text wrappers over a ``StreamMixer`` by hand, with a
private class.  ``CliRunner.isolation()`` is the public way to get them: it puts
such wrappers over the buffers of a mixer as ``sys.stdout`` and ``sys.stderr``
and yields the mixer's three buffers.
"""

import gc
import sys

from click.testing import CliRunner


def test_mixer_buffers_survive_wrapper_gc():
    """After wrappers are garbage-collected, mixer buffers remain open."""
    runner = CliRunner()

    with runner.isolation() as (mixer_stdout, mixer_stderr, mixer_output):
        sys.stdout.write("out")
        sys.stdout.flush()
        sys.stderr.write("err")
        sys.stderr.flush()

    # Leaving the isolation drops the wrappers that stood for sys.stdout and
    # sys.stderr.
    gc.collect()

    assert not mixer_stdout.closed
    assert not mixer_stderr.closed
    assert not mixer_output.closed
    assert mixer_stdout.getvalue() == b"out"
    assert mixer_stderr.getvalue() == b"err"
    assert mixer_output.getvalue() == b"outerr"
