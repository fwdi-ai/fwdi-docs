#!/usr/bin/env python3
"""Verify published Forward Intelligence Mintlify documentation routes, canonical links, and brand hygiene."""

from __future__ import annotations

import argparse
from html.parser import HTMLParser
import re
import sys
import time
import urllib.error
import urllib.request

DEFAULT_BASE_URL = "https://fwdi.ai/docs"
DEFAULT_ROUTES: tuple[str, ...] = (
    "",
    "/guides/quickstart",
    "/cli/overview",
    "/cli/auth",
    "/cli/inference",
    "/sdk/overview",
    "/api-reference/overview",
    "/api-reference/chat-completions",
)

RETIRED_BRAND_TERMS: tuple[str, ...] = (
    "Forlex Grid",
    "Forlex Labs",
    "Axiom Cloud",
    "forwardintelligence.ai",
)
_RETIRED_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (term, re.compile(re.escape(term), re.IGNORECASE)) for term in RETIRED_BRAND_TERMS
)


class _CanonicalLinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.canonicals: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "link":
            return
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        rel_tokens = {tok.strip().lower() for tok in attr_map.get("rel", "").split()}
        href = attr_map.get("href", "").strip()
        if "canonical" in rel_tokens and href:
            self.canonicals.append(href)


def extract_canonical_hrefs(html: str) -> list[str]:
    """Return all `<link rel="canonical" href="...">` URLs present in an HTML document."""
    parser = _CanonicalLinkParser()
    parser.feed(html)
    parser.close()
    return parser.canonicals


def find_retired_brand_strings(html: str) -> list[str]:
    """Return any retired brand terms found case-insensitively in HTML content."""
    return [term for term, pattern in _RETIRED_PATTERNS if pattern.search(html)]


def verify_page_html(*, url: str, expected_canonical_prefix: str, html: str) -> list[str]:
    """Validate canonical link tag and retired brand hygiene for a single page."""
    errors: list[str] = []
    if not html.strip():
        errors.append("empty response body")
        return errors

    expected_url = url.rstrip("/")
    canonicals = extract_canonical_hrefs(html)
    if not canonicals:
        errors.append("missing <link rel=\"canonical\" href=\"...\"> tag")
    else:
        normalized = [href.rstrip("/") for href in canonicals]
        if expected_url not in normalized:
            errors.append(
                f"canonical href mismatch: expected {expected_url!r}, found {canonicals!r}"
            )
        if not any(href.startswith(expected_canonical_prefix) for href in normalized):
            errors.append(
                f"canonical href does not start with {expected_canonical_prefix!r}: {canonicals!r}"
            )

    retired_hits = find_retired_brand_strings(html)
    if retired_hits:
        errors.append(f"retired brand string(s) detected: {', '.join(retired_hits)}")

    return errors


def fetch_url(url: str, *, timeout: float) -> tuple[int, str]:
    """Fetch a single URL and return `(http_status, decoded_html)`."""
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "fwdi-docs-live-smoke/1.0",
            "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
        },
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        status = int(resp.status)
        body = resp.read().decode("utf-8", errors="replace")
        return status, body


def verify_route_with_retries(
    *,
    base_url: str,
    route: str,
    max_attempts: int,
    retry_delay: float,
    timeout: float,
) -> tuple[bool, str]:
    """Verify one documentation route with bounded retries for Mintlify deploy propagation."""
    normalized_base = base_url.rstrip("/")
    url = f"{normalized_base}{route}"
    last_error = "unknown failure"

    for attempt in range(1, max_attempts + 1):
        try:
            status, html = fetch_url(url, timeout=timeout)
            if status != 200:
                last_error = f"HTTP {status} (expected 200)"
            else:
                issues = verify_page_html(
                    url=url,
                    expected_canonical_prefix=normalized_base,
                    html=html,
                )
                if not issues:
                    return True, f"PASS {url} (HTTP 200, canonical verified, brand-clean, attempt {attempt})"
                last_error = "; ".join(issues)
        except urllib.error.HTTPError as exc:
            last_error = f"HTTP {exc.code} ({exc.reason})"
        except Exception as exc:  # noqa: BLE001
            last_error = f"{type(exc).__name__}: {exc}"

        if attempt < max_attempts and retry_delay > 0:
            time.sleep(retry_delay)

    return False, f"FAIL {url} after {max_attempts} attempt(s): {last_error}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument(
        "--route",
        action="append",
        dest="routes",
        help="Route suffix to verify (repeatable; defaults to core docs, CLI, SDK, and OpenAPI pages).",
    )
    parser.add_argument("--initial-delay", type=float, default=0.0)
    parser.add_argument("--max-attempts", type=int, default=6)
    parser.add_argument("--retry-delay", type=float, default=10.0)
    parser.add_argument("--timeout", type=float, default=20.0)
    args = parser.parse_args(argv)

    base_url = args.base_url.strip().rstrip("/")
    if not (base_url.startswith("https://") or base_url.startswith("http://")):
        print(f"Invalid --base-url: {base_url!r}", file=sys.stderr)
        return 2
    if args.max_attempts < 1:
        print("--max-attempts must be >= 1", file=sys.stderr)
        return 2

    if args.initial_delay > 0:
        print(f"Waiting {args.initial_delay:.0f}s for Mintlify publish propagation...")
        time.sleep(args.initial_delay)

    routes = tuple(args.routes) if args.routes else DEFAULT_ROUTES
    failures: list[str] = []
    for route in routes:
        normalized_route = "" if route in ("", "/") else (route if route.startswith("/") else f"/{route}")
        ok, message = verify_route_with_retries(
            base_url=base_url,
            route=normalized_route,
            max_attempts=args.max_attempts,
            retry_delay=args.retry_delay,
            timeout=args.timeout,
        )
        print(message, file=sys.stdout if ok else sys.stderr)
        if not ok:
            failures.append(message)

    if failures:
        print(f"Live docs smoke failed: {len(failures)}/{len(routes)} route(s) failed.", file=sys.stderr)
        return 1

    print(f"Live docs smoke passed across all {len(routes)} route(s) under {base_url}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
