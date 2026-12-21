"""One JSON tool request on stdin, one JSON response on stdout. Local API only."""
import argparse
from http.client import HTTPConnection
import json
import re
import sys
from urllib.parse import urlencode

TOOLS = {
    "find_variants_v1": ("GET", "/api/v1/variants"),
    "search_glyphs_v1": ("GET", "/api/v1/glyphs"),
    "read_glyph_v1": ("GET", "/api/v1/glyphs/"),
    "create_artwork_v1": ("POST", "/api/v1/works"),
}


def invoke(port: int, request: dict) -> tuple[int, dict]:
    if not isinstance(request, dict) or request.get("tool") not in TOOLS:
        raise ValueError("Expected one of " + ", ".join(TOOLS))
    method, path = TOOLS[request["tool"]]
    arguments = request.get("arguments", {})
    if not isinstance(arguments, dict):
        raise ValueError("arguments must be an object")
    body = None
    if request["tool"] == "read_glyph_v1":
        glyph_id = arguments.get("glyph_id")
        if (set(arguments) != {"glyph_id"} or not isinstance(glyph_id, str)
                or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,127}", glyph_id)):
            raise ValueError("Expected a single stored glyph_id")
        path += glyph_id
    elif method == "GET":
        path += "?" + urlencode(arguments)
    else:
        body = json.dumps(arguments, allow_nan=False).encode()
    connection = HTTPConnection("127.0.0.1", port, timeout=90)
    try:
        connection.request(method, path, body, {"Content-Type": "application/json"})
        response = connection.getresponse()
        return response.status, json.loads(response.read())
    finally:
        connection.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    try:
        raw = sys.stdin.buffer.read(65537)
        if len(raw) > 65536:
            raise ValueError("Tool request exceeds 64 KiB")
        status, result = invoke(args.port, json.loads(raw))
    except (OSError, ValueError, TypeError, OverflowError) as exc:
        status, result = 400, {"detail": str(exc)}
    print(json.dumps({"status": status, "result": result}, ensure_ascii=True))
    return int(status != 200)


if __name__ == "__main__":
    raise SystemExit(main())
