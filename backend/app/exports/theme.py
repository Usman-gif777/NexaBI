"""Export themes and bundled fonts. DejaVu Sans ships with matplotlib, so text renders the same on every machine and
supports far more than Latin-1 (no missing-glyph boxes for names with accents or other scripts)."""

import os
from dataclasses import dataclass
from functools import lru_cache

import matplotlib

FONT_DIR = os.path.join(os.path.dirname(matplotlib.__file__), "mpl-data", "fonts", "ttf")
FONT_REGULAR = os.path.join(FONT_DIR, "DejaVuSans.ttf")
FONT_BOLD = os.path.join(FONT_DIR, "DejaVuSans-Bold.ttf")


@dataclass(frozen=True)
class Theme:
    name: str
    page: str  # page / canvas background
    surface: str  # cards
    border: str
    text: str
    muted: str
    accent: str
    grid: str
    header_bg: str
    header_text: str
    zebra: str
    good: str
    bad: str
    palette: tuple[str, ...]


LIGHT = Theme(
    "light", "#F4F6FA", "#FFFFFF", "#D9DEE8", "#111827", "#5B6475", "#2563EB", "#E5E8EF", "#1E293B", "#FFFFFF", "#F6F8FC",
    "#15803D", "#B91C1C",
    ("#2563EB", "#F59E0B", "#10B981", "#8B5CF6", "#EF4444", "#06B6D4", "#EC4899", "#64748B"),
)
DARK = Theme(
    "dark", "#0B1220", "#151E30", "#2A3550", "#E5E9F2", "#9AA5BC", "#60A5FA", "#27324A", "#223153", "#F1F5F9", "#1A2438",
    "#4ADE80", "#F87171",
    ("#60A5FA", "#FBBF24", "#34D399", "#A78BFA", "#F87171", "#22D3EE", "#F472B6", "#94A3B8"),
)


def theme_of(name: str) -> Theme:
    return DARK if name == "dark" else LIGHT


@lru_cache
def register_pdf_fonts() -> tuple[str, str]:
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    pdfmetrics.registerFont(TTFont("NexaSans", FONT_REGULAR))
    pdfmetrics.registerFont(TTFont("NexaSans-Bold", FONT_BOLD))
    pdfmetrics.registerFontFamily("NexaSans", normal="NexaSans", bold="NexaSans-Bold", italic="NexaSans", boldItalic="NexaSans-Bold")
    return "NexaSans", "NexaSans-Bold"
