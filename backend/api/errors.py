"""Consistent, human-readable error responses for request validation failures."""
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


def _field_name(loc: tuple) -> str | None:
    # loc looks like ("body", "nationality") or ("query", "page"); ("body",) for model-level errors.
    parts = [str(p) for p in loc[1:]] if loc and loc[0] in {"body", "query", "path"} else [str(p) for p in loc]
    return ".".join(parts) or None


def _message(err: dict, field: str | None) -> str:
    err_type = err.get("type", "")
    label = (field or "request body").replace("_", " ").capitalize()
    if err_type == "missing":
        return f"{label} is required"
    if err_type == "extra_forbidden":
        return f"Unknown field '{field}'"
    msg = err.get("msg", "Invalid value")
    return msg.removeprefix("Value error, ")


def format_validation_errors(errors: list[dict]) -> list[dict]:
    formatted = []
    for err in errors:
        field = _field_name(tuple(err.get("loc", ())))
        formatted.append({"field": field, "message": _message(err, field)})
    return formatted


async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    errors = exc.errors()
    if any(e.get("type") == "json_invalid" for e in errors):
        return JSONResponse(
            status_code=400,
            content={"detail": "Malformed JSON body", "errors": []},
        )
    return JSONResponse(
        status_code=422,
        content={"detail": "Validation failed", "errors": format_validation_errors(errors)},
    )


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
