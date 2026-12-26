"""Production entry point. Start the website with:  python serve.py

Waitress is a production WSGI server that runs on Windows and Linux. It listens on this
machine only; Caddy sits in front of it, holds the HTTPS certificate and passes requests on
(deploy/Caddyfile). Nothing is seeded here and debug mode is never on.
"""
import os

from waitress import serve

from app import create_app


def server_options():
    return {
        "host": "127.0.0.1",
        "port": int(os.getenv("WEB_PORT", "8000")),
        "threads": int(os.getenv("WEB_THREADS", "8")),
        "ident": None,                       # don't announce the server software
        # Only Caddy, on this machine, may say who the visitor is and that they used HTTPS.
        "trusted_proxy": "127.0.0.1",
        "trusted_proxy_count": 1,
        "trusted_proxy_headers": {"x-forwarded-for", "x-forwarded-proto", "x-forwarded-host"},
        "clear_untrusted_proxy_headers": True,
    }


def main():
    app = create_app()
    if app.config["APP_ENV"] != "production":
        raise SystemExit("Set APP_ENV=production before using serve.py "
                         "(python run.py is the development server).")
    options = server_options()
    print(f"CodeExam is running on http://{options['host']}:{options['port']} "
          f"with {options['threads']} threads")
    serve(app, **options)


if __name__ == "__main__":
    main()
