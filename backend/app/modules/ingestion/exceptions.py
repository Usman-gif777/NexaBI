from app.core.exceptions import AppError


class UnsupportedFormatError(AppError):
    status_code = 422
    code = "unsupported_format"


class CorruptedFileError(AppError):
    status_code = 422
    code = "corrupted_file"


class ProcessingLimitError(AppError):
    status_code = 422
    code = "processing_limit_exceeded"


class ProcessingTimeoutError(AppError):
    status_code = 504
    code = "processing_timeout"


class InvalidHeaderRowError(AppError):
    status_code = 422
    code = "invalid_header_row"
