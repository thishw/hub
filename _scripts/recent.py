"""Refresh the homepage from the two Korean Hugo feeds."""
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import escape
from html.parser import HTMLParser
from pathlib import Path
import re
from urllib.request import urlopen
from xml.etree import ElementTree

KST = timezone(timedelta(hours=9))
SOURCES = (
    ("HW Insight", "https://insight.thishw.com/", ("articles/", "posts/"), 4),
    ("hiway-kit", "https://hiway.thishw.com/ko/blog/", ("",), 3),
)
START = "    <!-- recent:start -->"
END = "    <!-- recent:end -->"


class Summary(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)

    def handle_endtag(self, tag):
        if tag in ("p", "li", "div"):
            self.parts.append(" ")

    def extract(self, description):
        self.feed(description)
        self.close()
        text = " ".join("".join(self.parts).split())
        sentence = re.split(r"(?<=[.!?]) ", text, maxsplit=1)[0]
        return sentence if len(sentence) <= 110 else sentence[:109].rstrip() + "…"


def fetch(url):
    with urlopen(url, timeout=25) as response:
        return response.read(5_000_000)


def render(source, read):
    name, base, paths, limit = source
    sections = tuple(base + path for path in paths)
    root = ElementTree.fromstring(read(base + "index.xml"))
    posts = []
    for item in root.findall("./channel/item"):
        link = item.findtext("link", "").strip()
        if not link.startswith(sections) or link in sections:
            continue
        date = parsedate_to_datetime(item.findtext("pubDate", ""))
        if date.tzinfo is None:
            raise ValueError(f"Missing timezone in {name}")
        posts.append((date, link, item))
    if not posts:
        raise ValueError(f"No posts in {name}")

    lines = [f"    <h3>{name}</h3>"]
    for date, link, item in sorted(posts, key=lambda p: p[0], reverse=True)[:limit]:
        day = date.astimezone(KST).date()
        title = item.findtext("title", "").strip()
        summary = Summary().extract(item.findtext("description", ""))
        if not title or not summary:
            raise ValueError(f"Incomplete post in {name}")
        lines.extend([
            f'    <a class="card" href="{escape(link)}">',
            f'      <time datetime="{day}">{day}</time>',
            f'      <div class="name">{escape(title)}</div>',
            f'      <div class="desc">{escape(summary)}</div>',
            '    </a>',
        ])
    return "\n".join(lines)


def refresh(directory, read=fetch):
    home = directory / "index.html"
    sitemap = directory / "sitemap.xml"
    old = home.read_text(encoding="utf-8")
    before, rest = old.split(START)
    _, after = rest.split(END)
    sections = [render(source, read) for source in SOURCES]
    new = "\n".join([before + START, *sections, END + after])
    if new == old:
        return
    stamp = datetime.now(KST).isoformat(timespec="seconds")
    xml, count = re.subn("<lastmod>[^<]*</lastmod>", f"<lastmod>{stamp}</lastmod>",
                         sitemap.read_text(encoding="utf-8"))
    if count != 1:
        raise ValueError("Expected one homepage lastmod")
    home.write_text(new, encoding="utf-8")
    sitemap.write_text(xml, encoding="utf-8")


if __name__ == "__main__":
    refresh(Path(__file__).resolve().parents[1])
