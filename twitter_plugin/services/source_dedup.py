"""Identify original posts and retain successful sends for 48 hours."""

import re
from datetime import datetime
from urllib.parse import urlsplit

SOURCE_DEDUP_SECONDS = 48 * 60 * 60


def _status_id(value: object) -> str:
    text = str(value or "").strip()
    return text if text.isascii() and text.isdigit() and len(text) <= 40 else ""


def is_media_quote(tweet: dict) -> bool:
    """引用者附带自己的图片或视频时，按原创处理过滤和去重。"""
    return bool(
        not tweet.get("retweet") and isinstance(tweet.get("quote"), dict) and tweet["quote"]
        and (tweet.get("images") or tweet.get("videos"))
    )


def referenced_source_id(tweet: dict) -> str:
    """Return the outer retweet or quote target, if its ID is known."""
    if tweet.get("retweet"):
        return _status_id(tweet.get("tweet_id"))
    if is_media_quote(tweet):
        return ""
    quote = tweet.get("quote")
    if not isinstance(quote, dict) or not quote:
        return ""
    tweet_id = _status_id(quote.get("tweet_id"))
    if tweet_id:
        return tweet_id
    url = str(quote.get("url") or "")
    try:
        parsed = urlsplit(url)
        if parsed.hostname in {"x.com", "www.x.com", "twitter.com", "www.twitter.com"}:
            match = re.fullmatch(r"/[^/]+/status/([0-9]+)/?", parsed.path)
            return _status_id(match.group(1)) if match else ""
    except ValueError:
        pass
    return ""


def sent_source_ids(tweet: dict) -> tuple[str, ...]:
    """Remember the displayed post and, for quotes, the quoted original."""
    own_id = _status_id(tweet.get("tweet_id"))
    source_id = referenced_source_id(tweet)
    return tuple(dict.fromkeys(item for item in (own_id, source_id) if item))


def recent_sources(raw: object, now: float) -> dict[str, dict[str, float]]:
    """Discard expired or malformed entries from the session index."""
    if not isinstance(raw, dict):
        return {}
    result = {}
    for umo, entries in raw.items():
        if not isinstance(umo, str) or not isinstance(entries, dict):
            continue
        valid = {
            key: stamp for key, stamp in entries.items()
            if isinstance(key, str) and _status_id(key)
            and type(stamp) in (int, float)
            and now - SOURCE_DEDUP_SECONDS < stamp <= now
        }
        if valid:
            result[umo] = valid
    return result


def include_recent_deliveries(history: dict, subscriptions: dict, now: float) -> dict:
    """Include known IDs from older, bounded delivery summaries."""
    for author in subscriptions.values():
        if not isinstance(author, dict):
            continue
        for umo, config in (author.get("subscribers") or {}).items():
            if not isinstance(config, dict):
                continue
            for record in config.get("recent_deliveries") or []:
                if not isinstance(record, dict):
                    continue
                tweet_id = _status_id(record.get("tweet_id"))
                try:
                    stamp = datetime.fromisoformat(record["delivered_at"]).timestamp()
                except (KeyError, TypeError, ValueError, OverflowError):
                    continue
                if tweet_id and now - SOURCE_DEDUP_SECONDS < stamp <= now:
                    entries = history.setdefault(umo, {})
                    entries[tweet_id] = max(entries.get(tweet_id, 0), stamp)
    return history
