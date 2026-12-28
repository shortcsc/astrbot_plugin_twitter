import types

import pytest

from support.fakes import FakePlatform, Image, Plain


@pytest.mark.asyncio
@pytest.mark.parametrize("with_link", [True, False])
async def test_qq_media_source_uses_bold_name_only(plugin_env, monkeypatch, with_link):
    module, make, *_ = plugin_env
    plugin = make()
    platform = FakePlatform("official", name="qq_official")
    plugin.context.platform_manager.platform_insts.append(platform)
    calls = []

    async def post(**payload):
        calls.append(payload)
        return True

    async def send_image(_umo, _image):
        pass

    platform.client = types.SimpleNamespace(api=types.SimpleNamespace(post_group_message=post))
    monkeypatch.setattr(plugin.delivery_service, "_send_qq_official_image", send_image)
    import sys
    chains = sys.modules[f"{module.__package__}.twitter_plugin.services.tweet_message_service"]
    image, caption = Image(file="photo"), Plain("来自 名称 @tester")
    chain = chains.TweetMessageChain(
        [image, caption, *([Plain("https://x.com/i/status/123")] if with_link else [])],
        required_images=[image], media_source=(caption, "名称", "tester"),
    )
    chain, _ = plugin.delivery_service.split_plain_chain_and_videos(chain)
    assert await plugin.delivery_service.send_plain_chain_resilient("official:GroupMessage:group", chain)
    assert calls[0]["markdown"]["content"] == (
        "来自 **名称** @tester" + ("\n[查看原帖](https://x.com/i/status/123)" if with_link else "")
    )


@pytest.mark.asyncio
async def test_regular_qq_link_includes_source(plugin_env):
    _module, make, *_ = plugin_env
    plugin = make()
    platform = FakePlatform("official", name="qq_official")
    plugin.context.platform_manager.platform_insts.append(platform)
    calls = []

    async def post(**payload):
        calls.append(payload)
        return True

    platform.client = types.SimpleNamespace(api=types.SimpleNamespace(post_group_message=post))
    chain = await plugin.message_service.build_message_chain(
        "tester", {"username": "tester", "screen_name": "名称", "tweet_id": "123", "text": "正文"},
    )
    chain, _ = plugin.delivery_service.split_plain_chain_and_videos(chain)
    assert await plugin.delivery_service.send_plain_chain_resilient("official:GroupMessage:group", chain)
    assert calls[0]["markdown"]["content"] == "来自 **名称** @tester\n[查看原帖](https://x.com/i/status/123)"
