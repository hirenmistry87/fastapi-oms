"""Domain exceptions. Each maps to a clean JSON error response in app.main."""


class AppError(Exception):
    status_code = 400
    code = "bad_request"

    def __init__(self, detail: str, *, code: str | None = None, headers: dict | None = None):
        super().__init__(detail)
        self.detail = detail
        self.headers = headers
        if code:
            self.code = code


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"


class ConflictError(AppError):
    status_code = 409
    code = "conflict"


class UnauthorizedError(AppError):
    status_code = 401
    code = "unauthorized"

    def __init__(self, detail: str = "Could not validate credentials", **kw):
        super().__init__(detail, headers={"WWW-Authenticate": "Bearer"}, **kw)


class ForbiddenError(AppError):
    status_code = 403
    code = "forbidden"

    def __init__(self, detail: str = "Not enough permissions", **kw):
        super().__init__(detail, **kw)
