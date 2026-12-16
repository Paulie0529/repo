#!/usr/bin/env python3
"""Turn a Telegram Desktop JSON export of a channel into files an AI can read.

Usage:
    python convert.py <export_folder> <output_folder> [--merge-seconds 90]

<export_folder> holds result.json (Telegram Desktop -> Export chat history -> JSON).

It writes:
    <output>/posts/YYYY-MM.md   posts by month, with images linked inline
    <output>/media/...          copies of the images and files that posts use
    <output>/posts.jsonl        one normalised post per line (for scripts)
    <output>/INDEX.md           summary: period, counts, month list

Only the Python standard library is needed (3.8+).
"""
import argparse
import json
import shutil
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

NOT_INCLUDED = "(File not included"
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif"}


def render_text(text):
    """Telegram writes text as a string or as a list of strings and entity dicts."""
    if isinstance(text, str):
        return text
    parts = []
    for piece in text or []:
        if isinstance(piece, str):
            parts.append(piece)
            continue
        kind, value = piece.get("type"), piece.get("text", "")
        if kind == "text_link":
            parts.append(f"[{value}]({piece.get('href', '')})")
        elif kind == "bold":
            parts.append(f"**{value}**" if value.strip() else value)
        elif kind == "italic":
            parts.append(f"*{value}*" if value.strip() else value)
        elif kind in ("code", "pre"):
            parts.append(f"`{value}`")
        else:  # plain, link, hashtag, mention, cashtag, ...
            parts.append(value)
    return "".join(parts)


def hashtags(text):
    if isinstance(text, str):
        return []
    return [p["text"] for p in text or [] if isinstance(p, dict) and p.get("type") == "hashtag"]


def media_of(msg):
    """Return a list of (relative_path, kind) for media attached to one message."""
    found = []
    if msg.get("photo"):
        found.append((msg["photo"], "photo"))
    if msg.get("file"):
        found.append((msg["file"], msg.get("media_type") or "file"))
    return found


def load_posts(export_dir, merge_seconds):
    data = json.loads((export_dir / "result.json").read_text(encoding="utf-8"))
    posts = []
    for msg in data.get("messages", []):
        if msg.get("type") != "message":
            continue  # skip service messages (pins, title changes, ...)
        date = datetime.fromisoformat(msg["date"])
        text = render_text(msg.get("text", "")).strip()
        media = media_of(msg)
        prev = posts[-1] if posts else None
        # Albums are exported as separate messages a few seconds apart, usually
        # with the caption on only one of them: fold caption-less media into
        # the post just before it.
        if (prev and media and not text and merge_seconds > 0
                and (date - prev["_date"]).total_seconds() <= merge_seconds):
            prev["media"].extend(media)
            prev["merged_ids"].append(msg["id"])
            continue
        posts.append({
            "id": msg["id"],
            "merged_ids": [],
            "_date": date,
            "date": date.isoformat(),
            "edited": msg.get("edited"),
            "forwarded_from": msg.get("forwarded_from"),
            "reply_to": msg.get("reply_to_message_id"),
            "text": text,
            "hashtags": hashtags(msg.get("text")),
            "media": media,
        })
    return data.get("name", "channel"), posts


def copy_media(export_dir, out_dir, rel):
    if rel.startswith(NOT_INCLUDED):
        return None
    src = export_dir / rel
    if not src.is_file():
        return None
    dst = out_dir / "media" / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    if not dst.exists():
        shutil.copy2(src, dst)
    return "../media/" + rel


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("export_dir", type=Path)
    ap.add_argument("out_dir", type=Path)
    ap.add_argument("--merge-seconds", type=int, default=90,
                    help="fold caption-less media sent within this many seconds into the previous post (0 = off)")
    args = ap.parse_args()

    if not (args.export_dir / "result.json").is_file():
        sys.exit(f"result.json not found in {args.export_dir}. Export in JSON format, not HTML.")

    name, posts = load_posts(args.export_dir, args.merge_seconds)
    (args.out_dir / "posts").mkdir(parents=True, exist_ok=True)

    by_month = defaultdict(list)
    missing = 0
    kinds = Counter()
    for post in posts:
        links = []
        for rel, kind in post["media"]:
            kinds[kind] += 1
            link = copy_media(args.export_dir, args.out_dir, rel)
            if link is None:
                missing += 1
            links.append((link, kind, rel))
        post["_links"] = links
        by_month[post["_date"].strftime("%Y-%m")].append(post)

    for month, items in sorted(by_month.items()):
        lines = [f"# {name} — {month}", "", f"Posts: {len(items)}", ""]
        for p in items:
            lines.append(f"## {p['_date']:%Y-%m-%d %H:%M} · post {p['id']}")
            meta = []
            if p["forwarded_from"]:
                meta.append(f"forwarded from {p['forwarded_from']}")
            if p["reply_to"]:
                meta.append(f"reply to post {p['reply_to']}")
            if p["edited"]:
                meta.append(f"edited {p['edited']}")
            if meta:
                lines.append(f"_{' · '.join(meta)}_")
            lines.append("")
            if p["text"]:
                lines.append(p["text"])
                lines.append("")
            for link, kind, rel in p["_links"]:
                if link is None:
                    lines.append(f"> [{kind} missing from export: {Path(rel).name if not rel.startswith(NOT_INCLUDED) else 'not downloaded'}]")
                elif Path(link).suffix.lower() in IMAGE_EXT:
                    lines.append(f"![{kind}]({link})")
                else:
                    lines.append(f"[{kind}: {Path(link).name}]({link})")
            lines.append("")
        (args.out_dir / "posts" / f"{month}.md").write_text("\n".join(lines), encoding="utf-8")

    with (args.out_dir / "posts.jsonl").open("w", encoding="utf-8") as f:
        for p in posts:
            rec = {k: v for k, v in p.items() if not k.startswith("_")}
            rec["media"] = [{"path": link[3:] if link else None, "kind": kind}
                            for link, kind, _ in p["_links"]]
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    first, last = (posts[0]["_date"], posts[-1]["_date"]) if posts else (None, None)
    index = [
        f"# {name} — export index", "",
        f"- Period: {first:%Y-%m-%d} – {last:%Y-%m-%d}" if posts else "- Period: (no posts)",
        f"- Posts: {len(posts)} (with text: {sum(1 for p in posts if p['text'])})",
        f"- Media: " + (", ".join(f"{k} {v}" for k, v in kinds.most_common()) or "none"),
        f"- Media missing from export: {missing}", "",
        "## Months", "",
    ]
    index += [f"- [{m}](posts/{m}.md) — {len(v)} posts" for m, v in sorted(by_month.items())]
    (args.out_dir / "INDEX.md").write_text("\n".join(index) + "\n", encoding="utf-8")

    print("\n".join(index[2:6]))
    print(f"Written to {args.out_dir}")


if __name__ == "__main__":
    main()
