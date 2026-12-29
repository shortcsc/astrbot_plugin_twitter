import copy

import pytest

from support.fakes import _message_settings
from support.fakes import MediaImage, Video


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["text", "screenshot"])
@pytest.mark.parametrize("translated", [True, False])
async def test_standalone_link_preview_separates_media_and_uses_translation(media_plugin_module, mode, translated):
    contexts = []

    async def render(_template, context, **_kwargs):
        contexts.append(context)
        return "https://example.com/card.png"

    service = media_plugin_module.TweetMessageService(
        object(), object(), render, _message_settings(
            media_plugin_module, text_render_mode=mode, send_media_separately=False,
            no_text=True, pre_download_media=False, include_tweet_link=True,
        ),
    )
    tweet = {"tweet_id": "123", "text": "original main", "images": ["https://example.com/a.jpg"]}
    original = copy.deepcopy(tweet)
    chain, media, footer = await service.build_standalone_link_preview(
        "tester", tweet, translated_text="译文正文" if translated else None,
        translate_model="model" if translated else None,
    )
    assert tweet == original
    assert footer.text == "https://x.com/i/status/123"
    assert not any("https://x.com/i/status/123" in getattr(part, "text", "") for part in chain)
    assert len(media) == 1 and isinstance(media[0], MediaImage)
    assert not any(isinstance(part, Video) for part in chain)
    if mode == "screenshot":
        assert len(contexts) == 1
        assert contexts[0]["tweet"]["text"] == ("译文正文" if translated else "original main")
        assert contexts[0]["tweet"]["media"][0]["url"] == "https://example.com/a.jpg"
    else:
        text = str([getattr(part, "text", "") for part in chain])
        assert ("译文正文" if translated else "original main") in text
        if translated:
            assert "original main" not in text
        assert not any(isinstance(part, MediaImage) for part in chain)


@pytest.mark.asyncio
async def test_session_translation_keeps_link_preview(media_plugin_module):
    contexts = []

    async def render(_template, context, **_kwargs):
        contexts.append(context)
        return "https://example.com/card.png"

    service = media_plugin_module.TweetMessageService(
        object(), object(), render, _message_settings(media_plugin_module, text_render_mode="screenshot"),
    )
    card = {"url": "https://example.com/video", "title": "Video preview",
            "description": "", "domain": "example.com", "image": "https://example.com/thumb.jpg"}
    tweet = {"tweet_id": "123", "text": "original main", "card": card}
    original = copy.deepcopy(tweet)
    for send_original in (True, False):
        contexts.clear()
        await service.build_message_chain(
            "tester", tweet, {"send_original": send_original},
            translated_text="译文正文", translate_model="model",
        )
        assert contexts[-1]["tweet"]["text"] == "译文正文"
        assert contexts[-1]["tweet"]["card"] == card
    assert tweet == original


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["text", "screenshot"])
async def test_session_original_disabled_never_renders_original(media_plugin_module, mode):
    contexts = []

    async def render(_template, context, **_kwargs):
        contexts.append(context)
        return "https://example.com/card.png"

    service = media_plugin_module.TweetMessageService(
        object(), object(), render, _message_settings(media_plugin_module, text_render_mode=mode),
    )
    tweet = {"tweet_id": "123", "text": "original main", "quote": {
        "text": "original quote", "translated_text": "译文引用",
    }}
    original = copy.deepcopy(tweet)
    chain = await service.build_message_chain(
        "tester", tweet, {"send_original": False}, translated_text="译文正文", translate_model="model",
    )
    assert tweet == original
    if mode == "screenshot":
        assert len(contexts) == 1
        assert contexts[0]["tweet"]["text"] == "译文正文"
        assert contexts[0]["tweet"]["quote"]["text"] == "译文引用"
        assert "original" not in str(contexts[0])
    else:
        assert "original" not in str([getattr(part, "text", "") for part in chain])
        assert "译文正文" in str([getattr(part, "text", "") for part in chain])


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["text", "screenshot"])
async def test_session_original_disabled_falls_back_when_translation_fails(media_plugin_module, mode):
    contexts = []

    async def render(_template, context, **_kwargs):
        contexts.append(context)
        return "https://example.com/card.png"

    service = media_plugin_module.TweetMessageService(
        object(), object(), render, _message_settings(media_plugin_module, text_render_mode=mode),
    )
    chain = await service.build_message_chain("tester", {"text": "original main"}, {"send_original": False})
    if mode == "screenshot":
        assert len(contexts) == 1
        assert contexts[0]["tweet"]["text"] == "original main"
    else:
        assert "original main" in str([getattr(part, "text", "") for part in chain])


@pytest.mark.asyncio
async def test_session_original_settings_are_independent(plugin_env):
    _module, make, data, *_ = plugin_env
    service = make().subscription_service
    await service.set_session_original("bot:GroupMessage:1", False)
    assert (await service.get_session_settings())["bot:GroupMessage:1"]["send_original"] is False
    assert "bot:GroupMessage:2" not in await service.get_session_settings()
    assert "twitter_session_settings" in data
