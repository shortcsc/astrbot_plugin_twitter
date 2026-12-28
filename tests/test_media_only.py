import pytest

from support.fakes import MediaImage, Plain, Video, _message_settings


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["text", "screenshot"])
async def test_media_only_sends_own_media_without_text_or_render(media_plugin_module, mode):
    async def render(*_args, **_kwargs):
        pytest.fail("仅媒体不应渲染正文")

    class API:
        async def get_remote_file_size(self, _url):
            return 1

    service = media_plugin_module.TweetMessageService(
        object(), API(), render, _message_settings(
            media_plugin_module, text_render_mode=mode, send_media_separately=True,
            pre_download_media=False, proxy=None, include_tweet_link=True,
        ),
    )
    tweet = {"tweet_id": "123", "username": "tester", "screen_name": "显示名称", "text": "正文", "images": ["https://example.com/main.jpg"],
             "videos": ["https://example.com/main.mp4"],
             "quote": {"text": "引用", "images": ["https://example.com/quote.jpg"]}}
    chain = await service.build_message_chain("tester", tweet, {"media": True})
    assert [type(part) for part in chain] == [MediaImage, Video, Plain, Plain]
    assert chain[-2].text == "来自 显示名称 @tester"
    assert chain[-1].text == "https://x.com/i/status/123"
    for excluded in ({"quote": tweet["quote"]}, {**tweet, "retweet": {"id": "1"}}, {"text": "正文"}):
        assert not await service.build_message_chain("tester", excluded, {"media": True})


@pytest.mark.asyncio
async def test_media_only_respects_separate_media_disabled(media_plugin_module):
    service = media_plugin_module.TweetMessageService(
        object(), object(), None, _message_settings(media_plugin_module, send_media_separately=False),
    )
    assert not await service.build_message_chain("tester", {"images": ["https://example.com/a.jpg"]}, {"media": True})
