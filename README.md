# bank-in-domains

![Built with Zo](https://img.shields.io/badge/Built_with-Zo-7c3aed?style=flat-square) ![License: CC0-1.0](https://img.shields.io/badge/License-CC0_1.0-lightgrey?style=flat-square) ![Updated Daily](https://img.shields.io/badge/Updated-Daily-2ea44f?style=flat-square) ![Entries](https://img.shields.io/badge/Entries-17%2C915-2563eb?style=flat-square) ![CSV JSONL Parquet SQLite](https://img.shields.io/badge/Formats-CSV%20JSONL%20Parquet%20SQLite-8b5cf6?style=flat-square)

**Audit of Indian financial namespace TLDs**. Daily probes of `.bank.in`, `.fin.in`, `.insurance.in`, `.nbfc.in`, `.npci.in`, and the global `.bank` gTLD — DNS resolution, HTTPS reachability, status codes, page titles, and final URLs.

> Why this exists: `.bank.in` is the de-facto namespace for Indian banking web presences, but no authoritative registry publishes a subdomain list. This audit discovers and probes the full namespace — exposing it as flat data for security research, DNS monitoring, vendor attack-surface mapping, and digital public infrastructure transparency.

---

## Quick Stats

| Namespace | Probed | Resolves | HTTP 200 | HTTPS Works |
|---|---|---|---|---|
| `*.bank.in (master)` | **17,915** | **4,529** (25.3%) | **2,293** (12.8%) | **3,543** (19.8%) |
| `*.bank.in (CT expansion)` | 2,839 | 647 | 181 | 374 |
| `*.bank (global fTLD)` | 268 | 12 | 9 | 11 |
| `*.fin.in` | 376 | 0 | 0 | 0 |
| `*.insurance.in` | 376 | 0 | 0 | 0 |
| `*.nbfc.in` | 376 | 1 | 0 | 0 |
| `*.npci.in` | 376 | 352 (wildcard) | 352 (parked) | 352 |

## Top 20 Institutions by Subdomain Count

Grouped by the label immediately left of `.bank.in` (e.g. `axis` in `netbanking.axis.bank.in`); Live = HTTP 200. Regenerate with `python3 scripts/generate_stats.py`.

| Institution | Subdomains | Live (HTTP 200) |
|---|---|---|
| icici | 1,067 | 136 |
| hdfc | 680 | 56 |
| axis | 659 | 79 |
| hdfcuat | 628 | 29 |
| indusind | 534 | 54 |
| sbi | 408 | 43 |
| idfcfirst | 392 | 66 |
| federal | 377 | 27 |
| idbi | 346 | 26 |
| bankofindia | 342 | 6 |
| sbiuat | 326 | 6 |
| kotak | 282 | 22 |
| au | 266 | 5 |
| centralbank | 256 | 9 |
| pnb | 249 | 37 |
| deutsche | 181 | 31 |
| cub | 164 | 9 |
| suryoday | 162 | 7 |
| yes | 159 | 6 |
| indianbank | 156 | 13 |

Master total: 17,915 rows.

## Certificate Issuers (from CT logs, June 2026 scan)

> Issuer fields (`ct_issuer_name`, …) are captured by `fetch_ct_subdomains.py` but are not retained in the published 9-column CSVs, so this table cannot be recomputed from the committed data; it reflects the original June 2026 CT scan.

| Issuer | Certificates |
|---|---|
| DigiCert | 1,591 |
| Let's Encrypt / ZeroSSL | 602 |
| GlobalSign | 478 |
| Sectigo | 392 |
| Entrust | 205 |
| Google Trust Services | 201 |
| eMudhra (Indian CA) | 179 |
| Amazon | 114 |
| Other | 35 |

---

## Data Files

| File | Rows | Description |
|---|---|---|
| `data/bank_domains_status.csv` | 17,915 | **Master** — all known `*.bank.in` subdomains with full probe results |
| `data/bank_domains_ct_expansion.csv` | 2,839 | Subdomains from crt.sh CT logs, with probe results |
| `data/bank_tld_domains_status.csv` | 268 | Global `*.bank` (fTLD) probe results |
| `data/fin_in_domains_status.csv` | 376 | `*.fin.in` — TLD exists, zero real subdomains |
| `data/insurance_in_domains_status.csv` | 376 | `*.insurance.in` — apex parked, no subdomains |
| `data/nbfc_in_domains_status.csv` | 376 | `*.nbfc.in` — apex parked |
| `data/npci_in_domains_status.csv` | 376 | `*.npci.in` — wildcard catch-all (no real signal) |
| `data/new_subdomains.txt` | 17,050 | Discovered-subdomain union from the latest daily run (overwritten each run; input list for `scan_subdomains.py`) |

### Schema

All CSVs share the same 9-column schema:

```
domain           — Fully-qualified subdomain (e.g. netbanking.axis.bank.in)
dns_resolves     — True/False, whether A/AAAA record resolves
ip_address       — Resolved IPv4 address (first A record)
https_works      — True/False, whether HTTPS request returned a response
http_works       — True/False, whether the plain-HTTP fallback returned a response (only probed when HTTPS produced no response)
status_code      — HTTP status code (200, 301, 403, 503, etc.); empty when no server responded
title            — Page `<title>` content (truncated to 200 characters)
final_url        — Final redirect destination if applicable
error            — Error message on probe failure (timeout, DNS failure, etc.)
```

---

## Methodology

### Discovery

Subdomains are gathered from multiple independent sources to maximise coverage:

1. **Certificate Transparency (crt.sh)** — Primary expansion source. Queries crt.sh for all `.bank.in`-signed certificates via its CSV export (`https://crt.sh/?q=%.bank.in&output=csv`). This surfaces every subdomain that has ever had a publicly logged TLS certificate — including UAT, dev, staging, and internal services. This is the largest single source (2,839 new entries).

2. **Wayback Machine CDX** — Historical web crawl index. Queries `http://web.archive.org/cdx/search/cdx?url=bank.in` for all crawled URLs ending in `.bank.in`. Provides deep historical coverage (~1,000+ subdomains) but misses domains that never had a public web presence.

3. **urlscan.io** — Recent scan results. Queries `urlscan.io/api/v1/search/?q=domain%3Abank.in`. Fresher than Wayback, but the free tier caps at 100 results.

4. **HackerTarget hostsearch** — DNS-based discovery. Queries `api.hackertarget.com/hostsearch/?q=bank.in`. Recency varies; capped at ~50 results on free tier.

5. **RBI website** — Initial curated list of institution prefixes used as seed data.
6. **captn3m0/bank.in** — Daily git-scraped `bank.in` inventory (`hostnames.txt`, `hostnames-live.txt`, `domains.txt`, `domains.csv`) fetched by `scripts/fetch_captn3m0.py`; also supplies registry-grade signals (delegated/registered/signed/registrant). Wired into `zo_refresh.sh` (step 5b) and merged into the same probe path.
7. **subfinder** — Aggregated passive reconnaissance from 20+ sources (AlienVault OTX, AnubisDB, Archive.is, BinaryEdge, BufferOver, Censys, CertSpotter, Chaos, CommonCrawl, DNSDumpster, Digitorus, FullHunt, GitHub, IntelX, LeakIX, Netlas, PassiveTotal, Pulsedive, Quake, Rapiddns, RocketBlock, SecurityTrails, Shodan, Sitedossier, ThreatBook, VirusTotal, WhoisXML, ZoomEye). Caps the gap of sources that don't have public free APIs.

### Probing

Each discovered subdomain is probed in two phases:

1. **DNS resolution** — Asynchronous A-record lookup via `dnspython` against Cloudflare (`1.1.1.1`) and Google (`8.8.8.8`) resolvers with a 4-second lifetime. If no A record resolves, the domain is marked as non-resolving and skipped for HTTP probing.

2. **HTTPS check** — HTTP GET to `https://<domain>/` with a standard browser User-Agent, 8-second timeout, and certificate verification disabled (we're checking reachability, not security). Records status code, page title (HTML-unescaped, whitespace-collapsed), and final redirect URL — including titles returned with error statuses (403/404…). If HTTPS produces no response at all, plain HTTP is tried as a fallback (`http_works`).

Concurrency: blocking HTTP probes run in a thread pool sized by `--concurrency` (default 200). DNS is async via dnspython against Cloudflare (`1.1.1.1`) and Google (`8.8.8.8`).

### Limitations

- **One-shot probe**: A single probe may fail due to transient network issues; retry logic is intentionally minimal to keep scan time bounded.
- **No content inspection**: We only check page title — not whether the page is functional or serves real content.
- **UAT/dev domains**: Many discovered subdomains are test/staging environments behind VPN or IP-restricted, so they resolve but return 403 or timeout on HTTPS.
- **Wildcard resolution**: `.npci.in` uses a wildcard DNS catch-all, so all subdomains "resolve" to a parked page, which is a DNS configuration signal rather than actual service deployment.
- **crt.sh coverage lags**: Newly provisioned certificates may take hours to appear in CT logs; revoked certificates may still be listed.

### Why This Matters

- **Security research**: Attack surface enumeration for India's financial sector. UAT/staging subdomains often lag behind production in security posture.
- **DPI transparency**: Monitoring the digital public infrastructure namespace (UPI, Aadhaar, BBPS enablers like NPCI, SBI, PNB) helps track digitalisation across India's banking sector.
- **Vendor due diligence**: Fintech companies working with banks can use this data for vendor risk assessment and infrastructure mapping.
- **DNS hygiene**: Subdomains that resolve but serve no content may indicate dangling DNS records (subdomain takeover risk).

---

## Scripts

| Script | Purpose |
|---|---|
| `scripts/probe.py` | Shared DNS/HTTPS/HTTP probing used by the scanners (schema + probe semantics documented in its docstring). |
| `scripts/scan_subdomains.py` | Probe a domain list (DNS + HTTPS, HTTP fallback), output status CSV. Configurable concurrency. |
| `scripts/scan_domains.py` | Cross-probe every institution prefix across a given TLD. |
| `scripts/audit_financial_tlds.py` | Full multi-TLD audit sweep in one pass. |
| `scripts/scan_global_bank.py` | Probe global `.bank` (fTLD) with `.bank.in` prefixes. |
| `scripts/build_new_subdomains.py` | Diff discovered domains against master CSV to find unseen subdomains. |
| `scripts/merge_master_csv.py` | Merge new probe results into the master `bank_domains_status.csv`. |
| `scripts/build_subdomain_list.py` | Legacy: merge discovery outputs from Wayback, urlscan, HackerTarget. |
| `scripts/fetch_ct_subdomains.py` | Async crt.sh CT log fetcher with expiry filtering, identity + dNSName search. |
| `scripts/fetch_captn3m0.py` | Fetch captn3m0/bank.in hostnames/domains inventories → `out/captn3m0*.txt`. |
| `scripts/merge_ct_results.py` | Merge CT cert metadata with probe results. |
| `scripts/generate_stats.py` | Recompute the README tables (Quick Stats / Data Files / Top institutions) from `data/*.csv`. |
| `scripts/build_release_formats.py` | Build CSV/JSONL/SQLite/Parquet release assets from the master CSV (used by `release.yml`). |

## Reproduce

```bash
pip install -r requirements.txt

# Probe a list of subdomains
python3 scripts/scan_subdomains.py \
  --in-list data/new_subdomains.txt \
  --out-csv out.csv --concurrency 50

# Full audit (all TLDs) — writes to data/ by default
python3 scripts/audit_financial_tlds.py

# Refresh the tables at the top of this README from the CSVs
python3 scripts/generate_stats.py

# Tests (offline, stdlib unittest)
python3 -m unittest discover -s tests -v
```

---

## Dataset Releases

Tagged versions of the full dataset are published in multiple formats:

| Format | File | Best For |
|---|---|---|
| CSV | `bank-domains-2026.06.csv` | Spreadsheets, simple imports |
| JSONL | `bank-domains-2026.06.jsonl` | Streaming, log processing |
| SQLite | `bank-domains-2026.06.sqlite` | SQL queries, DuckDB |
| Parquet | `bank-domains-2026.06.parquet` | Analytical workloads, Pandas |

Weekly releases are tagged `v{year}.{month}.{n}` (see [Releases](https://github.com/CCAgentOrg/bank-in-domains/releases)); the original manual multi-format release was [2026.06](https://github.com/CCAgentOrg/bank-in-domains/releases/tag/2026.06). Since Dec 2026 the weekly workflow generates all four formats (`scripts/build_release_formats.py`) — before that it attached CSVs only.

Direct download (zo.pub):
- https://zo.pub/cashlessconsumer/bank-domains-status

## Flat Data API

The `data/` directory is available as a flat data API:

> **https://flatgithub.com/CCAgentOrg/bank-in-domains**

Browse individual files, view as tables, or fetch raw CSVs for pipelines.

---

## CI / CD

- `.github/workflows/refresh.yml` — Daily at 02:30 UTC (08:00 IST): discovers new subdomains from Wayback/urlscan/HackerTarget/CT/subfinder, probes them, merges into master CSV (upsert by domain), commits and pushes changes.
- `.github/workflows/ct-refresh.yml` — Every 6 hours: crt.sh CT discovery only, probe + merge. Serialized with the daily refresh via a shared concurrency group so pushes cannot race.
- `.github/workflows/release.yml` — Weekly: tagged dataset release with CSV/JSONL/SQLite/Parquet assets.
- `.github/workflows/flat-data.yml` — Daily at 03:00 UTC: syncs `data/` to a `flat-data` branch for flatgithub.com.

---

## License

**CC0 1.0 Universal (Public Domain Dedication)**

This dataset is dedicated to the public domain. No copyright asserted. No restrictions on use — copy, transform, publish, or build products on top of it without attribution. Data is provided "as is" without warranty of any kind.

[Read the full license](https://creativecommons.org/publicdomain/zero/1.0/legalcode)

---

## Sources

- **crt.sh** — Certificate Transparency log aggregation
- **Wayback Machine CDX API** — Internet Archive's web crawl index
- **urlscan.io** — Website scanner and domain intelligence
- **HackerTarget hostsearch API** — DNS enumeration service
- **captn3m0/bank.in** — Daily git-scraped `bank.in` inventory (hostnames, live hostnames, delegated domains)
- **subfinder** — Subdomain discovery toolkit (projectdiscovery/subfinder) — 20+ passive sources
- **RBI website** — Initial institution prefix list

---

*Built for transparency. Updated daily. Maintained by [CashlessConsumer](https://github.com/CCAgentOrg).*
