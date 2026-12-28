"""Tokenizer and recursive-descent parser for measure expressions. No eval()/exec() anywhere.

Grammar:  expr   := term (('+' | '-') term)*
          term   := unary (('*' | '/') unary)*
          unary  := ('-' | '+') unary | primary
          primary:= NUMBER | '[' name ']' | '(' expr ')'
"""

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from app.modules.bi_engine.exceptions import InvalidExpressionError

MAX_LENGTH = 1000
MAX_NODES = 200
MAX_DEPTH = 40
_NUMBER = re.compile(r"(\d+(\.\d+)?|\.\d+)")


@dataclass(frozen=True)
class Num:
    value: Decimal


@dataclass(frozen=True)
class Ref:
    name: str


@dataclass(frozen=True)
class Neg:
    operand: "Node"


@dataclass(frozen=True)
class BinOp:
    op: str
    left: "Node"
    right: "Node"


Node = Num | Ref | Neg | BinOp


@dataclass
class Token:
    kind: str  # num, ref, op, lparen, rparen, end
    text: str
    pos: int


def tokenize(source: str) -> list[Token]:
    if len(source) > MAX_LENGTH:
        raise InvalidExpressionError(f"Expression is too long (maximum {MAX_LENGTH} characters).")
    tokens: list[Token] = []
    i = 0
    while i < len(source):
        ch = source[i]
        if ch.isspace():
            i += 1
        elif ch in "+-*/":
            tokens.append(Token("op", ch, i))
            i += 1
        elif ch == "(":
            tokens.append(Token("lparen", ch, i))
            i += 1
        elif ch == ")":
            tokens.append(Token("rparen", ch, i))
            i += 1
        elif ch == "[":
            end = source.find("]", i + 1)
            if end == -1:
                raise InvalidExpressionError(f"Missing closing ']' for the reference starting at position {i + 1}.")
            name = source[i + 1:end].strip()
            if not name:
                raise InvalidExpressionError(f"Empty reference [] at position {i + 1}.")
            if "[" in name:
                raise InvalidExpressionError(f"Nested '[' inside a reference at position {i + 1}.")
            tokens.append(Token("ref", name, i))
            i = end + 1
        elif ch.isdigit() or ch == ".":
            m = _NUMBER.match(source, i)
            if not m:
                raise InvalidExpressionError(f"Invalid number at position {i + 1}.")
            try:
                Decimal(m.group(0))
            except InvalidOperation as exc:
                raise InvalidExpressionError(f"Invalid number at position {i + 1}.") from exc
            tokens.append(Token("num", m.group(0), i))
            i = m.end()
            if i < len(source) and (source[i].isalpha() or source[i] == "_"):
                raise InvalidExpressionError(f"Unexpected '{source[i]}' after number at position {i + 1}.")
        else:
            raise InvalidExpressionError(
                f"Unexpected character '{ch}' at position {i + 1}. Use [Field Name] to refer to fields; "
                "only + - * / and parentheses are allowed."
            )
    tokens.append(Token("end", "", len(source)))
    return tokens


class _Parser:
    def __init__(self, tokens: list[Token]) -> None:
        self.tokens, self.i, self.nodes = tokens, 0, 0

    def peek(self) -> Token:
        return self.tokens[self.i]

    def take(self) -> Token:
        t = self.tokens[self.i]
        self.i += 1
        return t

    def _count(self, depth: int) -> None:
        self.nodes += 1
        if self.nodes > MAX_NODES:
            raise InvalidExpressionError("Expression is too complex.")
        if depth > MAX_DEPTH:
            raise InvalidExpressionError("Expression is nested too deeply.")

    def expr(self, depth: int = 0) -> Node:
        node = self.term(depth)
        while self.peek().kind == "op" and self.peek().text in "+-":
            op = self.take().text
            node = BinOp(op, node, self.term(depth))
            self._count(depth)
        return node

    def term(self, depth: int) -> Node:
        node = self.unary(depth)
        while self.peek().kind == "op" and self.peek().text in "*/":
            op = self.take().text
            node = BinOp(op, node, self.unary(depth))
            self._count(depth)
        return node

    def unary(self, depth: int) -> Node:
        t = self.peek()
        if t.kind == "op" and t.text in "+-":
            self.take()
            self._count(depth)
            inner = self.unary(depth + 1)
            return Neg(inner) if t.text == "-" else inner
        return self.primary(depth)

    def primary(self, depth: int) -> Node:
        t = self.take()
        self._count(depth)
        if t.kind == "num":
            return Num(Decimal(t.text))
        if t.kind == "ref":
            return Ref(t.text)
        if t.kind == "lparen":
            node = self.expr(depth + 1)
            if self.peek().kind != "rparen":
                raise InvalidExpressionError(f"Missing closing ')' (opened at position {t.pos + 1}).")
            self.take()
            return node
        if t.kind == "end":
            raise InvalidExpressionError("The expression ends unexpectedly; an operand is missing.")
        raise InvalidExpressionError(f"Unexpected '{t.text}' at position {t.pos + 1}; an operand was expected.")


def parse(source: str) -> Node:
    if not source or not source.strip():
        raise InvalidExpressionError("The expression is empty.")
    parser = _Parser(tokenize(source))
    node = parser.expr()
    if parser.peek().kind != "end":
        t = parser.peek()
        raise InvalidExpressionError(f"Unexpected '{t.text}' at position {t.pos + 1}.")
    return node


def collect_refs(node: Node) -> list[str]:
    """Referenced names in first-appearance order, de-duplicated case-insensitively."""
    seen: dict[str, str] = {}

    def walk(n: Node) -> None:
        if isinstance(n, Ref):
            seen.setdefault(n.name.casefold(), n.name)
        elif isinstance(n, Neg):
            walk(n.operand)
        elif isinstance(n, BinOp):
            walk(n.left)
            walk(n.right)

    walk(node)
    return list(seen.values())


def render(node: Node) -> str:
    """Canonical text of the tree (used in traces)."""
    if isinstance(node, Num):
        return format(node.value, "f")
    if isinstance(node, Ref):
        return f"[{node.name}]"
    if isinstance(node, Neg):
        return f"-({render(node.operand)})"
    return f"({render(node.left)} {node.op} {render(node.right)})"
