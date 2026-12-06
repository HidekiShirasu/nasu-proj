"""Runtime unittest decorators for optional simulators."""

from functools import wraps
from unittest import SkipTest

from .spice_runner import resolve_simulator
from pathlib import Path


def _skip_if_missing(simulator):
    """Create a test decorator that skips when a simulator is unavailable.

    :param simulator: Simulator name passed to the command resolver.
    :return: Decorator for a test callable.
    """
    def decorate(test):
        """Wrap a test with a simulator availability check.

        :param test: Test callable to execute when the simulator is available.
        :return: Wrapped test callable.
        """
        @wraps(test)
        def wrapped(*args, **kwargs):
            """Run the test or skip it when the simulator is unavailable.

            :param args: Positional arguments passed to the test.
            :param kwargs: Keyword arguments passed to the test.
            :return: The wrapped test's result.
            :raises SkipTest: If the simulator cannot be found.
            """
            prefix, _ = resolve_simulator(simulator, None, Path.cwd().resolve())
            if prefix is None:
                raise SkipTest(f"{simulator} executable not found")
            return test(*args, **kwargs)
        return wrapped
    return decorate


skip_if_no_ltspice = _skip_if_missing("ltspice")
skip_if_no_ngspice = _skip_if_missing("ngspice")
