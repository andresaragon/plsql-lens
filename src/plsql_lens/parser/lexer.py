"""Tolerant PL/SQL lexer: drops comments and conditional-compilation directives."""

from __future__ import annotations

import re
from dataclasses import dataclass

IDENT = "ident"
NUMBER = "number"
STRING = "string"
OP = "op"

_TOKEN_RE = re.compile(
    r"""
    (?P<ws>\s+)
  | (?P<lcomment>--[^\n]*)
  | (?P<bcomment>/\*.*?(?:\*/|\Z))
  | (?P<qstart>[nN]?[qQ]'[^\s\w])
  | (?P<string>[nN]?'(?:[^']|'')*(?:'|\Z))
  | (?P<qident>"[^"\n]*"?)
  | (?P<directive>\$\$?[A-Za-z_]\w*)
  | (?P<ident>[A-Za-z_][\w$#]*)
  | (?P<number>\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)
  | (?P<op>:=|=>|\.\.|\|\||\*\*|<>|!=|~=|\^=|<=|>=|<<|>>|[-+*/=<>(),.;:%@|&!~^\[\]{}?])
  | (?P<other>.)
    """,
    re.VERBOSE | re.DOTALL,
)

_Q_PAIR = {"[": "]'", "{": "}'", "(": ")'", "<": ">'"}

# SQL*Plus lines that are neither code nor comments.
_SQLPLUS_RE = re.compile(r"^[ \t]*(rem(?:ark)?|prompt)\b[^\n]*", re.IGNORECASE | re.MULTILINE)
_SQLPLUS_LINE_RE = re.compile(
    r"^[ \t]*(?:set[ \t]+(?:serveroutput|define|echo|feedback|verify|termout|pagesize|linesize|"
    r"sqlblanklines|scan|escape|timing|trimspool|long|heading|head|autotrace|sqlprompt|time|"
    r"sqlterminator|appinfo|numwidth|wrap|colsep|null|recsep|tab|trims|lin|pages|sqlt|"
    r"blockterminator|concat|cmdsep|ver|feed|serveroutput)\b"
    r"|show[ \t]+(?:errors|err|user)\b|spool\b|whenever[ \t]+(?:sql|os)error\b)"
    r"[^\n;]*$",
    re.IGNORECASE | re.MULTILINE,
)


@dataclass(frozen=True, slots=True)
class Token:
    kind: str
    text: str  # identifiers are lowercased, quoted identifiers keep case without quotes
    line: int
    col: int

    @property
    def upper(self) -> str:
        return self.text.upper()


def _blank_sqlplus(src: str) -> str:
    def blank(m: re.Match[str]) -> str:
        return " " * len(m.group(0))

    return _SQLPLUS_LINE_RE.sub(blank, _SQLPLUS_RE.sub(blank, src))


def _build_last_close(src: str, start: int) -> dict[str, int]:
    """Map each 2-char ``<ch>'`` sequence to its rightmost start index at or after ``start - 1``."""
    last: dict[str, int] = {}
    i = src.find("'", start)
    while i != -1:
        last[src[i - 1 : i + 1]] = i - 1
        i = src.find("'", i + 1)
    return last


def _find_qstring_end(
    src: str,
    delim: str,
    body_start: int,
    last_close: dict[str, int] | None,
) -> tuple[int, dict[str, int] | None]:
    """Find the end offset of a q-quoted string starting at ``body_start``, or -1 if unclosed.

    For bracketed delimiters ``[ { ( <``, tries the paired closer first and falls back to the
    same character (matching the regex alternation with backtracking into ``(?P<qd>...)``).
    Builds ``last_close`` lazily on the first miss so subsequent misses are O(1) and all
    successful ``str.find`` calls scan disjoint intervals, keeping total work O(n).
    """
    pair = _Q_PAIR.get(delim)
    candidates = (pair, delim + "'") if pair is not None else (delim + "'",)
    for close in candidates:
        if last_close is not None:
            if last_close.get(close, -1) < body_start:
                continue
            return src.find(close, body_start) + 2, last_close
        idx = src.find(close, body_start)
        if idx != -1:
            return idx + 2, last_close
        last_close = _build_last_close(src, body_start + 1)
    return -1, last_close


def tokenize(src: str) -> list[Token]:
    """Return significant tokens; ``$if ... $then``, ``$else`` and ``$end`` are removed.

    Both branches of a conditional-compilation block are kept as ordinary code.
    """
    src = _blank_sqlplus(src)
    toks: list[Token] = []
    line, line_start = 1, 0
    skipping_until_then = False
    skipping_until_end = False
    last_close: dict[str, int] | None = None
    match = _TOKEN_RE.match
    pos = 0
    n = len(src)
    while pos < n:
        m = match(src, pos)
        if m is None:  # pragma: no cover - (?P<other>.) matches any character
            break
        kind = m.lastgroup or "other"
        start = pos
        end = m.end()
        if kind == "qstart":
            qend, last_close = _find_qstring_end(src, src[end - 1], end, last_close)
            if qend != -1:
                kind = STRING
                end = qend
            else:
                kind = IDENT
                end -= 2
        pos = end
        text = src[start:end]
        tok_line, tok_col = line, start - line_start + 1
        nl = text.count("\n")
        if nl:
            line += nl
            line_start = start + text.rfind("\n") + 1
        if kind in ("ws", "lcomment", "bcomment"):
            continue
        if kind == "directive":
            low = text.lower()
            if low in ("$if", "$elsif"):
                skipping_until_then = True
            elif low == "$error":
                skipping_until_end = True
            elif low in ("$then", "$else"):
                skipping_until_then = False
            elif low == "$end":
                skipping_until_end = False
            continue
        if skipping_until_then or skipping_until_end:
            continue
        if kind == "qident":
            toks.append(Token(IDENT, text.strip('"'), tok_line, tok_col))
        elif kind == "ident":
            toks.append(Token(IDENT, text.lower(), tok_line, tok_col))
        elif kind in (NUMBER, STRING, OP):
            toks.append(Token(kind, text, tok_line, tok_col))
        else:
            toks.append(Token(OP, text, tok_line, tok_col))
    return toks
