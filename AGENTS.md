# googlebing — repository operating notes

This file is the durable project memory for maintainers and coding agents. It must stay free of secrets and personal data.

## Project

- Repository: `https://github.com/piikee/googlebing`
- Public site: `https://piikee.github.io/googlebing/`
- Purpose: Google/Bing indexing diagnostics, IndeXNow helper, browser toolbox and practical field-note articles.
- Pages source: `main` branch → `docs/`.
- Published from `docs/` by GitHub Pages; do not move the site root without updating Pages settings.

## Structure

- `scripts/gbindex.py` — dependency-free audit and IndexNow CLI.
- `tests/` — `unittest` tests; run before every push.
- `docs/` — static GitHub Pages site.
- `docs/articles/` — long-form field notes.
- `docs/toolbox.html` + topic tool pages — browser-only tools.
- `examples/` — placeholder examples only; never real credentials.
- `.github/workflows/ci.yml` — tests and secret scan.

## Commands

```bash
python -m unittest discover -s tests -v
python scripts/check_secrets.py
python scripts/gbindex.py --help
```

For a local preview, serve `docs/` with any static file server. Do not start a replacement web server for the production GitHub Pages URL.

## Content rules

- Every documentation page may link to at most 1–2 related sites from the current domain batch.
- Use a transparent “Related sites” section; do not hide links or pretend they are official endorsements.
- Never publish a bulk list of domains across many pages. No doorway pages, no auto-generated thin pages, no fake reviews or rankings.
- Articles must be original, specific and useful. Do not mass-produce near-duplicate articles for link placement.
- Do not invent statistics, endorsements, guarantees or product capabilities. Mark uncertain statements as guidance, not fact.
- Prefer official sources (Google Search Central, Bing Webmaster Tools, IndexNow) for technical claims.
- Keep navigation, titles, canonical URLs, sitemap and article index consistent.

## Privacy and secret rules — non-negotiable

Never commit or publish:

- passwords, API keys, tokens, cookies, private keys, SSH keys, certificates;
- personal email addresses, phone numbers, billing details, customer or order data;
- private server IPs, internal hostnames, panel URLs, local Windows/Unix paths;
- screenshots or logs containing credentials or personal information;
- real `.env` files, credential stores or database dumps.

Use environment variables or placeholder values (for example `INDEXNOW_KEY` in the shell) instead of hard-coding secrets. Examples must use obvious placeholders such as `your-public-indexnow-key` or `yinghua1.xyz`.

Before every commit:

```bash
python scripts/check_secrets.py
python -m unittest discover -s tests -v
```

CI runs both checks. If the scanner flags a false positive, fix or explicitly allowlist it in `scripts/check_secrets.py` rather than committing a real secret.

Git author identity uses the GitHub noreply address; do not add a personal email to commit metadata.

## Publishing workflow

1. Edit `docs/` and/or `scripts/` locally.
2. Run tests and secret scan.
3. Check relative links in `docs/` and update `docs/sitemap.xml` for new pages.
4. Commit on `main` with a clear message.
5. Push to `origin main`; GitHub Pages rebuilds automatically from `docs/`.
6. Verify new pages return HTTP 200 and contain the intended 1–2 related links.

Do not remove the `Related sites` policy, security scan, or privacy rules without an explicit maintainer decision.
