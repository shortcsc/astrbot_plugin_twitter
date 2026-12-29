import pytest

from support.fakes import At, Plain


@pytest.mark.asyncio
@pytest.mark.parametrize("group,parts,enabled,stopped", [
    ("group", [At("bot"), Plain("hello")], True, True),
    ("group", [At("bot"), Plain("https://x.com/a/status/123")], True, True),
    ("group", [At("other"), Plain("hello")], True, False),
    ("group", [At("all")], True, False),
    ("group", [Plain("https://x.com/a/status/123")], True, False),
    ("", [At("bot")], True, False),
    ("group", [At("bot")], False, False),
])
async def test_ignore_group_bot_mentions(provider_plugin_module, group, parts, enabled, stopped):
    plugin = provider_plugin_module.TwitterPlugin.__new__(provider_plugin_module.TwitterPlugin)
    plugin.ignore_group_mentions = enabled

    class Event:
        is_stopped = False

        def get_group_id(self):
            return group

        def get_self_id(self):
            return "bot"

        def get_messages(self):
            return parts

        def stop_event(self):
            self.is_stopped = True

    event = Event()
    await plugin.ignore_group_bot_mentions(event)
    assert event.is_stopped is stopped
