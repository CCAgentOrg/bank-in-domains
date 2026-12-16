# bank-in-domains

**Audit of Indian financial namespace TLDs.** Daily probes of `.bank.in`, `.fin.in`, `.insurance.in`, `.nbfc.in`, `.npci.in` and the global `.bank` gTLD — DNS resolution, HTTPS/HTTP reachability, status codes, page titles and final URLs.

Why this exists: `.bank.in` is the de-facto namespace for Indian banking web presences, but no authoritative registry publishes a subdomain list. This project discovers and probes the namespace and exposes it as flat data for security research, DNS monitoring, vendor attack-surface mapping and DPI transparency.

**Repo:** https://github.com/CCAgentOrg/bank-in-domains

## Quick stats (snapshot 2026-12-16)

| Namespace | Probed | DNS resolves | HTTPS works | HTTP 200 |
|---|---:|---:|---:|---:|
| `*.bank.in` (master) | 17,889 | 4,518 (25.3%) | 3,533 (19.7%) | 2,284 (12.8%) |
| `*.bank.in` (CT expansion) | 2,839 | 647 (22.8%) | 374 (13.2%) | 181 (6.4%) |
| `*.bank` (global fTLD) | 268 | 12 (4.5%) | 11 (4.1%) | 9 |
| `*.fin.in` | 376 | 0 | 0 | 0 |
| `*.insurance.in` | 376 | 0 | 0 | 0 |
| `*.nbfc.in` | 376 | 1 (0.3%) | 0 | 0 |
| `*.npci.in` | 376 | 352 (93.6%) | 352 (93.6%) | 352 |

`.npci.in` resolves as a wildcard catch-all to a parked page — treat it as a DNS configuration signal, not real service deployment. Counts change daily with the refresh pipeline.

## Data files

| File | Description |
|---|---|
| `data/bank_domains_status.csv` | Master: all known `*.bank.in` subdomains with probe results |
| `data/bank_domains_ct_expansion.csv` | New subdomains discovered from crt.sh CT logs |
| `data/bank_tld_domains_status.csv` | Global `*.bank` (fTLD) probe results |
| `data/fin_in_domains_status.csv` | `*.fin.in` probe results |
| `data/insurance_in_domains_status.csv` | `*.insurance.in` probe results |
| `data/nbfc_in_domains_status.csv` | `*.nbfc.in` probe results |
| `data/npci_in_domains_status.csv` | `*.npci.in` probe results |
| `data/new_subdomains.txt` | Flat subdomain list used as probe input |

### Schema

All status CSVs share the same columns:

```
domain         — fully-qualified subdomain (e.g. netbanking.axis.bank.in)
dns_resolves   — True/False, whether A/AAAA record resolves
ip_address     — resolved IPv4 address (first A record)
https_works    — True/False, whether HTTPS request returned a response
http_works     — True/False, whether plain HTTP request returned a response
status_code    — HTTP status code (200, 301, 403, 503, ...)
title          — page <title> (truncated to 200 characters)
final_url      — final redirect destination
error          — error message on probe failure
```

## Methodology

Discovery sources:

1. **crt.sh Certificate Transparency logs** — primary expansion source
2. **Wayback Machine CDX** — historical crawl index
3. **urlscan.io** — recent scan results (free-tier cap)
4. **HackerTarget hostsearch** — DNS-based discovery
5. **captn3m0/bank.in** — daily git-scraped `bank.in` inventory (hostnames, live hostnames, delegated domains)
6. **subfinder** — 20+ passive sources
7. **RBI website** — initial institution prefix seed list

Probing: async A-record lookup via `dnspython` against Cloudflare/Google resolvers (4s lifetime), then an HTTPS GET with an 8s timeout and certificate verification disabled (reachability check only). Concurrency is configurable (default 100).

Central limitation: single-probe, no content inspection; DNS/wildcard quirks mean "resolves" is not the same as "live service".

## Refresh pipeline

- `.github/workflows/refresh.yml` — daily discovery → probe → merge → commit
- `.github/workflows/flat-data.yml` — syncs `data/` to a `flat-data` branch for FlatGitHub

GitHub Actions has a 45-minute timeout and the full pipeline routinely exceeds it; the production refresh is therefore run by a **Zo agent** daily at 8:00 AM IST (02:30 UTC) using `scripts/zo_refresh.sh`, which writes step markers to `/tmp/bank-in-refresh/` and pushes to GitHub on completion.

## Releases

Tagged data snapshots are published under [Releases](https://github.com/CCAgentOrg/bank-in-domains/releases). Latest at time of writing: **`v2026.12.2` (13 Dec 2026)**, containing `bank_domains_status.csv`, `bank_domains_ct_expansion.csv`, `bank_tld_domains_status.csv`, `npci_in_domains_status.csv`, `new_subdomains.txt` and `bank-in-data-snapshot.tar.gz`.

The `data/` directory is also browsable as a flat API at **https://flatgithub.com/CCAgentOrg/bank-in-domains** and mirrored at https://zo.pub/cashlessconsumer/bank-domains-status.

## Scripts

| Script | Purpose |
|---|---|
| `scripts/scan_subdomains.py` | Probe a domain list (DNS + HTTPS) → status CSV |
| `scripts/scan_domains.py` | Cross-probe institution prefixes across a TLD |
| `scripts/audit_financial_tlds.py` | Full multi-TLD audit sweep |
| `scripts/scan_global_bank.py` | Probe global `.bank` with `.bank.in` prefixes |
| `scripts/build_new_subdomains.py` | Diff discovered domains against master CSV |
| `scripts/merge_master_csv.py` | Merge probe results into master CSV |
| `scripts/fetch_ct_subdomains.py` | Async crt.sh CT-log fetcher |
| `scripts/fetch_captn3m0.py` | Fetch captn3m0/bank.in host/domain inventories |
| `scripts/zo_refresh.sh` | Full Zo-based refresh runner |

```sh
pip install -r requirements.txt
python3 scripts/scan_subdomains.py --in-list data/new_subdomains.txt --out-csv out.csv --concurrency 50
```

## License and sources

**CC0 1.0 Universal** — public domain dedication; use freely without attribution. Data provided "as is".

Sources: crt.sh, Wayback Machine CDX, urlscan.io, HackerTarget, subfinder, captn3m0/bank.in, RBI website.

Maintained by CashlessConsumer (CCAgentOrg).
