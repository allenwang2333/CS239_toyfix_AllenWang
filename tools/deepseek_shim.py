"""Loopback shim between PolicyWeave and DeepSeek.

DeepSeek rejects response_format type json_schema, which PolicyWeave's
Chat Completions planning stages send. This shim rewrites that one case to
json_object and puts the schema in the system prompt (the same fallback
PolicyWeave uses for Messages). Everything else, including streamed
/responses calls, is forwarded unchanged. The shim stores no credentials;
it forwards the caller's Authorization header.

  python3 deepseek_shim.py [--port 8787]
"""

import argparse
import http.client
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

UPSTREAM = "api.deepseek.com"
SCHEMA_NOTE = "\nReturn exactly one JSON object matching this JSON Schema. Do not use Markdown.\n"
FORWARD_HEADERS = {"authorization", "content-type", "accept", "openai-beta", "user-agent",
                   "originator", "session_id", "version"}
HOP_HEADERS = {"connection", "transfer-encoding", "content-length", "keep-alive", "content-encoding"}


def rewrite_schema_request(body: bytes) -> tuple[bytes, bool]:
    payload = json.loads(body)
    fmt = payload.get("response_format") or {}
    if fmt.get("type") != "json_schema":
        return body, False
    schema = json.dumps(fmt["json_schema"]["schema"])
    payload["response_format"] = {"type": "json_object"}
    messages = payload.get("messages") or []
    system = next((m for m in messages if m.get("role") == "system"), None)
    if system is None:
        messages.insert(0, {"role": "system", "content": SCHEMA_NOTE.strip() + "\n" + schema})
    else:
        system["content"] = (system.get("content") or "") + SCHEMA_NOTE + schema
    payload["messages"] = messages
    return json.dumps(payload).encode(), True


class Shim(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _forward(self):
        path = self.path[3:] if self.path.startswith("/v1/") else self.path
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else None
        rewritten = False
        if body and path.rstrip("/").endswith("/chat/completions"):
            body, rewritten = rewrite_schema_request(body)
        headers = {k: v for k, v in self.headers.items() if k.lower() in FORWARD_HEADERS}
        headers["Accept-Encoding"] = "identity"
        if body is not None:
            headers["Content-Length"] = str(len(body))
        upstream = http.client.HTTPSConnection(UPSTREAM, timeout=3600)
        try:
            upstream.request(self.command, path, body=body, headers=headers)
            resp = upstream.getresponse()
            self.send_response(resp.status)
            for k, v in resp.getheaders():
                if k.lower() not in HOP_HEADERS:
                    self.send_header(k, v)
            # Re-chunk so streamed /responses events reach the client as they arrive.
            self.send_header("Transfer-Encoding", "chunked")
            self.send_header("Connection", "close")
            self.end_headers()
            while chunk := resp.read1(65536):
                self.wfile.write(b"%x\r\n%s\r\n" % (len(chunk), chunk))
                self.wfile.flush()
            self.wfile.write(b"0\r\n\r\n")
            self.wfile.flush()
            self.log_message("%s %s -> %s%s", self.command, path, resp.status,
                             " (json_schema->json_object)" if rewritten else "")
        finally:
            upstream.close()
            self.close_connection = True

    do_GET = do_POST = _forward

    def log_request(self, *args):
        pass  # _forward logs one line per call, without headers


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=8787)
    args = ap.parse_args()
    ThreadingHTTPServer(("127.0.0.1", args.port), Shim).serve_forever()


if __name__ == "__main__":
    main()
