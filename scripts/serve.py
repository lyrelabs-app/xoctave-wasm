#!/usr/bin/env python3
"""Static HTTP server with WASM MIME types and COOP/COEP headers."""
import argparse
import http.server
import socketserver


class WasmHandler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".wasm": "application/wasm",
        ".mjs": "text/javascript",
        ".js": "text/javascript",
        ".json": "application/json",
    }

    def end_headers(self):
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Embedder-Policy", "require-corp")
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()


class ReusableTCPServer(socketserver.TCPServer):
    allow_reuse_address = True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dir", default="dist-pages")
    parser.add_argument("--port", type=int, default=8184)
    args = parser.parse_args()
    handler = lambda *a, **kw: WasmHandler(*a, directory=args.dir, **kw)
    with ReusableTCPServer(("127.0.0.1", args.port), handler) as httpd:
        print(f"Serving {args.dir} at http://127.0.0.1:{args.port}", flush=True)
        httpd.serve_forever()


if __name__ == "__main__":
    main()
