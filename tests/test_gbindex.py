import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("gbindex", ROOT / "scripts" / "gbindex.py")
assert SPEC and SPEC.loader
gb = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = gb
SPEC.loader.exec_module(gb)


class TestNormalization(unittest.TestCase):
    def test_domain_forms(self):
        self.assertEqual(gb.normalize_domain("Yinghua1.XYZ"), "yinghua1.xyz")
        self.assertEqual(gb.normalize_domain("https://www.yinghua1.xyz/a?b=1"), "www.yinghua1.xyz")
        self.assertEqual(gb.normalize_domain("yinghua1.xyz/path"), "yinghua1.xyz")

    def test_invalid_domain(self):
        for value in ["", "not a domain", "localhost", "http://"]:
            with self.assertRaises(ValueError):
                gb.normalize_domain(value)


class TestParsers(unittest.TestCase):
    def test_robots(self):
        parsed = gb.parse_robots("User-agent: *\nDisallow: /private\nAllow: /\nSitemap: https://yinghua1.xyz/sitemap.xml\n")
        self.assertEqual(parsed["sitemaps"], ["https://yinghua1.xyz/sitemap.xml"])
        self.assertEqual(parsed["disallow"], 1)
        self.assertEqual(parsed["allow"], 1)

    def test_html_meta(self):
        html = '<html><head><title> Hello  World </title><meta name="robots" content="noindex,follow"><link rel="canonical" href="https://yinghua1.xyz/a"></head></html>'
        parsed = gb.parse_html(html)
        self.assertEqual(parsed["title"], "Hello World")
        self.assertEqual(parsed["meta_robots"], "noindex,follow")
        self.assertEqual(parsed["canonical"], "https://yinghua1.xyz/a")

    def test_sitemap(self):
        body = '<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://yinghua1.xyz/a</loc></url><url><loc>https://yinghua1.xyz/b</loc></url></urlset>'
        parsed = gb.parse_sitemap(body)
        self.assertEqual(parsed["kind"], "urlset")
        self.assertEqual(parsed["url_count"], 2)


class TestIndexNow(unittest.TestCase):
    def test_payload(self):
        payload = gb.build_indexnow_payload("yinghua1.xyz", "abc123", "", ["https://yinghua1.xyz/a", "https://www.yinghua1.xyz/b"])
        self.assertEqual(payload["host"], "yinghua1.xyz")
        self.assertEqual(payload["keyLocation"], "https://yinghua1.xyz/abc123.txt")
        self.assertEqual(payload["urlList"], ["https://yinghua1.xyz/a", "https://www.yinghua1.xyz/b"])

    def test_foreign_host_rejected(self):
        with self.assertRaises(ValueError):
            gb.build_indexnow_payload("yinghua1.xyz", "abc123", "", ["https://other.quming1.xyz/a"])


class TestReport(unittest.TestCase):
    def test_markdown(self):
        result = {
            "domain": "yinghua1.xyz",
            "https": {"status": 200},
            "http": {"status": 301},
            "tls": {"ok": True, "days_left": 60},
            "html": {"title": "Example", "canonical": "https://yinghua1.xyz/", "meta_robots": ""},
            "robots": {"status": 200},
            "sitemap": {"status": 200},
            "issues": [],
        }
        report = gb.render_markdown([result], "domains.txt")
        self.assertIn("| yinghua1.xyz | 200 | 301 | 60 | Example | 200 | 200 | 是 | 无 |", report)
        self.assertIn("No issues detected", report)


if __name__ == "__main__":
    unittest.main()
