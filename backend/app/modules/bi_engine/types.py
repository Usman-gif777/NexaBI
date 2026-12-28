NUMERIC_TYPES = frozenset({"integer", "decimal", "currency", "percentage"})
DATE_TYPES = frozenset({"date", "datetime"})
ENGINE_VERSION = "1.0"


def kind_of(column_type: str) -> str | None:
    """Filter/aggregation family of an inferred column type (None = unsupported)."""
    if column_type in NUMERIC_TYPES:
        return "numeric"
    if column_type in DATE_TYPES:
        return "date"
    if column_type == "text":
        return "text"
    if column_type == "boolean":
        return "boolean"
    return None
