from app.core.exceptions import AppError


class ExportError(AppError):
    status_code = 422
    code = "export_failed"


class ExportInvalidError(ExportError):
    code = "export_invalid"


class ExportTooLargeError(ExportError):
    status_code = 413
    code = "export_too_large"


class ExportBusyError(ExportError):
    status_code = 429
    code = "export_busy"


class ExportRenderError(ExportError):
    status_code = 500
    code = "export_render_failed"


class ExportExpiredError(ExportError):
    status_code = 410
    code = "export_expired"
