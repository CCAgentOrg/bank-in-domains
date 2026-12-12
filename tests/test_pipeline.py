#!/usr/bin/env python3
"""Offline tests for the audit pipeline scripts.

Run:  python3 -m unittest discover -s tests -v
(after: pip install -r requirements.txt — probe.py imports dnspython)
No network: DNS/HTTP are stubbed or served from localhost. If
dnspython is absent, a minimal stub stands in so import-only tests
still run.
"""
import csv
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

try:
    import dns as _dns_present  # noqa: F401
    _ = _dns_present
except ImportError:  # stub just enough for probe.py's import-time Resolver
    _dns = types.ModuleType("dns")
    _asyncresolver = types.ModuleType("dns.asyncresolver")
    _exception = types.ModuleType("dns.exception")

    class _StubResolver:
        def __init__(self):
            self.nameservers = []
            self.timeout = None
            self.lifetime = None

        async def resolve(self, *a, **kw):
            raise _exception.DNSException("stub")

    class _DNSException(Exception):
        pass

    _exception.DNSException = _DNSException
    _asyncresolver.Resolver = _StubResolver
    _dns.asyncresolver = _asyncresolver
    _dns.exception = _exception
    sys.modules.setdefault("dns", _dns)
    sys.modules.setdefault("dns.asyncresolver", _asyncresolver)
    sys.modules.setdefault("dns.exception", _exception)

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import probe  # noqa: E402
import merge_master_csv as mm  # noqa: E402
import merge_ct_results as mc  # noqa: E402
import fetch_ct_subdomains as fc  # noqa: E402
import build_subdomain_list as bsl  # noqa: E402
import build_new_subdomains as bns  # noqa: E402

F = probe.FIELDS


def write_csv(path: Path, rows: list[dict], fields=F) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields})


def read_csv(path: Path) -> list[dict]:
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def row(domain, **kw):
    base = {k: "" for k in F}
    base.update({"domain": domain, "dns_resolves": "False",
                 "https_works": "False", "http_works": "False"})
    base.update(kw)
    return base


class TestExtractTitle(unittest.TestCase):
    def test_entities_whitespace_truncation(self):
        body = b"<html><TITLE>  Tom &amp;  Jerry\n Bank </TITLE></html>"
        self.assertEqual(probe.extract_title(body), "Tom & Jerry Bank")

    def test_no_title_and_truncation(self):
        self.assertEqual(probe.extract_title(b"<html></html>"), "")
        long = ("<title>" + "x" * 300 + "</title>").encode()
        self.assertEqual(len(probe.extract_title(long)), 200)


class TestFetchHTTP(unittest.TestCase):
    """probe_http_sync against a localhost HTTP server via _fetch."""

    def test_fetch_responded_and_error_status(self):
        import http.server
        import threading

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == "/forbidden":
                    self.send_response(403)
                    self.end_headers()
                    self.wfile.write(b"<title>Denied</title>")
                else:
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b"<title>OK Bank</title>")

            def log_message(self, *a):
                pass

        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            port = srv.server_address[1]
            ok, code, title, _, _ = probe._fetch(f"http://127.0.0.1:{port}/", 5)
            self.assertTrue(ok)
            self.assertEqual(code, 200)
            self.assertEqual(title, "OK Bank")
            ok, code, title, _, _ = probe._fetch(
                f"http://127.0.0.1:{port}/forbidden", 5)
            self.assertTrue(ok)  # HTTPError still counts as responded
            self.assertEqual(code, 403)
            self.assertEqual(title, "Denied")
            ok, code, _, _, err = probe._fetch("http://127.0.0.1:9/", 2)
            self.assertFalse(ok)
            self.assertTrue(err)
        finally:
            srv.shutdown()


class TestMergeMaster(unittest.TestCase):
    def test_extra_fields_do_not_crash_and_upsert_updates(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            write_csv(td / "master.csv", [row("a.bank.in", dns_resolves="True",
                                              status_code="200", title="Old")])
            (td / "ct.csv").write_text(
                "domain,dns_resolves,ip_address,https_works,http_works,"
                "status_code,title,final_url,error,ct_issuer_name,ct_id\n"
                "a.bank.in,False,,,,,,,X,1\n"
                "b.bank.in,True,5.6.7.8,True,False,200,New,,,Y,2\n")
            existing = read_csv(td / "master.csv")
            new_rows = mm.normalise(read_csv(td / "ct.csv"))
            merged = mm.dedupe_merge(existing, new_rows, F)
            by = {r["domain"]: r for r in merged}
            self.assertEqual(set(by), {"a.bank.in", "b.bank.in"})
            # dead probe must not erase the live stored row (guard)
            self.assertEqual(by["a.bank.in"]["dns_resolves"], "True")
            self.assertEqual(by["a.bank.in"]["title"], "Old")
            self.assertNotIn("ct_issuer_name", by["b.bank.in"])  # projected
            # write_master with the same fieldnames must not raise
            mm.write_master(merged, F, td / "out.csv")
            self.assertEqual(len(read_csv(td / "out.csv")), 2)

    def test_upsert_never_erases_live_row_with_dead_probe(self):
        alive = row("a.bank.in", dns_resolves="True", status_code="200")
        dead = row("a.bank.in")
        merged = mm.dedupe_merge([alive], [dead], F)
        self.assertEqual(merged[0]["status_code"], "200")  # kept
        # dead -> alive still replaces, alive -> alive replaces
        merged = mm.dedupe_merge([dead], [alive], F)
        self.assertEqual(merged[0]["status_code"], "200")
        newer = row("a.bank.in", dns_resolves="True", status_code="403")
        merged = mm.dedupe_merge([alive], [newer], F)
        self.assertEqual(merged[0]["status_code"], "403")

    def test_append_only_keeps_stored_row(self):
        merged = mm.dedupe_merge([row("a.bank.in", title="Old")],
                                 [row("a.bank.in", title="New")], F,
                                 append_only=True)
        self.assertEqual(merged[0]["title"], "Old")

    def test_normalise_lowercases_and_drops_blanks(self):
        rows = mm.normalise([row("  A.BANK.IN "), row("")])
        self.assertEqual([r["domain"] for r in rows], ["a.bank.in"])


class TestProbeFailureShapes(unittest.TestCase):
    def test_both_http_failures_yield_empty_status_and_final_url(self):
        fail = [
            (False, 0, "", "https://x.bank.in/", "TimeoutError: t"),
            (False, 0, "", "http://x.bank.in/", "TimeoutError: t2"),
        ]
        with mock.patch("probe._fetch", side_effect=fail):
            result = probe.probe_http_sync("x.bank.in")
        self.assertEqual(result, (False, False, "", "", "", "TimeoutError: t"))


class TestGenerateStats(unittest.TestCase):
    def test_labels_have_no_embedded_backticks(self):
        import generate_stats as gs
        for label, _name in gs.FILES:
            self.assertNotIn("`", label)

    def test_stats_counts(self):
        import generate_stats as gs
        rows = [row("a.bank.in", dns_resolves="True", status_code="200",
                    https_works="True"),
                row("b.bank.in")]
        self.assertEqual(gs.stats(rows), (2, 1, 1, 1))


class TestMergeCT(unittest.TestCase):
    def test_empty_files_are_no_rows(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            (td / "empty.csv").write_text("")
            self.assertEqual(mc.extract_domains(td / "empty.csv"), [])
            out = td / "sub" / "out.csv"
            mc.merge_results(td / "empty.csv", td / "empty.csv", out)
            self.assertEqual(out.read_text(), "")

    def test_extract_and_merge_normalises(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            write_csv(td / "ct.csv", [
                {"domain": "B.BANK.IN", "ct_id": "7"},
                {"domain": "a.bank.in", "ct_id": "8"},
                {"domain": "a.bank.in", "ct_id": "8"},
            ], fields=["domain", "ct_id"])
            self.assertEqual(mc.extract_domains(td / "ct.csv"),
                             ["a.bank.in", "b.bank.in"])
            write_csv(td / "probe.csv", [row("a.bank.in")])
            mc.merge_results(td / "ct.csv", td / "probe.csv", td / "merged.csv")
            merged = read_csv(td / "merged.csv")
            self.assertEqual(merged[0]["domain"], "a.bank.in")
            self.assertEqual(merged[0]["ct_id"], "8")


class TestFetchCT(unittest.TestCase):
    def test_build_url_contains_flags(self):
        url = fc.build_url("%.bank.in", "&searchtype=dNSName")
        self.assertIn("excludeExpired=on", url)
        self.assertIn("deduplicate=on", url)
        self.assertIn("searchtype=dNSName", url)

    def test_extract_subdomains_wildcard_and_filter(self):
        data = [
            {"name_value": "*.Axis.Bank.In\nfoo.other.in\nLOGIN.AXIS.BANK.IN.",
             "id": 1, "issuer_name": "CA"},
            {"name_value": "x.bank.in", "id": 2},
        ]
        subs = fc.extract_subdomains(data, "Identity")
        self.assertEqual([s["domain"] for s in subs],
                         ["axis.bank.in", "login.axis.bank.in", "x.bank.in"])
        self.assertEqual(fc.extract_subdomains(None, "Identity"), [])

    def test_retry_failure_returns_none_not_empty(self):
        import urllib.error
        fc.QUERY_STATS.update({"attempted": 0, "failed": 0})
        with mock.patch("fetch_ct_subdomains.urllib.request.urlopen",
                        side_effect=urllib.error.URLError("down")), \
             mock.patch("fetch_ct_subdomains.time.sleep", lambda s: None):
            self.assertIsNone(fc.fetch_with_retry("https://crt.sh/?q=x", max_retries=2))
        self.assertEqual(fc.QUERY_STATS["failed"], 1)


class TestBuilders(unittest.TestCase):
    def test_build_new_subdomains_diff(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            write_csv(td / "existing.csv", [row("a.bank.in")])
            (td / "discovered.txt").write_text("a.bank.in\nB.bank.in\nnoise\n")
            self.assertEqual(bns.load_existing(td / "existing.csv"), {"a.bank.in"})
            self.assertEqual(bns.load_discovered(td / "discovered.txt"),
                             {"a.bank.in", "b.bank.in"})

    def test_build_subdomain_list_collect(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            (td / "wb.txt").write_text("New.bank.in\na.bank.in\n")
            (td / "ht.txt").write_text("ht.bank.in,1.2.3.4\n")
            missing = td / "missing.json"
            got = bsl.collect({"a.bank.in"}, wayback=td / "wb.txt",
                              urlscan=missing, hackertarget=td / "ht.txt")
            self.assertEqual(got, {"new.bank.in", "ht.bank.in"})


class TestReleaseFormats(unittest.TestCase):
    def test_jsonl_and_sqlite(self):
        import sqlite3
        import build_release_formats as brf
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            write_csv(td / "m.csv", [row("a.bank.in", status_code="200"),
                                     row("b.bank.in")])
            fields, rows = brf.load_rows(td / "m.csv")
            brf.write_jsonl(rows, td / "m.jsonl")
            lines = (td / "m.jsonl").read_text().splitlines()
            self.assertEqual(len(lines), 2)
            self.assertEqual(json.loads(lines[0])["domain"], "a.bank.in")
            brf.write_sqlite(fields, rows, td / "m.sqlite")
            con = sqlite3.connect(td / "m.sqlite")
            try:
                got = con.execute(
                    "SELECT domain, status_code FROM bank_domains ORDER BY domain"
                ).fetchall()
            finally:
                con.close()
            self.assertEqual(got, [("a.bank.in", "200"), ("b.bank.in", "")])


class TestPrefixExtraction(unittest.TestCase):
    def test_single_label_prefixes(self):
        import audit_financial_tlds as audit
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            write_csv(td / "master.csv", [
                row("netbanking.axis.bank.in"), row("axis.bank.in"),
                row("login.sbi.bank.in")])
            (td / "curated.txt").write_text("custominst\n# comment\n")
            got = audit.load_prefixes(td / "master.csv", td / "curated.txt")
            self.assertEqual(got, ["axis", "custominst", "sbi"])


if __name__ == "__main__":
    unittest.main()
