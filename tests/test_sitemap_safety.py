import gzip
import unittest
from unittest.mock import patch

from training import crawl_web


class SitemapSafetyTests(unittest.TestCase):
    def test_parses_plain_sitemap_and_filters_cross_origin_locations(self):
        body = (
            b"<urlset><url><loc>https://docs.example.org/a</loc></url>"
            b"<url><loc>https://other.example.org/b</loc></url></urlset>"
        )
        pages, nested = crawl_web._sitemap_locations(
            body,
            "https://docs.example.org/sitemap.xml",
            "https://docs.example.org/sitemap.xml",
            10,
        )
        self.assertEqual(pages, ["https://docs.example.org/a"])
        self.assertEqual(nested, [])

    def test_parses_gzip_sitemap_with_same_bounded_path(self):
        body = gzip.compress(
            b"<urlset><url><loc>https://docs.example.org/a</loc></url></urlset>"
        )
        pages, nested = crawl_web._sitemap_locations(
            body,
            "https://docs.example.org/sitemap.xml.gz",
            "https://docs.example.org/sitemap.xml.gz",
            10,
        )
        self.assertEqual(pages, ["https://docs.example.org/a"])
        self.assertEqual(nested, [])

    def test_sitemap_index_separates_nested_maps(self):
        body = (
            b"<sitemapindex><sitemap>"
            b"<loc>https://docs.example.org/nested.xml</loc>"
            b"</sitemap></sitemapindex>"
        )
        pages, nested = crawl_web._sitemap_locations(
            body,
            "https://docs.example.org/sitemap.xml",
            "https://docs.example.org/sitemap.xml",
            10,
        )
        self.assertEqual(pages, [])
        self.assertEqual(nested, ["https://docs.example.org/nested.xml"])

    def test_corrupt_gzip_sitemap_fails_as_a_policy_error(self):
        with self.assertRaises(crawl_web.SitemapLimitError):
            crawl_web._read_sitemap_payload(
                b"not a gzip stream",
                "https://docs.example.org/sitemap.xml.gz",
            )

    def test_gzip_expansion_is_bounded(self):
        body = gzip.compress(b"x" * 129)
        with patch.object(crawl_web, "MAX_SITEMAP_EXPANDED_BYTES", 128):
            with self.assertRaises(crawl_web.SitemapLimitError):
                crawl_web._read_sitemap_payload(
                    body, "https://docs.example.org/sitemap.xml.gz"
                )

    def test_gzip_compression_ratio_is_bounded(self):
        body = gzip.compress(b"x" * 2000)
        with (
            patch.object(crawl_web, "MAX_SITEMAP_EXPANDED_BYTES", 10_000),
            patch.object(crawl_web, "MAX_SITEMAP_COMPRESSION_RATIO", 2),
        ):
            with self.assertRaises(crawl_web.SitemapLimitError):
                crawl_web._read_sitemap_payload(
                    body, "https://docs.example.org/sitemap.xml.gz"
                )

    def test_xml_nesting_and_element_count_are_bounded(self):
        body = (
            b"<urlset><url><loc>https://docs.example.org/a</loc>"
            b"</url></urlset>"
        )
        with patch.object(crawl_web, "MAX_SITEMAP_DEPTH", 2):
            with self.assertRaises(crawl_web.SitemapLimitError):
                crawl_web._sitemap_locations(
                    body,
                    "https://docs.example.org/sitemap.xml",
                    "https://docs.example.org/sitemap.xml",
                    10,
                )
        with patch.object(crawl_web, "MAX_SITEMAP_ELEMENTS", 2):
            with self.assertRaises(crawl_web.SitemapLimitError):
                crawl_web._sitemap_locations(
                    body,
                    "https://docs.example.org/sitemap.xml",
                    "https://docs.example.org/sitemap.xml",
                    10,
                )


if __name__ == "__main__":
    unittest.main()

    def test_nested_sitemap_index_depth_is_bounded(self):
        seed = "https://docs.example.org"
        root = "https://docs.example.org/root.xml"
        child = "https://docs.example.org/child.xml"
        grandchild = "https://docs.example.org/grandchild.xml"
        requested = []

        root_body = (
            f"<sitemapindex><sitemap><loc>{child}</loc></sitemap></sitemapindex>"
        ).encode()
        child_body = (
            f"<sitemapindex><sitemap><loc>{grandchild}</loc></sitemap></sitemapindex>"
        ).encode()

        def fake_request(url, **kwargs):
            requested.append(url)
            if url.endswith("/robots.txt"):
                return f"Sitemap: {root}\\n".encode(), url, 200
            if url == "https://docs.example.org/sitemap.xml":
                return b"", url, 404
            if url == root:
                return root_body, url, 200
            if url == child:
                return child_body, url, 200
            raise AssertionError(f"Unexpected sitemap request: {url}")

        with (
            patch.object(crawl_web, "MAX_SITEMAP_INDEX_DEPTH", 1),
            patch.object(crawl_web, "request_once", side_effect=fake_request),
            patch.object(crawl_web, "allowed", return_value=True),
            patch.object(crawl_web, "BUDGET_EXHAUSTED", False),
            patch.object(crawl_web, "control_reason", return_value=None),
        ):
            pages = crawl_web.sitemap_urls(seed, 10, should_stop=lambda: None)

        self.assertEqual(pages, [])
        self.assertIn(root, requested)
        self.assertIn(child, requested)
        self.assertNotIn(grandchild, requested)
