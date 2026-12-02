#!/usr/bin/env python3
"""Read GitHub JSON with bounded retries; unavailable access exits with 75.

Only reads are retried. Issue comments and other writes must not be replayed
after an ambiguous timeout, since the server might already have applied them.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time


MAX_ATTEMPTS = 4
REQUEST_TIMEOUT = 60
INITIAL_RETRY_DELAY = 2
DEFERRED_EXIT = 75


class GitHubUnavailable(RuntimeError):
    pass


def failure_details(message: str) -> tuple[bool, str]:
    match = re.search(r"\bHTTP\s+(\d{3})\b", message, re.I)
    status = int(match[1]) if match else None
    rate_limited = bool(re.search(r"rate.limit|abuse detection", message, re.I))
    if status is not None:
        return status in (408, 429) or status >= 500 or (status == 403 and rate_limited), f"HTTP {status}"
    network_error = bool(re.search(
        r"timed?\s*out|timeout|deadline exceeded|connection|no such host|name resolution|temporary failure|"
        r"network|unreachable|TLS handshake|unexpected EOF|HTTP/2|remote end closed",
        message, re.I,
    ))
    reason = "rate limit" if rate_limited else "network error" if network_error else "GitHub CLI error"
    return network_error or rate_limited, reason


def read_json(endpoint: str):
    if not endpoint.startswith("repos/") or any(ord(char) < 32 for char in endpoint):
        raise ValueError("Expected a repository API endpoint")
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            result = subprocess.run(
                ["gh", "api", endpoint], text=True, capture_output=True,
                timeout=REQUEST_TIMEOUT, check=False,
            )
        except subprocess.TimeoutExpired:
            retryable, reason = True, "request timed out"
        except OSError:
            retryable, reason = False, "could not start GitHub CLI"
        else:
            if result.returncode < 0:
                raise SystemExit(128 - result.returncode)
            if result.returncode in (129, 130, 143):
                raise SystemExit(result.returncode)
            if result.returncode == 0:
                try:
                    return json.loads(result.stdout)
                except ValueError:
                    retryable, reason = True, "incomplete or invalid JSON response"
            else:
                retryable, reason = failure_details(result.stderr + "\n" + result.stdout)
        if not retryable or attempt == MAX_ATTEMPTS:
            raise GitHubUnavailable(f"GitHub API unavailable ({reason}); request remains queued")
        delay = INITIAL_RETRY_DELAY * 2 ** (attempt - 1)
        # Report only a safe summary, not headers, credentials, or response bodies.
        print(f"GitHub API temporarily unavailable ({reason}); retry {attempt + 1}/{MAX_ATTEMPTS} in {delay}s",
              file=sys.stderr, flush=True)
        time.sleep(delay)
    raise AssertionError("Unreachable retry state")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("endpoint")
    args = parser.parse_args()
    try:
        response = read_json(args.endpoint)
    except GitHubUnavailable as error:
        print(str(error), file=sys.stderr, flush=True)
        return DEFERRED_EXIT
    json.dump(response, sys.stdout)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130)
