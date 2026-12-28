"""Deterministic header-row detection.

Score = 0.20*fill + 0.15*overlap + 0.25*text + 0.10*unique + 0.05*short + 0.15*consistency
        + 0.10*contrast, with a +0.06 prior for the first non-blank row, a x0.2 penalty for
single-cell rows above a wider table (titles) and a x0.3 gate when under half the cells are text.
A pseudo-candidate "no header" (row 0) competes: 0.55 if the first non-blank row looks like data
(text ratio < 0.5), else 0.10. confidence = best - 2*max(0, 0.10 - margin over runner-up);
below 0.75 the result is flagged needs_confirmation. Pure function; same input -> same output.
"""

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from app.modules.ingestion.services.type_inference import classify

SAMPLE_ROWS = 60
MAX_CANDIDATE_ROW = 30
LOOKAHEAD = 20
CONFIRM_THRESHOLD = 0.75
WEIGHTS = {"fill": 0.20, "overlap": 0.15, "text": 0.25, "unique": 0.10, "short": 0.05,
           "consistency": 0.15, "contrast": 0.10}


@dataclass
class HeaderCandidate:
    row: int  # 1-based sheet row; 0 = no header
    score: float
    preview: list[str]
    reasons: list[str]


@dataclass
class HeaderDetection:
    header_row: int
    confidence: float
    needs_confirmation: bool
    candidates: list[HeaderCandidate] = field(default_factory=list)


def _nonempty(row: list[Any]) -> list[int]:
    return [i for i, v in enumerate(row) if v is not None]


def _is_text(v: Any) -> bool:
    return classify(v, True)[0] == "text"


def _preview(row: list[Any], limit: int = 8) -> list[str]:
    return ["" if v is None else str(v)[:40] for v in row[:limit]]


def _score_row(rows: list[list[Any]], i: int, first_nonblank: int) -> tuple[float, dict[str, float], list[str]]:
    row = rows[i]
    cols = _nonempty(row)
    data = [r for r in rows[i + 1: i + 1 + LOOKAHEAD * 2] if _nonempty(r)][:LOOKAHEAD]
    width = max([len(_nonempty(r)) for r in data] + [len(cols)])
    n = len(cols)
    f = {}
    f["fill"] = min(1.0, n / max(1, width))
    f["overlap"] = (sum(1 for c in cols if any(c < len(r) and r[c] is not None for r in data)) / n) if data else 0.0
    f["text"] = sum(1 for c in cols if _is_text(row[c])) / n
    f["unique"] = len({str(row[c]).strip().casefold() for c in cols}) / n
    f["short"] = sum(1 for c in cols if len(str(row[c])) <= 40) / n
    consist, contrast_hits = [], 0
    for c in cols:
        kinds = [classify(r[c], True)[0] for r in data if c < len(r) and r[c] is not None]
        if not kinds:
            continue
        top, cnt = Counter(kinds).most_common(1)[0]
        consist.append(cnt / len(kinds))
        if top != "text":
            contrast_hits += 1
    f["consistency"] = sum(consist) / len(consist) if consist else 0.0
    f["contrast"] = contrast_hits / n if contrast_hits else (0.3 if f["unique"] == 1.0 and f["text"] == 1.0 else 0.0)
    score = sum(WEIGHTS[k] * v for k, v in f.items())
    reasons = []
    if i == first_nonblank:
        score += 0.06
        reasons.append("first non-blank row")
    if n == 1 and width > 1:
        score *= 0.2
        reasons.append("single cell above a wider table (looks like a title)")
    if f["text"] < 0.5:
        score *= 0.3
        reasons.append("fewer than half the cells are text")
    if f["text"] >= 0.9:
        reasons.append("cells are text labels")
    if f["unique"] == 1.0 and n > 1:
        reasons.append("all labels unique")
    if f["contrast"] >= 0.5:
        reasons.append("rows below hold numbers/dates under text labels")
    if f["overlap"] >= 0.9 and data:
        reasons.append("columns line up with the data below")
    if not data:
        reasons.append("no data rows below")
    return round(min(score, 1.0), 4), f, reasons


def detect_header(rows: list[list[Any]]) -> HeaderDetection:
    """rows: sample from sheet row 1 (blank rows are empty lists)."""
    nonblank = [i for i, r in enumerate(rows) if _nonempty(r)]
    if not nonblank:
        return HeaderDetection(0, 0.0, False, [])
    first = nonblank[0]
    cands: list[HeaderCandidate] = []
    first_text = 0.0
    for i in nonblank:
        if i > MAX_CANDIDATE_ROW:
            break
        score, feats, reasons = _score_row(rows, i, first)
        if i == first:
            first_text = feats["text"]
        cands.append(HeaderCandidate(i + 1, score, _preview(rows[i]), reasons))
    none_score = 0.55 if first_text < 0.5 else 0.10
    cands.append(HeaderCandidate(0, none_score, _preview(rows[first]),
                                 ["no header: first row looks like data" if none_score > 0.2 else "treat all rows as data"]))
    cands.sort(key=lambda c: (-c.score, c.row if c.row else 10**6))
    best, second = cands[0], (cands[1] if len(cands) > 1 else None)
    margin = best.score - second.score if second else best.score
    confidence = max(0.0, min(1.0, best.score - 2 * max(0.0, 0.10 - margin)))
    confidence = round(confidence, 4)
    return HeaderDetection(best.row, confidence, confidence < CONFIRM_THRESHOLD, cands[:5])
