import sys

import pytest

from support.fakes import Image, Plain, _message_settings


@pytest.mark.asyncio
@pytest.mark.parametrize("primary_ok", [True, False])
async def test_qq_video_precedes_link(plugin_env, monkeypatch, primary_ok):
    module, make, *_ = plugin_env
    service = make().delivery_service
    chain_module = sys.modules[f"{module.__package__}.twitter_plugin.services.tweet_message_service"]
    image = Image(file="screenshot")
    chain = chain_module.TweetMessageChain(
        [image, Plain("https://x.com/i/status/123")], required_images=[image]
    )
    calls = []

    async def send(_umo, parts, **_kwargs):
        calls.append("link" if any(isinstance(p, Plain) for p in parts) else "image")
        return primary_ok

    async def videos(_umo, _parts):
        calls.append("video")

    monkeypatch.setattr(service, "send_plain_chain_resilient", send)
    monkeypatch.setattr(service, "send_prepared_videos", videos)
    result = await service.send_qq_official_with_videos("official:FriendMessage:test", chain, [object()])
    assert result is primary_ok
    assert calls == (["image", "video", "link"] if primary_ok else ["image"])


@pytest.mark.asyncio
async def test_screenshot_media_download_without_proxy(media_plugin_module):
    calls = []

    class API:
        async def download_media_to_data_uri(self, url):
            calls.append(url)
            return "data:image/jpeg;base64,AAAA"

    service = media_plugin_module.TweetMessageService(
        object(), API(), None,
        _message_settings(media_plugin_module, pre_download_media=True, proxy=None),
    )
    result = await service.prepare_screenshot_media({"images": ["http://internal/image.jpg"]})
    assert calls == ["http://internal/image.jpg"]
    assert result["images"] == ["data:image/jpeg;base64,AAAA"]
