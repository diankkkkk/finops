"""Simple HTTP server for serving the built React app on Databricks Apps."""
import os
import http.server
import socketserver

PORT = int(os.environ.get("DATABRICKS_APP_PORT", 8000))
DIRECTORY = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dist")


class SPAHandler(http.server.SimpleHTTPRequestHandler):
    """Handler that serves SPA - falls back to index.html for non-file routes."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=DIRECTORY, **kwargs)

    def do_GET(self):
        # Try serving the file directly
        path = os.path.join(DIRECTORY, self.path.lstrip("/"))
        if os.path.isfile(path):
            super().do_GET()
        else:
            # SPA fallback - serve index.html
            self.path = "/index.html"
            super().do_GET()


with socketserver.TCPServer(("0.0.0.0", PORT), SPAHandler) as httpd:
    print(f"RWA Reconciliation Dashboard serving on port {PORT}")
    httpd.serve_forever()
