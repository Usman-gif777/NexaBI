"""Row-wise evaluation of a parsed expression with Decimal arithmetic.

Rules: any empty operand -> empty result (never 0); division by zero -> empty result, counted and
reported (never inf, never 0); references must be numeric columns or other measures.
"""

from decimal import Decimal, DivisionByZero, InvalidOperation

from app.modules.bi_engine.dataset import ColumnData, Dataset, MeasureDef, MeasureEval
from app.modules.bi_engine.exceptions import (
    InvalidExpressionError,
    UnsupportedFieldError,
)
from app.modules.bi_engine.expressions.parser import (
    BinOp,
    Neg,
    Node,
    Num,
    Ref,
    collect_refs,
    parse,
)
from app.modules.bi_engine.precision import CTX, ZERO
from app.modules.bi_engine.types import NUMERIC_TYPES


class _Ctx:
    def __init__(self, dataset: Dataset) -> None:
        self.ds = dataset
        self.dz_rows: list[int] = []
        self.dz_count = 0
        self.cols: dict[str, ColumnData] = {}


def resolve_reference(ds: Dataset, name: str) -> ColumnData:
    kind, ident = ds.resolve_name(name)
    if kind == "measure":
        return ds.measure_eval(ident).column
    col = ds.column(ident)
    assert col is not None
    if col.type not in NUMERIC_TYPES:
        raise UnsupportedFieldError(
            f"Field [{col.name}] has type '{col.type}' and cannot be used in arithmetic. "
            "Only integer, decimal, currency and percentage columns are numeric."
        )
    return col


def _constant(node: Node) -> Decimal | None:
    """Value of a constant-only subtree, or None when it involves a reference or divides by zero."""
    if isinstance(node, Num):
        return node.value
    if isinstance(node, Ref):
        return None
    if isinstance(node, Neg):
        v = _constant(node.operand)
        return None if v is None else -v
    left, right = _constant(node.left), _constant(node.right)
    if left is None or right is None:
        return None
    if node.op == "/":
        return None if right == 0 else CTX.divide(left, right)
    return {"+": CTX.add, "-": CTX.subtract, "*": CTX.multiply}[node.op](left, right)


def check_static(node: Node) -> None:
    if isinstance(node, Neg):
        check_static(node.operand)
    elif isinstance(node, BinOp):
        check_static(node.left)
        check_static(node.right)
        if node.op == "/":
            denominator = _constant(node.right)
            if denominator is not None and denominator == 0:
                raise InvalidExpressionError("The expression divides by a constant zero.")
            if isinstance(node.right, (Num, Neg, BinOp)) and denominator is None and not collect_refs(node.right):
                raise InvalidExpressionError("The expression divides by zero.")


def _eval(node: Node, ctx: _Ctx) -> Decimal | list[Decimal | None]:
    if isinstance(node, Num):
        return node.value
    if isinstance(node, Ref):
        col = ctx.cols[node.name.casefold()]
        return col.values
    if isinstance(node, Neg):
        v = _eval(node.operand, ctx)
        if isinstance(v, list):
            return [None if x is None else -x for x in v]
        return -v
    left, right = _eval(node.left, ctx), _eval(node.right, ctx)
    n = ctx.ds.n_rows
    if not isinstance(left, list) and not isinstance(right, list):
        if node.op == "/":
            if right == 0:
                raise InvalidExpressionError("The expression divides by a constant zero.")
            return CTX.divide(left, right)
        return {"+": CTX.add, "-": CTX.subtract, "*": CTX.multiply}[node.op](left, right)
    out: list[Decimal | None] = []
    for i in range(n):
        if i % 5000 == 0:
            ctx.ds.check_deadline()
        a = left[i] if isinstance(left, list) else left
        b = right[i] if isinstance(right, list) else right
        if a is None or b is None:
            out.append(None)
        elif node.op == "/":
            if b == ZERO:
                ctx.dz_count += 1
                if len(ctx.dz_rows) < 20:
                    ctx.dz_rows.append(i)
                out.append(None)
            else:
                try:
                    out.append(CTX.divide(a, b))
                except (DivisionByZero, InvalidOperation):  # pragma: no cover - guarded above
                    ctx.dz_count += 1
                    out.append(None)
        elif node.op == "+":
            out.append(CTX.add(a, b))
        elif node.op == "-":
            out.append(CTX.subtract(a, b))
        else:
            out.append(CTX.multiply(a, b))
    return out


def evaluate_expression(ds: Dataset, expression: str, *, measure_id: str | None = None) -> MeasureEval:
    node = parse(expression)
    check_static(node)
    ctx = _Ctx(ds)
    for name in collect_refs(node):
        ctx.cols[name.casefold()] = resolve_reference(ds, name)
    result = _eval(node, ctx)
    n = ds.n_rows
    values = result if isinstance(result, list) else [result] * n
    column = ColumnData(measure_id or "expression", "expression", "decimal", values, kind="measure")
    return MeasureEval(
        column=column,
        null_rows=sum(1 for v in values if v is None) - ctx.dz_count,
        division_by_zero_rows=list(ctx.dz_rows),
        division_by_zero_count=ctx.dz_count,
    )


def evaluate_measure(ds: Dataset, mdef: MeasureDef) -> MeasureEval:
    ev = evaluate_expression(ds, mdef.expression, measure_id=mdef.id)
    ev.column.name = mdef.name
    return ev
