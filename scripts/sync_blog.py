"""Sync InfBlog RSS posts and live GitHub repository stars into README.md.

    python scripts/sync_blog.py

Standard library only — no external dependencies required.
Uses GITHUB_TOKEN / GH_TOKEN if set, otherwise falls back to public REST API.
"""
from __future__ import annotations

import datetime as dt
import email.utils
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

FEED_URL = "https://infinitescope.site/feed.xml"
POST_LIMIT = 5
README = Path(__file__).resolve().parent.parent / "README.md"
TZ_CN = dt.timezone(dt.timedelta(hours=8))

STAR_RE = re.compile(
    r"<!-- STAR:([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)(?::(\d+))? -->[\s\S]*?<!-- /STAR -->"
)


def fetch_posts(limit: int = POST_LIMIT) -> list[str]:
    req = urllib.request.Request(
        FEED_URL,
        headers={
            "User-Agent": "InfiniteScope-Profile-Sync/1.0",
            "Accept": "application/rss+xml, application/xml, text/xml",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        root = ET.fromstring(resp.read())

    items: list[tuple[str, str, str, list[str]]] = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        if not title or not link:
            continue

        parts = urllib.parse.urlsplit(link)
        safe_link = urllib.parse.urlunsplit(
            parts._replace(path=urllib.parse.quote(parts.path, safe="/%"))
        )

        date_str = "----.--.--"
        pub = (item.findtext("pubDate") or "").strip()
        if pub:
            try:
                parsed = email.utils.parsedate_to_datetime(pub)
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=dt.timezone.utc)
                date_str = parsed.astimezone(TZ_CN).strftime("%Y-%m-%d")
            except (TypeError, ValueError):
                pass

        cats = [c.text.strip() for c in item.findall("category") if c.text and c.text.strip()][:3]
        items.append((date_str, title, safe_link, cats))
        if len(items) >= limit:
            break

    lines: list[str] = []
    for idx, (date_str, title, link, cats) in enumerate(items):
        branch = "└──" if idx == len(items) - 1 else "├──"
        tags = f"  <i>{html.escape(' · '.join(cats))}</i>" if cats else ""
        lines.append(
            f'  {branch} {date_str}  <a href="{html.escape(link, quote=True)}">'
            f"<b>{html.escape(title)}</b></a>{tags}"
        )
    return lines


def format_stars(count: int) -> str:
    if count >= 10000:
        return f"★ {count / 1000:.0f}k"
    if count >= 1000:
        return f"★ {count / 1000:.1f}k"
    return f"★ {count}"


def fetch_repo_stars(repos: list[str]) -> dict[str, int]:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    headers = {
        "User-Agent": "InfiniteScope-Profile-Sync/1.0",
        "Accept": "application/vnd.github+json",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    counts: dict[str, int] = {}
    for repo in repos:
        url = f"https://api.github.com/repos/{repo}"
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read())
            if isinstance(data.get("stargazers_count"), int):
                counts[repo] = data["stargazers_count"]
        except Exception as e:  # noqa: BLE001
            print(f"[warn] failed to fetch stars for {repo}: {e}", file=sys.stderr)
    return counts


def update_blog_block(text: str, lines: list[str]) -> str:
    if not lines:
        return text
    block = "\n".join(lines)
    updated, count = re.subn(
        r"(<!-- BLOG:START -->)[\s\S]*?(<!-- BLOG:END -->)",
        lambda m: f"{m.group(1)}{block}{m.group(2)}",
        text,
        count=1,
    )
    if count == 0:
        raise RuntimeError("Missing <!-- BLOG:START --> / <!-- BLOG:END --> markers in README.md")
    return updated


def update_star_markers(text: str, counts: dict[str, int]) -> tuple[str, int]:
    updated_count = 0

    def repl(match: re.Match[str]) -> str:
        nonlocal updated_count
        repo = match.group(1)
        width = int(match.group(2)) if match.group(2) else 0
        if repo not in counts:
            return match.group(0)
        formatted = format_stars(counts[repo])
        padded = formatted.ljust(width) if width > 0 else formatted
        updated_count += 1
        tag_open = f"<!-- STAR:{repo}" + (f":{width}" if match.group(2) else "") + " -->"
        return f"{tag_open}{padded}<!-- /STAR -->"

    return STAR_RE.sub(repl, text), updated_count


def main() -> None:
    text = README.read_text(encoding="utf-8")
    new_text = text

    # 1. Sync InfBlog RSS posts
    posts: list[str] = []
    try:
        posts = fetch_posts()
        new_text = update_blog_block(new_text, posts)
    except Exception as e:  # noqa: BLE001
        print(f"[warn] blog RSS sync skipped: {e}", file=sys.stderr)

    # 2. Sync live GitHub star counts for all <!-- STAR:owner/repo --> markers
    repos = list(dict.fromkeys(m.group(1) for m in STAR_RE.finditer(new_text)))
    star_counts = fetch_repo_stars(repos) if repos else {}
    new_text, star_hits = update_star_markers(new_text, star_counts)

    changed = new_text != text
    if changed:
        README.write_text(new_text, encoding="utf-8")

    print(
        f"Synced {len(posts)} posts, {star_hits}/{len(repos)} repo stars "
        f"({'updated' if changed else 'no changes'})."
    )


if __name__ == "__main__":
    main()
