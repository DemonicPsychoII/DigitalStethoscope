"""Minimal S-expression reader and writer for KiCad files."""

from __future__ import annotations

import re

TOKEN = re.compile(r'\s*(?:(\()|(\))|("(?:[^"\\]|\\.)*")|([^\s()"]+))')


class Symbol(str):
    """An unquoted atom, kept apart from quoted strings so that writing restores the quotes."""


def parse(text: str):
    stack: list[list] = [[]]
    position = 0
    while position < len(text):
        match = TOKEN.match(text, position)
        if not match or match.end() == position:
            break
        position = match.end()
        open_paren, close_paren, quoted, atom = match.groups()
        if open_paren:
            stack.append([])
        elif close_paren:
            finished = stack.pop()
            stack[-1].append(finished)
        elif quoted is not None:
            stack[-1].append(quoted[1:-1].replace('\\"', '"').replace("\\\\", "\\"))
        elif atom is not None:
            stack[-1].append(Symbol(atom))
    return stack[0][0] if len(stack[0]) == 1 else stack[0]


def quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def dump(node, indent: int = 0) -> str:
    if isinstance(node, list):
        if not node:
            return "()"
        simple = all(not isinstance(child, list) for child in node)
        if simple:
            return "(" + " ".join(dump(child) for child in node) + ")"
        head = []
        rest_start = 0
        for index, child in enumerate(node):
            if isinstance(child, list):
                rest_start = index
                break
            head.append(dump(child))
        else:
            rest_start = len(node)
        pad = "\t" * (indent + 1)
        lines = ["(" + " ".join(head)]
        for child in node[rest_start:]:
            lines.append(pad + dump(child, indent + 1))
        return "\n".join(lines) + "\n" + "\t" * indent + ")"
    if isinstance(node, Symbol):
        return str(node)
    if isinstance(node, (int, float)):
        return format_number(node)
    return quote(str(node))


def format_number(value: float) -> str:
    if isinstance(value, int):
        return str(value)
    text = f"{value:.6f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def find(node: list, name: str):
    for child in node:
        if isinstance(child, list) and child and child[0] == name:
            return child
    return None


def find_all(node: list, name: str):
    return [child for child in node if isinstance(child, list) and child and child[0] == name]
