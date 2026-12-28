import sys
import types

import pytest

from support.fakes import FakePlatform, Image, Plain


@pytest.mark.asyncio
@pytest.mark.parametrize("image_result", [True, False, None])
async def test_qq_screenshot_must_be_confirmed_before_link(plugin_env, monkeypatch, image_result):
    module, make, _data, ordinary, _fail = plugin_env
    plugin = make()
    platform = FakePlatform("official", name="qq_official")
    plugin.context.platform_manager.platform_insts.append(platform)
    calls = []

    async def upload(_event, data, file_type, **target):
        calls.append(("upload", data, file_type, target))
        return "media"

    async def post(**payload):
        calls.append(("post", payload))
        return image_result if payload["msg_type"] == 7 else True

    async def convert(_image):
        return "base64-data"

    event_class = type("Event", (), {
        "IMAGE_FILE_TYPE": 1, "upload_group_and_c2c_image": staticmethod(upload),
    })
    monkeypatch.setitem(sys.modules,
        "astrbot.core.platform.sources.qqofficial.qqofficial_message_event",
        types.SimpleNamespace(QQOfficialMessageEvent=event_class))
    monkeypatch.setattr(Image, "convert_to_base64", convert, raising=False)
    platform.client = types.SimpleNamespace(api=types.SimpleNamespace(post_group_message=post))
    chain_module = sys.modules[f"{module.__package__}.twitter_plugin.services.tweet_message_service"]
    image = Image(file="screenshot")
    chain = chain_module.TweetMessageChain(
        [image, Plain("https://x.com/i/status/123")], required_images=[image],
    )
    receipts = []
    sent = await plugin.delivery_service.send_plain_chain_resilient(
        "official:GroupMessage:group", chain, on_primary_sent=lambda: receipts.append(True),
    )
    assert sent is (image_result is True)
    assert bool(receipts) is (image_result is True)
    assert not ordinary
    assert calls[0] == ("upload", "base64-data", 1, {"group_openid": "group"})
    assert [call[1]["msg_type"] for call in calls if call[0] == "post"] == (
        [7, 2] if image_result is True else [7]
    )
