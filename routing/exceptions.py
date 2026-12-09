from rest_framework.exceptions import ValidationError
from rest_framework.views import exception_handler


def _first_error(errors, field=None):
    if isinstance(errors, dict):
        for key, value in errors.items():
            message = _first_error(value, None if key == "non_field_errors" else key)
            if message:
                return message
        return None
    if isinstance(errors, list):
        return _first_error(errors[0], field) if errors else None
    return f"{field}: {errors}" if field else str(errors)


def api_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        return None

    if isinstance(exc, ValidationError):
        response.data = {
            "error": _first_error(response.data) or "Invalid request.",
            "details": response.data,
        }
    elif isinstance(response.data, dict) and "detail" in response.data:
        response.data = {"error": str(response.data["detail"])}

    return response
