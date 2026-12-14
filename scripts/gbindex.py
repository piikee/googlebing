#!/usr/bin/env python3
"""googlebing — small, dependency-free Google/Bing indexing diagnostics.

The tool deliberately uses only network checks that a site owner can run:
DNS, HTTPS/TLS, robots.txt, sitemap.xml, HTML meta robots/canonical, and
IndexNow submission. It does not spoof crawler user agents and it does not
scrape search results.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import dataclasses
import datetime as dt
import json
import os
import re
import socket
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Iterable

__version__ = "1.0.0"
USER_AGENT = "googlebing-audit/1.0 (+https://github.com/piikee/googlebing)"
DEFAULT_TIMEOUT = 12.0
MAX_BODY = 2_000_000


@dataclasses.dataclass
class FetchResult:
    status: int | None = None
    final_url: str = ""
    content_type: str = ""
    server: str = ""
    body: str = ""
    error: str = ""
    elapsed_ms: int = 0

    @property
    def ok(self) -> bool:
        return self.status is not None and 200 <= self.status < 400


def normalize_domain(value: str) -> str:
    raw = (value or "").strip()
    if not raw or raw.startswith("#"):
        raise ValueError("empty domain")
    if "://" in raw:
        host = urllib.parse.urlsplit(raw).hostname or ""
    else:
        host = raw.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
    host = host.strip().lower().rstrip(".")
    if not host or len(host) > 253:
        raise ValueError(f"invalid domain: {value!r}")
    if not re.fullmatch(r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9-]{2,63}", host):
        raise ValueError(f"invalid domain: {value!r}")
    return host


def read_domains(path: str) -> list[str]:
    text = Path(path).read_text(encoding="utf-8-sig")
    seen: set[str] = set()
    out: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            host = normalize_domain(line)
        except ValueError:
            continue
        if host not in seen:
            seen.add(host)
            out.append(host)
    return out


def fetch(url: str, timeout: float = DEFAULT_TIMEOUT) -> FetchResult:
    started = dt.datetime.now()
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.8,zh-CN;q=0.7",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(MAX_BODY)
            charset = resp.headers.get_content_charset() or "utf-8"
            return FetchResult(
                status=resp.status,
                final_url=resp.geturl(),
                content_type=resp.headers.get("Content-Type", ""),
                server=resp.headers.get("Server", ""),
                body=raw.decode(charset, errors="replace"),
                elapsed_ms=int((dt.datetime.now() - started).total_seconds() * 1000),
            )
    except urllib.error.HTTPError as exc:
        raw = exc.read(MAX_BODY) if hasattr(exc, "read") else b""
        charset = exc.headers.get_content_charset() if exc.headers else None
        return FetchResult(
            status=exc.code,
            final_url=exc.geturl(),
            content_type=(exc.headers.get("Content-Type", "") if exc.headers else ""),
            server=(exc.headers.get("Server", "") if exc.headers else ""),
            body=raw.decode(charset or "utf-8", errors="replace"),
            elapsed_ms=int((dt.datetime.now() - started).total_seconds() * 1000),
        )
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        return FetchResult(error=f"{type(exc).__name__}: {reason}", elapsed_ms=int((dt.datetime.now() - started).total_seconds() * 1000))


def resolve_dns(domain: str) -> dict[str, Any]:
    out: dict[str, Any] = {"ipv4": [], "ipv6": [], "error": ""}
    try:
        infos = socket.getaddrinfo(domain, None, type=socket.SOCK_STREAM)
    except OSError as exc:
        out["error"] = f"{type(exc).__name__}: {exc}"
        return out
    for family, _socktype, _proto, _canon, sockaddr in infos:
        ip = sockaddr[0]
        if family == socket.AF_INET:
            if ip not in out["ipv4"]:
                out["ipv4"].append(ip)
        elif family == socket.AF_INET6:
            if ip not in out["ipv6"]:
                out["ipv6"].append(ip)
    return out


def tls_info(domain: str, timeout: float = DEFAULT_TIMEOUT) -> dict[str, Any]:
    out: dict[str, Any] = {"ok": False, "days_left": None, "issuer": "", "error": ""}
    context = ssl.create_default_context()
    try:
        with socket.create_connection((domain, 443), timeout=timeout) as raw_sock:
            with context.wrap_socket(raw_sock, server_hostname=domain) as tls_sock:
                cert = tls_sock.getpeercert() or {}
                not_after = cert.get("notAfter")
                if not_after:
                    expires = dt.datetime.fromtimestamp(ssl.cert_time_to_seconds(not_after), tz=dt.timezone.utc)
                    out["days_left"] = (expires - dt.datetime.now(tz=dt.timezone.utc)).days
                issuer = cert.get("issuer") or []
                out["issuer"] = " / ".join(
                    "=".join(part) for rdn in issuer for part in rdn if len(part) == 2
                )
                out["ok"] = True
    except OSError as exc:
        out["error"] = f"{type(exc).__name__}: {exc}"
    return out


def parse_robots(text: str) -> dict[str, Any]:
    sitemaps: list[str] = []
    disallow = 0
    allow = 0
    for line in text.splitlines():
        m = re.match(r"^\s*([A-Za-z-]+)\s*:\s*(.*?)\s*$", line)
        if not m:
            continue
        key, value = m.group(1).lower(), m.group(2)
        if key == "sitemap" and value:
            if value not in sitemaps:
                sitemaps.append(value)
        elif key == "disallow":
            disallow += 1
        elif key == "allow":
            allow += 1
    return {"sitemaps": sitemaps, "disallow": disallow, "allow": allow}


def _attrs(tag: str) -> dict[str, str]:
    return {m.group(1).lower(): m.group(2) for m in re.finditer(r'([A-Za-z_:][-A-Za-z0-9_:.]*)\s*=\s*["\']([^"\']*)["\']', tag)}


def parse_html(body: str) -> dict[str, Any]:
    title_match = re.search(r"<title[^>]*>(.*?)</title>", body, re.I | re.S)
    title = re.sub(r"\s+", " ", title_match.group(1)).strip() if title_match else ""
    meta_robots = ""
    canonical = ""
    for tag in re.findall(r"<meta\b[^>]*>", body, re.I):
        attrs = _attrs(tag)
        if attrs.get("name", "").lower() == "robots":
            meta_robots = attrs.get("content", "").strip()
    for tag in re.findall(r"<link\b[^>]*>", body, re.I):
        attrs = _attrs(tag)
        if "canonical" in attrs.get("rel", "").lower().split():
            canonical = attrs.get("href", "").strip()
    return {"title": title[:200], "meta_robots": meta_robots, "canonical": canonical}


def parse_sitemap(body: str) -> dict[str, Any]:
    out: dict[str, Any] = {"kind": "", "url_count": 0, "sitemap_count": 0, "error": ""}
    try:
        root = ET.fromstring(body)
    except ET.ParseError as exc:
        out["error"] = f"XML parse error: {exc}"
        return out
    name = root.tag.split("}")[-1].lower()
    if name == "sitemapindex":
        out["kind"] = "sitemapindex"
        out["sitemap_count"] = sum(1 for el in root.iter() if el.tag.split("}")[-1].lower() == "sitemap")
    elif name == "urlset":
        out["kind"] = "urlset"
        out["url_count"] = sum(1 for el in root.iter() if el.tag.split("}")[-1].lower() == "url")
    else:
        out["kind"] = name
    return out


def audit_domain(domain: str, timeout: float = DEFAULT_TIMEOUT) -> dict[str, Any]:
    result: dict[str, Any] = {
        "domain": domain,
        "dns": resolve_dns(domain),
        "https": {},
        "http": {},
        "tls": {},
        "robots": {},
        "sitemap": {},
        "html": {},
        "issues": [],
    }
    if result["dns"]["error"]:
        result["issues"].append("DNS 未解析")
    https_fetch = fetch(f"https://{domain}/", timeout)
    result["https"] = dataclasses.asdict(https_fetch)
    result["tls"] = tls_info(domain, timeout)
    if https_fetch.error:
        result["issues"].append("HTTPS 访问失败")
    elif https_fetch.status is not None and https_fetch.status >= 400:
        result["issues"].append(f"HTTPS 返回 {https_fetch.status}")
    if not result["tls"]["ok"]:
        result["issues"].append("TLS 证书检查失败")
    elif result["tls"]["days_left"] is not None and result["tls"]["days_left"] < 14:
        result["issues"].append(f"TLS 证书剩余 {result['tls']['days_left']} 天")

    http_fetch = fetch(f"http://{domain}/", timeout)
    result["http"] = dataclasses.asdict(http_fetch)
    if http_fetch.error:
        result["issues"].append("HTTP 访问失败")

    base = f"https://{domain}" if https_fetch.ok else f"http://{domain}"
    robots_fetch = fetch(f"{base}/robots.txt", timeout)
    robots = parse_robots(robots_fetch.body)
    robots["status"] = robots_fetch.status
    robots["error"] = robots_fetch.error
    result["robots"] = robots
    if robots_fetch.error:
        result["issues"].append("robots.txt 读取失败")
    elif robots_fetch.status == 404:
        result["issues"].append("robots.txt 不存在")

    sitemap_urls = robots.get("sitemaps") or [f"{base}/sitemap.xml"]
    sitemap_url = sitemap_urls[0]
    sitemap_fetch = fetch(sitemap_url, timeout)
    sitemap = parse_sitemap(sitemap_fetch.body)
    sitemap.update({"url": sitemap_url, "status": sitemap_fetch.status, "error": sitemap_fetch.error})
    result["sitemap"] = sitemap
    if sitemap_fetch.error:
        result["issues"].append("sitemap 读取失败")
    elif sitemap_fetch.status == 404:
        result["issues"].append("sitemap 不存在")
    elif sitemap.get("error"):
        result["issues"].append("sitemap XML 无效")

    if https_fetch.ok and https_fetch.body:
        html = parse_html(https_fetch.body)
        result["html"] = html
        if not html["title"]:
            result["issues"].append("页面缺少 title")
        if "noindex" in (html["meta_robots"] or "").lower():
            result["issues"].append("页面标记 noindex")
        if not html["canonical"]:
            result["issues"].append("页面缺少 canonical")
    return result


def _cell(value: Any) -> str:
    if value is None:
        return "-"
    text = str(value).replace("|", "\\|").replace("\n", " ").strip()
    return text or "-"


def render_markdown(results: list[dict[str, Any]], source: str = "") -> str:
    lines: list[str] = []
    if source:
        lines += [f"# Google/Bing indexing audit: {source}", ""]
    else:
        lines += ["# Google/Bing indexing audit", ""]
    lines += [
        f"Generated: {dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        "",
        "| Domain | HTTPS | HTTP | TLS days | Title | robots | sitemap | canonical | Issues |",
        "|---|---:|---:|---:|---|---|---|---|---|",
    ]
    for r in results:
        issue_text = "；".join(r["issues"]) if r["issues"] else "无"
        lines.append(
            "| {domain} | {https} | {http} | {tls_days} | {title} | {robots} | {sitemap} | {canonical} | {issues} |".format(
                domain=_cell(r["domain"]),
                https=_cell(r["https"].get("status") if r["https"] else "ERR"),
                http=_cell(r["http"].get("status") if r["http"] else "ERR"),
                tls_days=_cell(r["tls"].get("days_left") if r["tls"].get("ok") else "ERR"),
                title=_cell(r["html"].get("title") if r["html"] else ""),
                robots=_cell((r["robots"].get("status") if r["robots"] else "")),
                sitemap=_cell((r["sitemap"].get("status") if r["sitemap"] else "")),
                canonical=_cell("是" if r["html"].get("canonical") else "否"),
                issues=_cell(issue_text),
            )
        )
    issue_counts: dict[str, int] = {}
    for r in results:
        for issue in r["issues"]:
            issue_counts[issue] = issue_counts.get(issue, 0) + 1
    lines += ["", "## Issue summary", ""]
    if issue_counts:
        for issue, count in sorted(issue_counts.items(), key=lambda item: (-item[1], item[0])):
            lines.append(f"- {issue}: {count}")
    else:
        lines.append("- No issues detected.")
    lines += ["", "## Notes", "", "- robots.txt 404 is common and is not a blocking error.", "- This tool checks discoverability basics; use Search Console / Bing Webmaster Tools for indexed URL counts.", "- It does not verify Googlebot/Bingbot rendering or guarantee indexing."]
    return "\n".join(lines) + "\n"


def save_json(results: list[dict[str, Any]], path: str) -> None:
    Path(path).write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")


def cmd_audit(args: argparse.Namespace) -> int:
    domains = read_domains(args.domains)
    if not domains:
        print("No valid domains found.", file=sys.stderr)
        return 2
    results: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        future_map = {pool.submit(audit_domain, d, args.timeout): d for d in domains}
        for future in concurrent.futures.as_completed(future_map):
            domain = future_map[future]
            try:
                result = future.result()
            except Exception as exc:  # defensive: one domain must not abort the batch
                result = {"domain": domain, "issues": [f"internal error: {type(exc).__name__}: {exc}"], "https": {}, "http": {}, "tls": {}, "robots": {}, "sitemap": {}, "html": {}}
            results.append(result)
    results.sort(key=lambda item: item["domain"])
    report = render_markdown(results, Path(args.domains).name)
    if args.output:
        Path(args.output).write_text(report, encoding="utf-8")
        print(f"Markdown report: {args.output}")
    else:
        print(report)
    if args.json:
        save_json(results, args.json)
        print(f"JSON report: {args.json}")
    return 0


def build_indexnow_payload(host: str, key: str, key_location: str, urls: Iterable[str]) -> dict[str, Any]:
    host = normalize_domain(host)
    cleaned: list[str] = []
    for url in urls:
        parsed = urllib.parse.urlsplit(url.strip())
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise ValueError(f"invalid URL: {url!r}")
        if parsed.hostname.lower() != host and not parsed.hostname.lower().endswith("." + host):
            raise ValueError(f"URL host does not belong to {host}: {url!r}")
        cleaned.append(url.strip())
    if not cleaned:
        raise ValueError("no URLs to submit")
    if not key.strip():
        raise ValueError("IndexNow key is empty")
    return {
        "host": host,
        "key": key.strip(),
        "keyLocation": key_location or f"https://{host}/{key.strip()}.txt",
        "urlList": cleaned[:10000],
    }


def read_url_list(files: list[str]) -> list[str]:
    urls: list[str] = []
    for path in files:
        for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                urls.append(line)
    return urls


def post_indexnow(payload: dict[str, Any], endpoint: str, timeout: float) -> tuple[int | None, str]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(endpoint, data=data, headers={"Content-Type": "application/json; charset=utf-8", "User-Agent": USER_AGENT}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read(10000).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(10000).decode("utf-8", errors="replace")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return None, f"{type(exc).__name__}: {exc}"


def cmd_indexnow(args: argparse.Namespace) -> int:
    key = args.key or os.environ.get("INDEXNOW_KEY", "")
    if not key:
        print("Provide --key or set INDEXNOW_KEY.", file=sys.stderr)
        return 2
    urls = read_url_list(args.files) + list(args.url or [])
    try:
        payload = build_indexnow_payload(args.host, key, args.key_location, urls)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    endpoint = args.endpoint or "https://api.indexnow.org/indexnow"
    print(f"IndexNow endpoint: {endpoint}")
    print(f"Host: {payload['host']}; URLs: {len(payload['urlList'])}")
    if args.dry_run:
        preview = dict(payload)
        preview["key"] = "***"
        preview["keyLocation"] = payload["keyLocation"].replace(key, "***") if payload.get("keyLocation") else ""
        print(json.dumps(preview, ensure_ascii=False, indent=2))
        return 0
    status, body = post_indexnow(payload, endpoint, args.timeout)
    print(f"HTTP status: {status}")
    if body:
        print(body[:2000])
    return 0 if status in (200, 202) else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="gbindex", description="Google/Bing indexing diagnostics and IndexNow helper")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)

    audit = sub.add_parser("audit", help="audit a domain list for DNS, HTTPS, robots, sitemap and HTML basics")
    audit.add_argument("domains", help="text file with one domain per line")
    audit.add_argument("--output", help="write Markdown report to this path")
    audit.add_argument("--json", dest="json", help="write JSON report to this path")
    audit.add_argument("--workers", type=int, default=4)
    audit.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)
    audit.set_defaults(func=cmd_audit)

    indexnow = sub.add_parser("indexnow", help="submit URLs with IndexNow (dry-run by default is recommended first)")
    indexnow.add_argument("--host", required=True, help="host that owns the URLs, e.g. yinghua1.xyz")
    indexnow.add_argument("--key", help="IndexNow key; prefer INDEXNOW_KEY env var")
    indexnow.add_argument("--key-location", help="public URL of the key file")
    indexnow.add_argument("--endpoint", default="https://api.indexnow.org/indexnow")
    indexnow.add_argument("--url", action="append", help="single URL; can be repeated")
    indexnow.add_argument("--dry-run", action="store_true")
    indexnow.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)
    indexnow.add_argument("files", nargs="*", help="files containing one URL per line")
    indexnow.set_defaults(func=cmd_indexnow)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
