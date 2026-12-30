"""Errors surfaced to applications. Never embed request URLs or raw responses."""


class QGError(Exception):
    """Base error for requests to QG.NET."""


class TransportError(QGError):
    """The request may have reached the server, even when no reply arrived."""


class ResponseError(QGError):
    """The response did not match the documented API format."""


_HINTS = {
    "INVALID_PARAMETER": "Check the request parameters.",
    "INVALID_KEY": "Check the product key and its expiry date.",
    "UNAVAILABLE_KEY": "Check the product status.",
    "KEY_BLOCK": "The product key is blocked.",
    "ACCESS_DENY": "Check the plan and API permissions.",
    "API_AUTH_DENY": "Check the API authorization settings in the QG.NET console.",
    "REQUEST_LIMIT_EXCEEDED": "Reduce the request frequency.",
    "BALANCE_INSUFFICIENT": "Check the remaining quota.",
    "NO_RESOURCE_FOUND": "Check availability for this region and ISP.",
    "EXTRACT_LIMIT_EXCEEDED": "Check the extraction quota.",
}


class APIError(QGError):
    """Business error, including errors returned on HTTP 4xx."""

    def __init__(self, code: str, request_id: str | None, status: int):
        self.code = code
        self.request_id = request_id
        self.status = status
        hint = _HINTS.get(code, "Check the QG.NET API error reference.")
        ticket = f" (request_id={request_id})" if request_id else ""
        super().__init__(f"{code} [HTTP {status}]{ticket} {hint}")
