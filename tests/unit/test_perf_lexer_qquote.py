"""Unclosed q-quote openers must not make the lexer quadratic."""

from __future__ import annotations

import random
import signal
from pathlib import Path

import _lexer_reference as reference
import pytest
from _perf_guard import run_within_limit

from plsql_lens.parser import lexer, parse_source

ROOT = Path(__file__).resolve().parents[2]
SUFFIXES = {".pkb", ".pks", ".sql", ".plb", ".tps", ".tpb", ".trg", ".prc", ".fnc"}
OPENERS = ["q'[", "q'{", "q'(", "q'<", "q'!", "nq'[", "Q'#"]
REPEAT = 24_000
PIECES = [
    "q'", "Q'", "nq'", "Nq'", "n'", "[", "]", "{", "}", "(", ")", "<", ">", "'", "!", "#",
    " ", "\n", "a", "q", "_", "$", "1", "--", "/*", "*/", '"', "$if", "$then", "$end", ";",
]  # fmt: skip


def shape(tokens: list) -> list[tuple[str, str, int, int]]:
    return [(t.kind, t.text, t.line, t.col) for t in tokens]


def assert_same_tokens(src: str) -> None:
    assert shape(lexer.tokenize(src)) == shape(reference.tokenize(src)), repr(src[:200])


@pytest.mark.skipif(not hasattr(signal, "setitimer"), reason="needs signal.setitimer")
@pytest.mark.parametrize("opener", OPENERS)
def test_unclosed_openers_are_lexed_within_the_budget(opener: str) -> None:
    ir = run_within_limit(lambda: parse_source(opener * REPEAT, "q.pkb"))
    assert ir.path == "q.pkb"


@pytest.mark.parametrize("opener", OPENERS)
def test_unclosed_openers_keep_the_same_tokens(opener: str) -> None:
    assert_same_tokens(opener * 200)


@pytest.mark.parametrize(
    "src",
    [
        "q'[a]'", "q'{a}'", "q'(a)'", "q'<a>'", "q'!a!'", "nq'[it's]'", "q''a''",
        "q'[a] ' b]'", "q'[ q'[ x ]'", "q'[ unclosed ]  ']'", "q'[abc['", "q'(a(' b)'",
        "q'!a\nb!' x", "q'[a\n]' y\nz", "q'[' ]'", "q'[]'", "q'!!'", "q' x '",
        "q'[ x\n q'{ y }' z", "q'[" * 50 + "]' tail", "q'!" * 50 + "!' tail",
        "xq'[a]'", "q'ab'", "q'[a]'q'[b", "-- q'[\nq'[c]'", "'q'[' ]'",
    ],
)  # fmt: skip
def test_hand_written_cases_keep_the_same_tokens(src: str) -> None:
    assert_same_tokens(src)


def test_random_inputs_keep_the_same_tokens() -> None:
    rng = random.Random(20261130)
    for _ in range(20_000):
        assert_same_tokens("".join(rng.choices(PIECES, k=rng.randrange(0, 30))))


def test_repository_sources_keep_the_same_tokens() -> None:
    files = sorted(
        p
        for d in ("corpus", "tests/fixtures")
        for p in (ROOT / d).rglob("*")
        if p.is_file() and p.suffix.lower() in SUFFIXES
    )
    assert len(files) > 300
    for path in files:
        assert_same_tokens(path.read_bytes().decode("utf-8", errors="replace"))
