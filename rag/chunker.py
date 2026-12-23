"""Splits source files into chunks: by function and class for Python, by overlapping windows for everything else."""
from __future__ import annotations

from dataclasses import dataclass

import tree_sitter_python
from tree_sitter import Language, Parser

WINDOW, OVERLAP = 40, 10  # lines
PYTHON = Language(tree_sitter_python.language())


@dataclass(frozen=True)
class Chunk:
    path: str
    start: int  # 1-based, inclusive
    end: int
    text: str


def _windows(path: str, lines: list[str], start: int, end: int) -> list[Chunk]:
    """Cover lines start..end (1-based, inclusive), skipping blank stretches."""
    out = []
    while start <= end:
        stop = min(start + WINDOW - 1, end)
        text = "\n".join(lines[start - 1 : stop])
        if text.strip():
            out.append(Chunk(path, start, stop, text))
        if stop == end:
            break
        start = stop + 1 - OVERLAP
    return out


def chunk_file(path: str, source: str) -> list[Chunk]:
    lines = source.split("\n")  # not splitlines(): tree-sitter counts only \n as a row
    if not path.endswith(".py"):
        return _windows(path, lines, 1, len(lines))
    spans: list[tuple[int, int]] = []

    def visit(node) -> None:
        for child in node.children:
            inner = child.child_by_field_name("definition") if child.type == "decorated_definition" else child
            if inner.type == "function_definition":
                spans.append((child.start_point[0] + 1, child.end_point[0] + 1))
            elif inner.type == "class_definition":
                visit(inner.child_by_field_name("body"))  # each method is a chunk; the class header falls into the gap

    visit(Parser(PYTHON).parse(source.encode()).root_node)
    chunks, next_line = [], 1
    for start, end in spans:
        chunks += _windows(path, lines, next_line, start - 1) + _windows(path, lines, start, end)
        next_line = end + 1
    return chunks + _windows(path, lines, next_line, len(lines))
