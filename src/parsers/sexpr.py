"""S-expression parser for KiCad files.

KiCad uses a Lisp-like S-expression format for all modern file types (.kicad_sch,
.kicad_pcb, .kicad_sym, .kicad_mod, etc.). This parser handles the tokenization
and tree construction.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator, Union


class QuotedString(str):
    """A string that was originally quoted and should remain quoted when serialized."""
    pass


@dataclass
class SExpr:
    """Represents an S-expression node.

    An S-expression is either:
    - An atom (string value)
    - A list containing a name followed by children (atoms or nested S-expressions)
    """

    name: str
    children: list[Union[str, "SExpr"]] = field(default_factory=list)

    def __getitem__(self, key: Union[int, str]) -> Union[str, "SExpr", None]:
        """Get child by index or find first child with matching name."""
        if isinstance(key, int):
            return self.children[key]
        for child in self.children:
            if isinstance(child, SExpr) and child.name == key:
                return child
        return None

    def get_all(self, name: str) -> list["SExpr"]:
        """Get all children with the given name."""
        return [c for c in self.children if isinstance(c, SExpr) and c.name == name]

    def get_value(self, name: str, default: str = "") -> str:
        """Get the first string value of a named child."""
        child = self[name]
        if child is None:
            return default
        if isinstance(child, SExpr) and child.children:
            first = child.children[0]
            if isinstance(first, str):
                return first
        return default

    def find_recursive(self, name: str) -> Iterator["SExpr"]:
        """Recursively find all descendants with the given name."""
        for child in self.children:
            if isinstance(child, SExpr):
                if child.name == name:
                    yield child
                yield from child.find_recursive(name)

    def to_string(self, indent: int = 0) -> str:
        """Convert back to S-expression string format."""
        return _serialize(self, indent)


class ParseError(Exception):
    """Raised when parsing fails."""

    pass


def parse(text: str) -> SExpr:
    """Parse S-expression text into a tree structure."""
    tokens = list(_tokenize(text))
    if not tokens:
        raise ParseError("Empty input")
    result, pos = _parse_expr(tokens, 0)
    return result


def parse_file(path: Union[str, Path]) -> SExpr:
    """Parse an S-expression file."""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    return parse(text)


def _tokenize(text: str) -> Iterator[str]:
    """Tokenize S-expression text into tokens."""
    i = 0
    n = len(text)

    while i < n:
        c = text[i]

        # Skip whitespace
        if c in " \t\n\r":
            i += 1
            continue

        # Parentheses
        if c == "(":
            yield "("
            i += 1
            continue
        if c == ")":
            yield ")"
            i += 1
            continue

        # Quoted string
        if c == '"':
            j = i + 1
            while j < n:
                if text[j] == "\\":
                    j += 2  # Skip escape sequence
                elif text[j] == '"':
                    break
                else:
                    j += 1
            yield text[i : j + 1]  # Include quotes
            i = j + 1
            continue

        # Unquoted atom (symbol/number)
        j = i
        while j < n and text[j] not in " \t\n\r()\"":
            j += 1
        yield text[i:j]
        i = j


def _parse_expr(tokens: list[str], pos: int) -> tuple[SExpr, int]:
    """Parse a single S-expression from tokens starting at pos."""
    if pos >= len(tokens):
        raise ParseError("Unexpected end of input")

    token = tokens[pos]

    if token != "(":
        raise ParseError(f"Expected '(' at position {pos}, got {token!r}")

    pos += 1
    if pos >= len(tokens):
        raise ParseError("Unexpected end of input after '('")

    # First token after '(' is the expression name
    name = _unquote(tokens[pos])
    pos += 1

    children: list[Union[str, SExpr]] = []

    while pos < len(tokens):
        token = tokens[pos]

        if token == ")":
            return SExpr(name=name, children=children), pos + 1

        if token == "(":
            child, pos = _parse_expr(tokens, pos)
            children.append(child)
        else:
            children.append(_unquote(token))
            pos += 1

    raise ParseError("Unexpected end of input, missing ')'")


def _unquote(s: str) -> str:
    """Remove quotes from a string token if present.

    Returns a QuotedString if the input was quoted, to preserve quoting on serialization.
    """
    if len(s) >= 2 and s.startswith('"') and s.endswith('"'):
        # Process escape sequences
        result = []
        i = 1
        while i < len(s) - 1:
            if s[i] == "\\" and i + 1 < len(s) - 1:
                next_char = s[i + 1]
                if next_char == "n":
                    result.append("\n")
                elif next_char == "r":
                    result.append("\r")
                elif next_char == "t":
                    result.append("\t")
                else:
                    result.append(next_char)
                i += 2
            else:
                result.append(s[i])
                i += 1
        # Return as QuotedString to preserve quoting during serialization
        return QuotedString("".join(result))
    return s


def _quote(s: str) -> str:
    """Quote a string if necessary.

    Strings are quoted if:
    - They were originally quoted (QuotedString instances)
    - They contain special characters (spaces, parens, quotes, etc.)
    - They are empty
    """
    needs_quote = False

    # QuotedString instances should always be re-quoted
    if isinstance(s, QuotedString):
        needs_quote = True
    # Empty strings must be quoted
    elif not s:
        needs_quote = True
    else:
        # Check for special characters
        for c in s:
            if c in ' \t\n\r()"\\':
                needs_quote = True
                break

    if not needs_quote:
        return s

    # Escape special characters
    result = ['"']
    for c in s:
        if c == "\n":
            result.append("\\n")
        elif c == "\r":
            result.append("\\r")
        elif c == "\t":
            result.append("\\t")
        elif c == "\\":
            result.append("\\\\")
        elif c == '"':
            result.append('\\"')
        else:
            result.append(c)
    result.append('"')
    return "".join(result)


def _serialize(expr: SExpr, indent: int = 0) -> str:
    """Serialize an S-expression back to string format."""
    parts = [f"({_quote(expr.name)}"]

    # Check if this is a simple expression (all children are atoms)
    all_atoms = all(isinstance(c, str) for c in expr.children)

    if all_atoms and len(expr.children) <= 3:
        # Single line format for simple expressions
        for child in expr.children:
            parts.append(f" {_quote(child)}")
        parts.append(")")
        return "".join(parts)

    # Multi-line format for complex expressions
    for child in expr.children:
        if isinstance(child, str):
            parts.append(f" {_quote(child)}")
        else:
            parts.append("\n" + "  " * (indent + 1) + _serialize(child, indent + 1))

    if any(isinstance(c, SExpr) for c in expr.children):
        parts.append("\n" + "  " * indent + ")")
    else:
        parts.append(")")

    return "".join(parts)
