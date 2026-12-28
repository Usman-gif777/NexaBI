from app.core.exceptions import AppError


class CalculationError(AppError):
    status_code = 422
    code = "calculation_error"


class InvalidExpressionError(AppError):
    status_code = 422
    code = "invalid_expression"


class InvalidFilterError(AppError):
    status_code = 422
    code = "invalid_filter"


class UnsupportedFieldError(AppError):
    status_code = 422
    code = "unsupported_field"


class CircularReferenceError(AppError):
    status_code = 422
    code = "circular_reference"


class CalculationTimeoutError(AppError):
    status_code = 504
    code = "calculation_timeout"
