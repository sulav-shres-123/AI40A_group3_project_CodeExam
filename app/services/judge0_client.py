"""Talks to our self-hosted Judge0 over HTTP (US-21). Nothing else in the app calls Judge0 directly.

Judge0 runs each program in an isolated sandbox (no network, CPU/wall-time/memory/process limits).
We POST code + stdin and get back one token per run, then GET the results with those tokens.
Code, stdin and output are base64-encoded, so unusual bytes in student output can't break the JSON.
"""
import base64

import requests

# The result fields we ask Judge0 for (it returns nothing else, which keeps replies small).
RESULT_FIELDS = "token,stdout,stderr,compile_output,message,status,time,memory,exit_code"

# Judge0's default MAX_SUBMISSION_BATCH_SIZE (also set in judge0/judge0.conf.example).
MAX_BATCH_SIZE = 20


class Judge0Error(Exception):
    """Judge0 answered, but refused the request (usually a configuration mistake on our side)."""


class Judge0Unavailable(Judge0Error):
    """Judge0 could not be reached, or failed. The caller keeps the submission queued and retries (US-22)."""


def _encode(text):
    return base64.b64encode((text or "").encode("utf-8")).decode("ascii")


def _decode(value):
    if not value:
        return ""
    return base64.b64decode(value).decode("utf-8", errors="replace")


class Judge0Client:
    def __init__(self, base_url, auth_token="", timeout=10, session=None):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = session or requests.Session()
        self.headers = {"Content-Type": "application/json"}
        if auth_token:
            self.headers["X-Auth-Token"] = auth_token   # AUTHN_TOKEN in judge0.conf

    @classmethod
    def from_config(cls, config):
        """Build a client from the Flask config (or any dict with the JUDGE0_* keys)."""
        return cls(config["JUDGE0_URL"], config.get("JUDGE0_AUTH_TOKEN", ""),
                   config.get("JUDGE0_HTTP_TIMEOUT", 10))

    # ---- low level ------------------------------------------------------------------------
    def _request(self, method, path, **kwargs):
        try:
            response = self.session.request(method, self.base_url + path, headers=self.headers,
                                            timeout=self.timeout, **kwargs)
        except requests.RequestException as error:
            raise Judge0Unavailable(f"Cannot reach Judge0 at {self.base_url}: {error}") from error

        if response.status_code in (401, 403):
            raise Judge0Error("Judge0 refused the auth token. Check JUDGE0_AUTH_TOKEN in .env "
                              "matches AUTHN_TOKEN in judge0/judge0.conf.")
        if response.status_code == 422:
            raise Judge0Error(f"Judge0 rejected the request: {response.text[:300]}")
        if response.status_code >= 400:
            raise Judge0Unavailable(f"Judge0 answered {response.status_code}: {response.text[:300]}")
        try:
            return response.json()
        except ValueError as error:
            raise Judge0Unavailable("Judge0 sent a reply that isn't JSON") from error

    # ---- health ---------------------------------------------------------------------------
    def about(self):
        return self._request("GET", "/about")

    def is_alive(self):
        try:
            self.about()
            return True
        except Judge0Error:
            return False

    def languages(self):
        return self._request("GET", "/languages")

    # ---- running code ---------------------------------------------------------------------
    def submit_batch(self, code, stdins, language_id, limits):
        """Queue one run of `code` per stdin. Returns the tokens, in the same order as `stdins`.

        `limits` holds Judge0 field names, e.g. {"cpu_time_limit": 2, "memory_limit": 128000}.
        Network access is never sent: it is switched off for good in judge0.conf.
        """
        if len(stdins) > MAX_BATCH_SIZE:
            raise ValueError(f"At most {MAX_BATCH_SIZE} runs per batch")
        submissions = [
            {"source_code": _encode(code), "language_id": language_id, "stdin": _encode(stdin), **limits}
            for stdin in stdins
        ]
        reply = self._request("POST", "/submissions/batch",
                              params={"base64_encoded": "true"}, json={"submissions": submissions})
        tokens = []
        for item in reply:
            if "token" not in item:
                raise Judge0Error(f"Judge0 refused a run: {item}")
            tokens.append(item["token"])
        return tokens

    def get_batch(self, tokens):
        """Current state of each run, in the same order as `tokens`, with text already decoded."""
        reply = self._request("GET", "/submissions/batch",
                              params={"tokens": ",".join(tokens), "base64_encoded": "true",
                                      "fields": RESULT_FIELDS})
        results = []
        for item in reply.get("submissions", []):
            status = item.get("status") or {}
            results.append({
                "token": item.get("token"),
                "status_id": status.get("id"),
                "status_description": status.get("description", ""),
                "stdout": _decode(item.get("stdout")),
                "stderr": _decode(item.get("stderr")),
                "compile_output": _decode(item.get("compile_output")),
                "message": _decode(item.get("message")),
                "time": float(item["time"]) if item.get("time") else None,   # seconds
                "memory": item.get("memory"),                                 # KB
                "exit_code": item.get("exit_code"),
            })
        return results
