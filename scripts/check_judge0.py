"""Check that Judge0 is set up correctly (US-21). Run from the project root with the venv on:

    python -m scripts.check_judge0

It checks the connection and the token, lists the Python language ids, and runs three tiny programs:
one that should pass, one that should hit the time limit, and one that tries the network.
"""
import sys

from app import create_app
from app.services.judge0_client import Judge0Client, Judge0Error
from app.services.sandbox import TestCase, run_tests


def main():
    app = create_app()
    cfg = app.config
    client = Judge0Client.from_config(cfg)
    print(f"Judge0 URL: {cfg['JUDGE0_URL']}")

    try:
        about = client.about()
    except Judge0Error as error:
        print(f"FAIL {error}")
        print("  Is Judge0 running?  cd judge0  then  docker compose up -d")
        return 1
    print(f"OK   Reachable: Judge0 {about.get('version', '?')}")

    try:
        pythons = [lang for lang in client.languages() if "python" in lang["name"].lower()]
    except Judge0Error as error:
        print(f"FAIL {error}")
        return 1
    print("OK   Token accepted. Python languages:")
    for lang in pythons:
        marker = "   <- JUDGE0_PYTHON_LANGUAGE_ID" if lang["id"] == cfg["JUDGE0_PYTHON_LANGUAGE_ID"] else ""
        print(f"    {lang['id']}: {lang['name']}{marker}")

    checks = [
        ("hello", 'print("hello")', "Accepted"),
        ("infinite loop", "while True:\n    pass", "Time Limit"),
        ("network", 'import urllib.request\nurllib.request.urlopen("http://example.com", timeout=3)',
         "Runtime Error"),
    ]
    ok = True
    with app.app_context():
        for name, code, wanted in checks:
            result = run_tests(code, [TestCase(id=name, stdin="")])[0]
            good = result.status == wanted
            ok = ok and good
            print(f"{'OK  ' if good else 'FAIL'} {name}: {result.status} (expected {wanted})")
            if not good:
                print("    stderr:", (result.stderr or "").strip()[:300])
    if not ok:
        print("\nSome checks failed. If every run is an Internal Error, see judge0/README.md (cgroup v1 on Windows).")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
