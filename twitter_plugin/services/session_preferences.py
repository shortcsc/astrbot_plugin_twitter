"""Resolve session preferences while preserving older subscription settings."""

from .source_dedup import is_media_quote

LANGUAGE_MODES = ("translation", "original", "both")


def language_mode(settings: dict | None) -> str:
    settings = settings or {}
    mode = settings.get("language_mode")
    if mode in LANGUAGE_MODES:
        return mode
    return "both" if settings.get("send_original", True) else "translation"


def message_settings(subscription: dict, session: dict) -> dict:
    """Apply current session preferences to the message settings."""
    return {
        **subscription,
        "send_original": bool(session.get("send_original", True)),
        "language_mode": session.get("language_mode"),
        "no_separate_media": bool(session.get("disable_separate_media", False))
        or bool(subscription.get("no_separate_media", False)),
    }


def excludes_tweet(tweet: dict, subscription: dict, session: dict) -> bool:
    """Apply session and subscription filters to the outer tweet type."""
    if tweet.get("retweet"):
        return bool(session.get("hide_retweets") or subscription.get("hide_retweets"))
    if tweet.get("quote"):
        if is_media_quote(tweet):
            return False
        return bool(session.get("hide_quotes") or subscription.get("hide_quotes"))
    return False

