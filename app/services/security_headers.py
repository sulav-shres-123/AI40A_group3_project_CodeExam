"""Security headers sent with every response.

The Content-Security-Policy is a second line of defence behind Jinja's escaping: even if some
teacher or student text ever reached a page unescaped, the browser would refuse to run it,
because only our own script files and the inline scripts carrying this response's nonce may run.

The exam workspace and its Python console worker need more: Monaco and Pyodide come from
jsDelivr, and Pyodide is WebAssembly. They are recognised by the isolation header they already
carry (isolation.py), so every other page keeps the strict policy.
"""
import secrets

from flask import g, request

CDN = "https://cdn.jsdelivr.net"

HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",                    # no other site may frame us (clickjacking)
    "Referrer-Policy": "same-origin",             # Flask-WTF needs the referrer on HTTPS posts
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


def csp_nonce():
    """One random value per response; templates put it on their few inline scripts."""
    if "csp_nonce" not in g:
        g.csp_nonce = secrets.token_urlsafe(16)
    return g.csp_nonce


def content_security_policy(nonce=None, uses_cdn=False):
    cdn = f" {CDN}" if uses_cdn else ""
    script = "script-src 'self'" + (f" 'nonce-{nonce}'" if nonce else "")
    if uses_cdn:
        script += f"{cdn} 'wasm-unsafe-eval'"
    return "; ".join([
        "default-src 'self'",
        script,
        # Templates set a few widths with style="--v: ..", and Monaco adds its own styles.
        f"style-src 'self' 'unsafe-inline'{cdn}",
        f"font-src 'self' data:{cdn}",
        "img-src 'self' data:",
        f"connect-src 'self'{cdn}",
        "worker-src 'self'" + (" blob:" if uses_cdn else ""),
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ])


def register_security_headers(app):
    @app.context_processor
    def inject_nonce():
        return {"csp_nonce": csp_nonce}

    @app.after_request
    def add_security_headers(response):
        for name, value in HEADERS.items():
            response.headers.setdefault(name, value)
        uses_cdn = "Cross-Origin-Embedder-Policy" in response.headers
        response.headers.setdefault(
            "Content-Security-Policy",
            content_security_policy(g.get("csp_nonce"), uses_cdn=uses_cdn))
        if request.is_secure:
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
        return response
