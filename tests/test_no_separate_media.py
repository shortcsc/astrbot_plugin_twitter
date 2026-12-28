from unittest.mock import AsyncMock

import pytest

from support.fakes import MediaImage, _message_settings


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["text", "screenshot"])
@pytest.mark.parametrize("global_enabled", [False, True])
@pytest.mark.parametrize("suppressed", [False, True])
async def test_separate_media_obeys_global_and_subscription(
    media_plugin_module, mode, global_enabled, suppressed,
):
    contexts = []

    async def render(_template, context, **_kwargs):
        contexts.append(context)
        return "https://example.com/render.png"

    service = media_plugin_module.TweetMessageService(
        object(), object(), render, _message_settings(
            media_plugin_module, text_render_mode=mode,
            send_media_separately=global_enabled, pre_download_media=False, proxy=None,
        ),
    )
    tweet = {"tweet_id": "123", "text": "正文", "images": ["https://example.com/photo.jpg"]}
    config = {"no_separate_media": suppressed}
    chain = await service.build_message_chain("tester", tweet, config)
    images = [part for part in chain if isinstance(part, MediaImage)]
    assert len(images) == int(mode == "screenshot") + int(global_enabled and not suppressed)
    assert service.has_separately_sendable_media(tweet, config) == (global_enabled and not suppressed)
    if mode == "screenshot":
        assert contexts[0]["tweet"]["media"]
    media_only = await service.build_message_chain("tester", tweet, {**config, "media": True})
    assert bool(media_only) == (global_enabled and not suppressed)


@pytest.mark.asyncio
async def test_subscription_setting_defaults_and_isolated_updates(plugin_env, monkeypatch):
    _module, make, _data, *_ = plugin_env
    plugin = make()
    service = plugin.subscription_service
    monkeypatch.setattr(plugin.twitter_api, "get_user_info", AsyncMock(return_value={"status": True}), raising=False)
    monkeypatch.setattr(plugin.twitter_api, "get_user_newtimeline", AsyncMock(return_value=[]), raising=False)
    await service.add("bot:GroupMessage:1", "tester")
    await service.add("bot:GroupMessage:2", "tester")
    await service.update("bot:GroupMessage:1", "tester", {"no_separate_media": True})
    subscribers = (await service.get_snapshot())["tester"]["subscribers"]
    assert subscribers["bot:GroupMessage:1"]["no_separate_media"] is True
    assert subscribers["bot:GroupMessage:2"].get("no_separate_media", False) is False
