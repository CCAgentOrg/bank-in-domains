#!/usr/bin/env python3
"""Shared DNS/HTTP probing for the bank.in audit scripts.

Single implementation used by scan_subdomains.py, audit_financial_tlds.py
and scan_global_bank.py (previously each carried its own copy with
diverging semantics for https_works/http_works/status_code).

Probe semantics (the documented 9-column CSV schema):
  - DNS: async A-record lookup via dnspython (1.1.1.1, then 8.8.8.8).
    No A record -> dns_resolves=False and no HTTP probe is attempted.
  - HTTPS first, HTTP only as fallback if HTTPS produced no HTTP
    response at all. An HTTPError (403, 404, ...) still counts as
    "works": the server responded.
  - status_code is empty (not "0") when no HTTP response was received.
  - title: first <title>, HTML-unescaped, whitespace-collapsed,
    truncated to 200 chars.
"""
import asyncio
import html
import re
import ssl
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

import dns.asyncresolver
import dns.exception

USER_AGENT = "Mozilla/5.0 bank-in-scan/1.0"
DNS_TIMEOUT = 3.0
DNS_LIFETIME = 4.0
HTTP_TIMEOUT = 8
HTTP_FALLBACK_TIMEOUT = 5
MAX_BODY_BYTES = 65536
TITLE_MAX_LEN = 200

RESOLVER = dns.asyncresolver.Resolver()
RESOLVER.nameservers = ["1.1.1.1", "8.8.8.8"]
RESOLVER.timeout = DNS_TIMEOUT
RESOLVER.lifetime = DNS_LIFETIME

# Reachability probe only (documented): do not fail on certificate errors.
_SSL_CTX = ssl.create_default_context()
_SSL_CTX.check_hostname = False
_SSL_CTX.verify_mode = ssl.CERT_NONE

_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)

FIELDS = ["domain", "dns_resolves", "ip_address", "https_works",
          "http_works", "status_code", "title", "final_url", "error"]


def extract_title(body: bytes) -> str:
    """First <title> as plain text: unescaped, collapsed, <=200 chars."""
    text = body.decode("utf-8", errors="ignore")
    m = _TITLE_RE.search(text)
    if not m:
        return ""
    return re.sub(r"\s+", " ", html.unescape(m.group(1))).strip()[:TITLE_MAX_LEN]


async def check_dns(domain: str) -> Optional[str]:
    """First A record for domain, or None if it does not resolve.

    Broad except on purpose: a resolver-level failure (socket/FD
    exhaustion, timeouts surfacing as OSError in dnspython) must
    degrade to a per-domain "does not resolve" row, never abort a
    multi-thousand-domain scan.
    """
    try:
        ans = await RESOLVER.resolve(domain, "A")
        for r in ans.rrset:
            return r.to_text()
    except Exception:
        return None
    return None


def _fetch(url: str, timeout: int) -> tuple[bool, int, str, str, str]:
    """GET url. Returns (responded, status_code, title, final_url, error).

    `responded` is True for any HTTP response, including error statuses
    delivered via HTTPError. status_code is 0 only when nothing responded
    (callers render that as empty); error then describes the failure.
    """
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_SSL_CTX) as r:
            return True, r.status, extract_title(r.read(MAX_BODY_BYTES)), r.geturl(), ""
    except urllib.error.HTTPError as e:
        title = ""
        try:
            with e as err_resp:
                title = extract_title(err_resp.read(MAX_BODY_BYTES))
        except Exception:
            pass
        return True, e.code, title, e.geturl() or url, ""
    except Exception as e:  # URLError, timeout, SSL errors, ...
        return False, 0, "", url, f"{type(e).__name__}: {str(e)[:200]}"


def probe_http_sync(domain: str) -> tuple[bool, bool, str, str, str, str]:
    """Blocking HTTPS-then-HTTP probe. Returns
    (https_works, http_works, status_code, title, final_url, error).

    status_code is "" when no server responded.
    """
    https_ok, code, title, final_url, error = _fetch(f"https://{domain}/", HTTP_TIMEOUT)
    if https_ok:
        return True, False, str(code), title, final_url, ""
    http_ok, code2, title2, final2, error2 = _fetch(
        f"http://{domain}/", HTTP_FALLBACK_TIMEOUT)
    if http_ok:
        return False, True, str(code2), title2, final2, ""
    # Nothing responded: final_url is the redirect destination, so
    # it stays empty rather than echoing the attempted URL.
    return False, False, "", "", "", error or error2


def empty_row(domain: str) -> dict:
    return {"domain": domain, "dns_resolves": "False", "ip_address": "",
            "https_works": "False", "http_works": "False", "status_code": "",
            "title": "", "final_url": "", "error": ""}


async def probe_domain(domain: str, executor: ThreadPoolExecutor,
                       semaphore: Optional[asyncio.Semaphore] = None) -> dict:
    """Full probe for one domain: DNS, then (in a thread) HTTP.

    `semaphore` bounds the whole probe including DNS. Without it,
    creating one task per domain lets every DNS lookup fire at once
    (thousands of sockets to 1.1.1.1/8.8.8.8 → rate-limit false
    negatives or FD exhaustion); callers should always pass one
    sized by their --concurrency.
    """
    async def _run() -> dict:
        loop = asyncio.get_running_loop()
        ip = await check_dns(domain)
        if not ip:
            return empty_row(domain)
        https_works, http_works, status_code, title, final_url, error = \
            await loop.run_in_executor(executor, probe_http_sync, domain)
        return {"domain": domain, "dns_resolves": "True", "ip_address": ip,
                "https_works": str(https_works), "http_works": str(http_works),
                "status_code": status_code, "title": title,
                "final_url": final_url, "error": error}

    if semaphore is None:
        return await _run()
    async with semaphore:
        return await _run()
