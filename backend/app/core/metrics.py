from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from starlette.responses import Response

HTTP_REQUEST_COUNT = Counter(
    "smartattend_http_requests_total",
    "Total HTTP requests processed",
    ["method", "path", "status_code"],
)

HTTP_REQUEST_LATENCY = Histogram(
    "smartattend_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "path"],
)


def metrics_response() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
