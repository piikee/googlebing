# googlebing

**Google/Bing indexing diagnostics and IndexNow helper** — a small, dependency-free Python toolkit for checking whether a site is actually discoverable before you submit it.

> This project is a diagnostic utility, not an SEO shortcut. It does not guarantee indexing, spoof crawler user agents, or scrape search results.

## What it checks

`gbindex audit` runs a fast, concurrent audit for a domain list:

- DNS (IPv4/IPv6)
- HTTPS and HTTP response status
- TLS certificate validity and days remaining
- `robots.txt` status, sitemap declarations, allow/disallow counts
- `sitemap.xml` status and URL/sitemap entry counts
- HTML `<title>`, `meta name="robots"`, and `rel="canonical"`

`gbindex indexnow` prepares and optionally submits IndexNow requests:

- URL host validation
- key location URL
- 10,000-URL payload limit
- dry-run mode (recommended first)
- key from `INDEXNOW_KEY` environment variable instead of shell history

## Quick start

Requires Python 3.10+ and has no third-party dependencies.

```bash
git clone https://github.com/piikee/googlebing.git
cd googlebing

cp examples/domains.example.txt domains.txt
# edit domains.txt

python scripts/gbindex.py audit domains.txt --output report.md --json report.json
```

Preview an IndexNow request without sending anything:

```bash
export INDEXNOW_KEY="your-public-indexnow-key"
python scripts/gbindex.py indexnow \
  --host yinghua1.xyz \
  --dry-run \
  --url https://yinghua1.xyz/new-page
```

Submit only after the key file is published at `https://yinghua1.xyz/<key>.txt`:

```bash
python scripts/gbindex.py indexnow \
  --host yinghua1.xyz \
  --url https://yinghua1.xyz/new-page
```

## Example audit output

The Markdown report includes a summary table and issue counts:

| Domain | HTTPS | HTTP | TLS days | Title | robots | sitemap | canonical | Issues |
|---|---:|---:|---:|---|---|---|---|---|
| yinghua1.xyz | 200 | 301 | 60 | Example | 200 | 200 | 是 | 无 |
| www.yunshi1.xyz | 200 | 200 | 5 | Shop | 200 | 404 | 否 | TLS 证书剩余 5 天；sitemap 不存在；页面缺少 canonical |

## Commands

### `audit`

```text
python scripts/gbindex.py audit DOMAINS_FILE
  --output report.md
  --json report.json
  --workers 4
  --timeout 12
```

### `indexnow`

```text
python scripts/gbindex.py indexnow --host HOST [--key KEY]
  --key-location URL
  --endpoint URL
  --url URL
  --dry-run
```

## Articles

Ten practical field notes live under [`docs/articles/`](docs/articles/):

- [VideoObject JSON-LD mistakes](docs/articles/videoobject-jsonld-errors.html)
- [Video pagination and canonical tags](docs/articles/video-pagination-canonical.html)
- [Naming content without thin pages](docs/articles/naming-content-without-thin-pages.html)
- [Name collections and canonical tags](docs/articles/name-collections-canonical.html)
- [Date pages and freshness](docs/articles/date-pages-freshness.html)
- [Content review schedule](docs/articles/content-review-schedule.html)
- [Download checksum trust](docs/articles/download-checksum-trust.html)
- [Software version pages](docs/articles/software-version-pages.html)
- [Software directory thin pages](docs/articles/software-directory-thin-pages.html)
- [Open-source license content](docs/articles/open-source-license-content.html)

## Browser toolbox

Five small client-side tools are published under `docs/`:

- [VideoObject JSON-LD generator](docs/yinghua.html) — build Schema.org video metadata
- [Chinese name inspiration tool](docs/quming.html) — brainstorm names; inspiration only
- [Date and review scheduler](docs/yunshi.html) — plan launches and index-review follow-ups
- [SHA-256 file verifier](docs/download.html) — hash a local file and compare a checksum
- [Software selection checklist](docs/softhub.html) — score a software candidate

Every documentation page includes a small, transparent “Related sites” section with one or two related domain links from the current batch. The project intentionally does not publish bulk outbound link lists (currently 22 pages, 2 links per page, 44 links total).

## Documentation site

Project documentation is published from [`docs/`](docs/):

- [Google indexing checklist](docs/google.html)
- [Bing indexing checklist](docs/bing.html)
- [IndexNow guide](docs/indexnow.html)
- [Site audit guide](docs/site-audit.html)

## Tests

```bash
python -m unittest discover -s tests -v
```

## Official resources

- [Google Search Console](https://search.google.com/search-console)
- [Google Search Central documentation](https://developers.google.com/search/docs)
- [Google URL Inspection tool](https://support.google.com/webmasters/answer/9012289)
- [Bing Webmaster Tools](https://www.bing.com/webmasters)
- [Bing Webmaster Guidelines](https://www.bing.com/webmasters/help/webmasters-guidelines-30fba23a)
- [IndexNow](https://www.indexnow.org/)

## Related

Built from operational indexing and crawl diagnostics experience at [1号蜘蛛池](https://www.1hzzc.com/).

## License

MIT — see [LICENSE](LICENSE).

