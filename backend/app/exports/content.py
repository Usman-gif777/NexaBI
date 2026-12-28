"""Text shared by every renderer, so a KPI or a note reads the same in a PDF, a slide and a spreadsheet."""

from app.exports.data import ExWidget


def kpi_lines(w: ExWidget) -> tuple[str, list[str]]:
    """(headline value, secondary lines) exactly as the dashboard's KPI widget shows them."""
    k = w.result.kpi
    if k is None:
        return "—", [w.result.message or "No value could be calculated."]
    lines: list[str] = []
    if k.value is None:
        lines.append(k.message or "No value could be calculated.")
    cmp = k.comparison or {}
    prev = cmp.get("previous") if isinstance(cmp, dict) else None
    if isinstance(prev, dict):
        text = f"vs {prev.get('label') or 'previous period'}: {prev.get('display') or 'no value'}"
        if cmp.get("percentage_change"):
            text += f" ({cmp['percentage_change']}%)"
        lines.append(text)
    return (k.display if k.display is not None else "—"), lines


def chart_note(w: ExWidget) -> str | None:
    c, s = w.result.chart, w.result.scatter
    if c is not None and c.truncated:
        return f"Showing {c.shown_categories} of {c.total_categories} categories"
    if s is not None and s.truncated:
        return f"Showing {s.shown_points} of {s.total_points} points"
    return None


def table_note(w: ExWidget) -> str | None:
    t = w.result.table
    if t is None:
        return None
    if w.table_truncated or t.truncated:
        return f"Showing {len(t.rows)} of {t.total_rows} rows"
    return None


def widget_status_text(w: ExWidget) -> str | None:
    """A message when the widget has nothing to draw; never a substitute value."""
    r = w.result
    if r.status in ("error", "unavailable", "invalid"):
        return r.message or "This widget could not be calculated."
    if r.kpi is None and r.chart is None and r.scatter is None and r.table is None:
        return r.message or "There is no data to show."
    return None
