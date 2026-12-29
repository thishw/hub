from pathlib import Path
from tempfile import TemporaryDirectory
import runpy
import unittest

recent = runpy.run_path(str(Path(__file__).with_name("recent.py")))


def feed(host, days=(2, 1, 3, 5, 4)):
    items = "".join(f"""
      <item>
        <title>글 {day} &amp; &lt;b&gt;</title>
        <description><![CDATA[<p>A &amp; B. Next.</p>]]></description>
        <link>https://{host}/{day}/?a=1&amp;b=2</link>
        <pubDate>{day} Dec 2026 20:00:00 +0000</pubDate>
      </item>""" for day in days)
    return f"<rss><channel>{items}</channel></rss>"


def read(url):
    if "insight" in url:
        return feed("insight.thishw.com/posts")
    return feed("hiway.thishw.com/ko/blog")


class RecentTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.html = self.root / "index.html"
        self.xml = self.root / "sitemap.xml"
        self.html.write_text(recent["START"] + "old" + recent["END"])
        self.xml.write_text("<lastmod>old</lastmod>")

    def test_order_limits_escape_and_kst(self):
        recent["refresh"](self.root, read)
        html = self.html.read_text()
        self.assertEqual(html.count("https://insight."), 4)
        self.assertEqual(html.count("https://hiway."), 3)
        self.assertLess(html.index("글 5"), html.index("글 4"))
        self.assertIn("2026-12-06", html)
        self.assertIn("글 5 &amp; &lt;b&gt;", html)
        self.assertIn("A &amp; B.</div>", html)
        self.assertIn("?a=1&amp;b=2", html)
        self.assertNotIn("old", self.xml.read_text())

    def test_insight_takes_both_article_sections_and_nothing_else(self):
        def mixed(url):
            if "insight" not in url:
                return read(url)
            xml = feed("insight.thishw.com/posts", (1, 2, 3))
            for section, day in (("articles", 5), ("articles", 4), ("about", 7)):
                item = feed(f"insight.thishw.com/{section}", (day,))
                xml = xml.replace("</channel>", item[len("<rss><channel>"):-len("</channel></rss>")] + "</channel>")
            # A section's own list page is not an article.
            return xml.replace("/about/7/?a=1&amp;b=2", "/articles/")

        recent["refresh"](self.root, mixed)
        html = self.html.read_text()
        order = [f"insight.thishw.com/{p}/?a" for p in ("articles/5", "articles/4", "posts/3", "posts/2")]
        self.assertEqual([html.count(link) for link in order], [1, 1, 1, 1])
        self.assertEqual(sorted(order, key=html.index), order)
        self.assertEqual(html.count("https://insight."), 4)
        self.assertNotIn('href="https://insight.thishw.com/articles/"', html)

    def test_other_insight_pages_are_not_articles(self):
        def about_only(url):
            return feed("insight.thishw.com/about") if "insight" in url else read(url)

        with self.assertRaises(ValueError):
            recent["refresh"](self.root, about_only)

    def test_no_change_preserves_lastmod(self):
        recent["refresh"](self.root, read)
        self.xml.write_text("<lastmod>previous</lastmod>")
        recent["refresh"](self.root, read)
        self.assertEqual(self.xml.read_text(), "<lastmod>previous</lastmod>")

    def test_second_feed_failure_preserves_both_files(self):
        good = read("hiway")
        for bad in (feed("hiway.thishw.com/ko/blog", ()), "<rss>",
                    good.replace("https:", "http:"),
                    good.replace(".com/", ".com.evil/"),
                    good.replace(".com/", ".com@evil/"), None):
            def broken(url):
                if "insight" in url:
                    return read(url)
                if bad is None:
                    raise TimeoutError
                return bad

            with self.subTest(bad=bad), self.assertRaises((ValueError, SyntaxError, TimeoutError)):
                recent["refresh"](self.root, broken)
            self.assertIn("old", self.html.read_text())
            self.assertEqual(self.xml.read_text(), "<lastmod>old</lastmod>")


if __name__ == "__main__":
    unittest.main()
