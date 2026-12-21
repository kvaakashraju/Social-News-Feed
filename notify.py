#!/usr/bin/env python3
"""Check RSS/Atom feeds and send new items to a Telegram chat.

Standard library only. Run:  python notify.py            (sends to Telegram)
                             python notify.py --print-only   (prints, no Telegram)
"""
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FEEDS_FILE = Path(os.environ.get("FEEDS_FILE", ROOT / "feeds.json"))
STATE_FILE = Path(os.environ.get("STATE_FILE", ROOT / "state.json"))
TOPICS_FILE = Path(os.environ.get("TOPICS_FILE", ROOT / "topics.json"))
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
PRINT_ONLY = "--print-only" in sys.argv
MAX_PER_FEED = int(os.environ.get("MAX_PER_FEED", "5"))   # newest items sent per feed per run
MAX_PER_RUN = int(os.environ.get("MAX_PER_RUN", "40"))    # total messages per run
KEEP_SEEN = 300                                           # remembered items per feed
FAIL_NOTICE_AFTER = 24                                    # consecutive failed runs before one warning
USER_AGENT = "Mozilla/5.0 (compatible; newsroom-alerts/1.0)"


def local(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def clean(text, limit=300):
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def compile_kw(kw):
    """Whole-word, plural-tolerant matcher. Short all-capital words (US, ICC, NCR)
    only match in capitals, so 'us' in ordinary text is not read as the US."""
    exact = kw.isupper() and len(re.sub(r"[^A-Za-z]", "", kw)) <= 3
    return re.compile(r"(?<!\w)" + re.escape(kw) + r"(?:s|es)?(?!\w)", 0 if exact else re.I)


def load_topics():
    """topics.json: [{"tag": "Delhi", "categories": ["National"], "keywords": [...]}]"""
    try:
        rules = json.loads(TOPICS_FILE.read_text())
    except FileNotFoundError:
        return []
    return [(r["tag"], set(r.get("categories", [])), [compile_kw(k) for k in r["keywords"]]) for r in rules]


def tags_for(title, category, topics):
    """Topic tags for a headline. Headline only, so passing mentions do not tag a story."""
    return [tag for tag, cats, pats in topics
            if (not cats or category in cats) and any(p.search(title) for p in pats)]


def child_text(el, names):
    for c in el:
        if local(c.tag) in names and (c.text or "").strip():
            return c.text.strip()
    return ""


def entry_link(el):
    for c in el:
        if local(c.tag) == "link":
            href = c.attrib.get("href")
            if href and c.attrib.get("rel", "alternate") == "alternate":
                return href.strip()
            if (c.text or "").strip():
                return c.text.strip()
    return ""


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read(5_000_000)


def parse(data):
    root = ET.fromstring(data)
    items = []
    for el in root.iter():
        if local(el.tag) in ("item", "entry"):
            title = clean(child_text(el, ("title",)))
            link = entry_link(el)
            key = child_text(el, ("guid", "id")) or link or title
            if key and (title or link):
                desc = clean(child_text(el, ("description", "summary")), 600)
                items.append({"key": key, "title": title or link, "link": link, "desc": desc})
    return items


def send(text):
    if PRINT_ONLY:
        print("-" * 40)
        print(text)
        return True
    body = urllib.parse.urlencode({"chat_id": CHAT_ID, "text": text}).encode()
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    for attempt in range(2):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=body), timeout=20) as resp:
                ok = json.load(resp).get("ok", False)
            time.sleep(1.1)
            return ok
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt == 0:
                try:
                    wait = json.load(e).get("parameters", {}).get("retry_after", 5)
                except Exception:
                    wait = 5
                time.sleep(min(int(wait) + 1, 60))
                continue
            print(f"Telegram error {e.code}: {e.read()[:200]!r}", file=sys.stderr)
            return False
        except Exception as e:
            print(f"Telegram error: {e}", file=sys.stderr)
            return False
    return False


def load_state():
    try:
        state = json.loads(STATE_FILE.read_text())
    except Exception:
        state = {}
    state.setdefault("seen", {})
    state.setdefault("fails", {})
    return state


def main():
    if not PRINT_ONLY and not (TOKEN and CHAT_ID):
        sys.exit("Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID (or use --print-only).")

    feeds = json.loads(FEEDS_FILE.read_text())
    topics = load_topics()
    state = load_state()
    sent_total = 0
    newly_seeded, working, failing, warnings = [], 0, [], []

    for feed in feeds:
        if feed.get("enabled", True) is False:
            continue
        url, name, cat = feed["url"], feed["name"], feed.get("category", "News")
        try:
            items = parse(fetch(url))
            if not items:
                raise ValueError("no items found")
        except Exception as e:
            failing.append(f"{name} ({type(e).__name__})")
            n = state["fails"].get(url, 0) + 1
            state["fails"][url] = n
            if n == FAIL_NOTICE_AFTER:
                warnings.append(f"{name} has failed {n} checks in a row. The feed address may have changed.")
            print(f"FAIL {name}: {e}", file=sys.stderr)
            continue

        working += 1
        state["fails"].pop(url, None)
        seen = state["seen"].get(url)
        if seen is None:                       # first time: remember everything, send nothing
            state["seen"][url] = [i["key"] for i in items][:KEEP_SEEN]
            newly_seeded.append(name)
            continue

        seen_set = set(seen)
        fresh = [i for i in reversed(items) if i["key"] not in seen_set]   # oldest first
        only = [compile_kw(k) for k in feed.get("only", [])]
        if only:                               # keep only stories matching the feed's "only" words
            keep = []
            for i in fresh:
                if any(p.search(i["title"] + " " + i["desc"]) for p in only):
                    keep.append(i)
                else:
                    seen.insert(0, i["key"])   # skipped for good, not re-checked next run
            fresh = keep
        if len(fresh) > MAX_PER_FEED:          # flood guard: skip the older ones silently
            for i in fresh[:-MAX_PER_FEED]:
                seen.insert(0, i["key"])
            fresh = fresh[-MAX_PER_FEED:]
        cat_tag = re.sub(r"[^A-Za-z0-9]", "", cat)
        for i in fresh:
            if sent_total >= MAX_PER_RUN:
                break                          # left unseen, sent on a later run
            tags = [cat_tag] + tags_for(i["title"], cat, topics)
            head = " ".join("#" + t for t in tags)
            msg = f"{head} | {name}\n{i['title']}\n{i['link']}".strip()
            if send(msg):
                seen.insert(0, i["key"])
                sent_total += 1
        state["seen"][url] = seen[:KEEP_SEEN]

    if newly_seeded:
        lines = [f"Setup check: {working} of {working + len(failing)} feeds are readable."]
        if failing:
            lines.append("Not readable: " + "; ".join(failing))
        lines.append("Alerts will start from the next new story.")
        send("\n".join(lines))
    for w in warnings:
        send(w)

    STATE_FILE.write_text(json.dumps(state, indent=1))
    print(f"Done. feeds ok={working} failed={len(failing)} sent={sent_total}")


if __name__ == "__main__":
    main()
