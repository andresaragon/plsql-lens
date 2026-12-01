"""A long run of parameter mode keywords must not make the parser quadratic."""

from __future__ import annotations

import random
import signal

import pytest
from _perf_guard import run_within_limit

from plsql_lens.parser import parse_source

REPEAT = 30_000


def params_of(param_list: str) -> list[tuple[str, str, str, bool]]:
    src = f"create package body p is procedure a ({param_list}) is begin null; end; end;\n"
    (unit,) = parse_source(src, "p.pkb").units
    (sub,) = unit.subprograms
    return [(p.name, p.mode, p.type, p.has_default) for p in sub.params]


@pytest.mark.skipif(not hasattr(signal, "setitimer"), reason="needs signal.setitimer")
@pytest.mark.parametrize(
    ("modes", "expected"),
    [("out nocopy ", "out"), ("in ", "in"), ("in out ", "in out"), ("nocopy ", "in")],
)
def test_many_modes_are_parsed_within_the_budget(modes: str, expected: str) -> None:
    got = run_within_limit(lambda: params_of(f"x {modes * REPEAT}integer"))
    assert got == [("x", expected, "integer", False)]


def test_random_parameter_lists_keep_names_modes_types_and_defaults() -> None:
    rng = random.Random(20261130)
    for _ in range(3_000):
        written, expected = [], []
        for i in range(rng.randrange(1, 5)):
            modes = rng.choices(["in", "out", "nocopy"], k=rng.randrange(0, 5))
            type_ = rng.choice(["", "number", "date", "integer", "boolean"])
            default = rng.choice(["", " := 1", " default 2"])
            written.append(" ".join([f"p{i}", *modes, type_]) + default)
            mode = "in out" if {"in", "out"} <= set(modes) else "in"
            if "out" in modes and "in" not in modes:
                mode = "out"
            expected.append((f"p{i}", mode, type_, bool(default)))
        assert params_of(", ".join(written)) == expected, written
