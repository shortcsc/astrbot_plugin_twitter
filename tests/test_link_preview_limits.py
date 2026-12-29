import pytest


def test_group_limits_and_concurrency(provider_plugin_module):
    import sys

    module = sys.modules[f"{provider_plugin_module.__package__}.twitter_plugin.services.link_preview_limits"]
    now = [0.0]
    limits = module.GroupLinkPreviewLimits(clock=lambda: now[0])
    assert limits.try_start("p", "g1", "u1")
    assert not limits.try_start("p", "g1", "u2")
    assert not limits.try_start("p", "g2", "u1")
    assert limits.try_start("p", "g2", "u2")
    assert not limits.try_start("p", "g3", "u3")
    limits.finish()
    limits.finish()
    now[0] = 10
    assert not limits.try_start("p", "g1", "u1")
    assert limits.try_start("p", "g1", "u3")
    limits.finish()
    now[0] = 30
    assert limits.try_start("p", "g2", "u1")
    limits.finish()


@pytest.mark.asyncio
@pytest.mark.parametrize("name", [
    "follow_twitter", "batch_follow_twitter", "unfollow_twitter", "batch_unfollow_twitter",
    "clear_all_subscriptions", "list_follows", "toggle_push", "test_tweet", "parse_tweet_link",
])
async def test_group_commands_are_blocked(provider_plugin_module, name):
    plugin = provider_plugin_module.TwitterPlugin.__new__(provider_plugin_module.TwitterPlugin)

    class Event:
        stopped = False

        def get_group_id(self):
            return "group"

        def stop_event(self):
            self.stopped = True

    event = Event()
    assert [item async for item in getattr(plugin, name)(event)] == []
    assert event.stopped
