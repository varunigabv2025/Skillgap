import json
import logging
import time
import uuid


logger = logging.getLogger("skillgap.http")


class RequestContextMiddleware:
    """Bound request bodies, attach request metadata, and log no client secrets."""

    def __init__(self, app, max_request_bytes: int):
        self.app = app
        self.max_request_bytes = max_request_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        supplied_request_id = next((value for key, value in scope["headers"]
                                    if key.lower() == b"x-request-id"), b"")
        try:
            # Accept only opaque UUIDs from trusted upstreams; never echo arbitrary client data to logs.
            request_id = str(uuid.UUID(supplied_request_id.decode("ascii")))
        except (ValueError, UnicodeDecodeError, AttributeError):
            request_id = str(uuid.uuid4())
        scope.setdefault("state", {})["request_id"] = request_id
        body_parts = []
        body_size = 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            if message["type"] != "http.request":
                continue
            part = message.get("body", b"")
            body_size += len(part)
            if body_size > self.max_request_bytes:
                payload = json.dumps({"error": {"code": "request_too_large",
                    "message": "Request body exceeds the configured limit.", "request_id": request_id}}).encode()
                await send({"type": "http.response.start", "status": 413,
                    "headers": [(b"content-type", b"application/json"),
                                (b"content-length", str(len(payload)).encode()),
                                (b"x-request-id", request_id.encode("latin-1", errors="replace"))]})
                await send({"type": "http.response.body", "body": payload})
                logger.info("request rejected request_id=%s method=%s status=413",
                            request_id, scope["method"])
                return
            body_parts.append(part)
            if not message.get("more_body", False):
                break

        replay = [{"type": "http.request", "body": b"".join(body_parts), "more_body": False}]

        async def replay_receive():
            if replay:
                return replay.pop(0)
            return await receive()

        started = time.perf_counter()
        status_code = 500

        async def add_response_context(message):
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                headers = list(message.get("headers", []))
                headers = [(key, value) for key, value in headers if key.lower() != b"x-request-id"]
                headers.append((b"x-request-id", request_id.encode("latin-1", errors="replace")))
                message["headers"] = headers
            await send(message)

        try:
            await self.app(scope, replay_receive, add_response_context)
        finally:
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            logger.info("request complete request_id=%s method=%s status=%s duration_ms=%s",
                        request_id, scope["method"], status_code, elapsed_ms)
