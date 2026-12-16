"""Cross-origin isolation for the live Python console (US-15).

The exam's "Run code" runs Python in the browser with Pyodide. For input() to pause and
wait for the student, the console worker blocks on a SharedArrayBuffer, and browsers only
allow SharedArrayBuffer on a page that is "cross-origin isolated". A page is isolated when
it (and its worker script) is sent with these two headers:

- Cross-Origin-Opener-Policy: same-origin     the page gets its own browsing group
- Cross-Origin-Embedder-Policy: require-corp  every file from another site must allow it

Only the exam workspace and the console worker get them; other pages are unchanged. Every
outside file the workspace loads (jsDelivr for Monaco and Pyodide, Google Fonts) already
sends Cross-Origin-Resource-Policy: cross-origin, so they keep loading.
"""
from flask import request

ISOLATION_HEADERS = {
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Embedder-Policy": "require-corp",
}

# Static files that run inside the isolated page as a worker, so they need the headers too.
ISOLATED_STATIC_FILES = {"js/python_worker.js"}


def isolate(response):
    """Add the cross-origin isolation headers to one response and return it."""
    response.headers.update(ISOLATION_HEADERS)
    return response


def register_isolation(app):
    """Send the headers with the console worker script (a static file)."""
    @app.after_request
    def isolate_worker_script(response):
        if (request.endpoint == "static"
                and (request.view_args or {}).get("filename") in ISOLATED_STATIC_FILES):
            isolate(response)
        return response
