"""Minimal S-expression reader for KiCad files: enough to find symbols and their pins."""

from dataclasses import dataclass

Node = str | list["Node"]


def _tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        if char in "()":
            tokens.append(char)
            index += 1
        elif char.isspace():
            index += 1
        elif char == '"':
            end = index + 1
            while text[end] != '"':
                end += 2 if text[end] == "\\" else 1
            tokens.append(text[index : end + 1])
            index = end + 1
        else:
            end = index
            while end < length and not text[end].isspace() and text[end] not in "()":
                end += 1
            tokens.append(text[index:end])
            index = end
    return tokens


def parse(text: str) -> Node:
    """Parse one top-level S-expression."""
    stack: list[list[Node]] = [[]]
    for token in _tokenize(text):
        if token == "(":
            stack.append([])
        elif token == ")":
            done = stack.pop()
            stack[-1].append(done)
        else:
            stack[-1].append(token.strip('"') if token.startswith('"') else token)
    return stack[0][0]


def children(node: Node, head: str) -> list[list[Node]]:
    """Direct children of node that start with head."""
    if isinstance(node, str):
        return []
    return [child for child in node if isinstance(child, list) and child and child[0] == head]


def child(node: Node, head: str) -> list[Node]:
    found = children(node, head)
    if not found:
        raise KeyError(f"no ({head} ...) in node {str(node)[:80]}")
    return found[0]


def find_block(text: str, opener: str) -> str:
    """Raw text of the balanced block that starts with opener, e.g. '(symbol "C"'."""
    start = text.find(opener)
    if start < 0:
        raise KeyError(f"{opener} not found")
    depth = 0
    in_string = False
    index = start
    while True:
        char = text[index]
        if in_string:
            if char == "\\":
                index += 1
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return text[start : index + 1]
        index += 1


@dataclass(frozen=True)
class LibPin:
    """A pin as defined in a library symbol (library coordinates, Y up)."""

    number: str
    x: float
    y: float
    angle: int


def symbol_pins(symbol: Node) -> dict[str, LibPin]:
    """All pins of a library symbol, keyed by pin number (unit 1 / shared units)."""
    pins: dict[str, LibPin] = {}
    for unit in children(symbol, "symbol"):
        for pin in children(unit, "pin"):
            at = child(pin, "at")
            number = str(child(pin, "number")[1])
            pins[number] = LibPin(number, float(str(at[1])), float(str(at[2])), int(str(at[3])))
    return pins
