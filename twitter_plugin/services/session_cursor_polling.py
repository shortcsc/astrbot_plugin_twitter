"""Independent session cursors and automatic retry."""

import asyncio
import copy
from time import monotonic

from astrbot.api import logger

from .platform_support import meta_value, platform_instances
from .polling_service import PollingService
from .subscription_service import SubscriptionService
from .tweet_delivery_service import DeliveryState, TweetDeliveryService

BACKUP = "twitter_cursor_backup_v1"
PROGRESS = "twitter_session_cursors_v1"
FIELDS = ("since_id", "processed_tweet_ids", "pending_tweet_items",
          "pending_delivery_ids", "pending_skip_ids")


def cursor_from(author, subscriber):
    return {"since_id": str(author.get("since_id") or ""),
            "processed_tweet_ids": copy.deepcopy(author.get("processed_tweet_ids") or []),
            "pending_tweet_items": SubscriptionService.pending_tweet_items(author),
            "pending_delivery_ids": copy.deepcopy(subscriber.get("pending_delivery_ids") or []),
            "pending_skip_ids": copy.deepcopy(subscriber.get("pending_skip_ids") or [])}


class SessionStore:
    def __init__(self, base):
        self.base = base
        self.lock = asyncio.Lock()
        self.progress = None
        self.backup = None

    async def initialize(self):
        async with self.lock:
            if self.progress is not None:
                return
            get, put = self.base._get_kv_data, self.base._put_kv_data
            backup = await get(BACKUP, None)
            if backup is None:
                snapshot = await self.base.get_snapshot()
                backup = {name: {umo: cursor_from(author, sub)
                          for umo, sub in author.get("subscribers", {}).items()}
                          for name, author in snapshot.items()}
                await put(BACKUP, backup)
                if await get(BACKUP, None) != backup:
                    raise RuntimeError("cursor backup verification failed")
            if not isinstance(backup, dict):
                raise RuntimeError("invalid cursor backup")
            progress = await get(PROGRESS, None)
            if progress is None:
                progress = {umo: {} for sessions in backup.values() for umo in sessions}
                for name, sessions in backup.items():
                    for umo, state in sessions.items():
                        progress[umo][name] = copy.deepcopy(state)
                await put(PROGRESS, progress)
                if await get(PROGRESS, None) != progress:
                    raise RuntimeError("cursor migration verification failed")
            if not isinstance(progress, dict):
                raise RuntimeError("invalid session cursors")
            self.backup, self.progress = backup, progress

    async def update(self, umo, changes):
        async with self.lock:
            updated = copy.deepcopy(self.progress)
            updated.setdefault(umo, {}).update(copy.deepcopy(changes))
            await self.base._put_kv_data(PROGRESS, updated)
            self.progress = updated

    async def ensure(self, umo, name, api):
        if name in self.progress.get(umo, {}):
            return
        # New subscriptions start at the current timeline, without replaying old posts.
        ids = await api.get_user_newtimeline(name)
        cursor = str(ids[-1]) if ids else ""
        await self.update(umo, {name: {"since_id": cursor,
                                      "processed_tweet_ids": [cursor] if cursor else []}})


class SessionSubscriptions(SubscriptionService):
    def __init__(self, base, store, umo, api):
        super().__init__(base._get_kv_data, base._put_kv_data, api, base._provider_ready)
        self.base, self.store, self.umo = base, store, umo

    async def get_all(self):
        original = await self.base.get_all()
        result = {}
        for name, author in original.items():
            sub = (author.get("subscribers") or {}).get(self.umo)
            if not isinstance(sub, dict):
                continue
            await self.store.ensure(self.umo, name, self.twitter_api)
            state = self.store.progress[self.umo][name]
            projected = copy.deepcopy(author)
            for field in FIELDS:
                projected.pop(field, None)
            for field in ("since_id", "processed_tweet_ids", "pending_tweet_items"):
                if field in state:
                    projected[field] = copy.deepcopy(state[field])
            config = copy.deepcopy(sub)
            for field in ("pending_delivery_ids", "pending_skip_ids"):
                config.pop(field, None)
                if field in state:
                    config[field] = copy.deepcopy(state[field])
            projected["subscribers"] = {self.umo: config}
            result[name] = projected
        return result

    async def save_all(self, data):
        changes = {}
        for name, author in data.items():
            sub = (author.get("subscribers") or {}).get(self.umo)
            if sub is not None:
                changes[name] = {field: copy.deepcopy(author[field]) for field in
                                 ("since_id", "processed_tweet_ids", "pending_tweet_items")
                                 if field in author}
                changes[name].update({field: copy.deepcopy(sub[field]) for field in
                                      ("pending_delivery_ids", "pending_skip_ids") if field in sub})
        await self.store.update(self.umo, changes)
        # Keep the existing dashboard history, without writing any legacy cursors.
        try:
            async with self.base._lock:
                original = await self.base.get_all()
                changed = False
                for name, author in data.items():
                    sub = (author.get("subscribers") or {}).get(self.umo, {})
                    target = original.get(name, {}).get("subscribers", {}).get(self.umo)
                    if target is not None and "recent_deliveries" in sub:
                        history = sub["recent_deliveries"]
                        if target.get("recent_deliveries") != history:
                            target["recent_deliveries"] = copy.deepcopy(history)
                            changed = True
                if changed:
                    await self.base.save_all(original)
        except Exception as exc:
            logger.warning(f"保存会话发送历史失败: {exc}")


class RoundAPI:
    def __init__(self, api):
        self.api, self.cache = api, {}

    def __getattr__(self, name):
        return getattr(self.api, name)

    @property
    def nitter_url(self):
        return self.api.nitter_url

    @nitter_url.setter
    def nitter_url(self, value):
        self.api.nitter_url = value

    async def cached(self, method, *args):
        key = (method, *args)
        if key not in self.cache:
            self.cache[key] = asyncio.create_task(getattr(self.api, method)(*args))
        return copy.deepcopy(await self.cache[key])

    async def get_user_timeline_items(self, *args):
        return await self.cached("get_user_timeline_items", *args)

    async def get_tweet(self, *args):
        return await self.cached("get_tweet", *args)


class SessionPolling:
    """Poll each session independently and retain failed deliveries for retry."""

    def __init__(self, base, api, delivery, polling):
        self.base, self.api, self.delivery, self.polling = base, api, delivery, polling
        self.store = SessionStore(base)
        self.round_lock = asyncio.Lock()
        self.retry_after = {}

    def session_ready(self, umo):
        parts = umo.split(":", 2)
        if len(parts) != 3 or parts[1] != "GroupMessage":
            return True
        platform_id, _, session_id = parts
        session_id = session_id.rsplit("_", 1)[-1]
        for platform in platform_instances(self.delivery.context):
            meta = platform.meta()
            if meta_value(meta, "id") != platform_id or meta_value(meta, "name") != "qq_official":
                continue
            # QQOfficial can silently skip sends when the group scene is unknown.
            scenes = getattr(platform, "_session_scene", None)
            scene = scenes.get(session_id) if isinstance(scenes, dict) else None
            if scene == "channel":
                return bool(getattr(platform, "_session_last_message_id", {}).get(session_id))
            return scene == "group" and bool(getattr(platform, "_allow_group_proactive_send", False))
        return True

    async def collect_pending(self, api, authors, waiting):
        # Keep collecting while a session is waiting for permission or a failed delivery.
        for name, author in authors.items():
            for umo in (author.get("subscribers") or {}):
                state = self.store.progress.get(umo, {}).get(name)
                if state is None:
                    continue
                pending = SubscriptionService.pending_tweet_items(state)
                receipts = list(state.get("pending_delivery_ids") or []) + list(state.get("pending_skip_ids") or [])
                if not pending and not receipts and umo not in waiting:
                    continue
                ids = [state.get("since_id", "")] + [i["tweet_id"] for i in pending] + receipts
                cursor = str(max((int(i) for i in ids if str(i).isdigit()), default=0))
                key = ("get_user_timeline_items", name, cursor if cursor != "0" else "")
                cached = key in api.cache
                try:
                    items = await api.get_user_timeline_items(name, key[2])
                    updated = copy.deepcopy(state)
                    if items and SubscriptionService._merge_pending_items(updated, name, items):
                        await self.store.update(umo, {name: updated})
                except Exception as exc:
                    logger.warning(f"收集 @{name} 待发推文失败，保留已有游标: {exc}")
                if not cached:
                    await asyncio.sleep(1.5)

    async def check_all(self):
        async with self.round_lock:
            await self.store.initialize()
            authors = await self.base.get_snapshot()
            api = RoundAPI(self.api)
            sessions = {umo for a in authors.values() for umo in (a.get("subscribers") or {})}
            waiting = set()
            for umo in sorted(sessions):
                view = SessionSubscriptions(self.base, self.store, umo, api)
                await view.get_all()
                if not self.session_ready(umo) or monotonic() < self.retry_after.get(umo, 0):
                    waiting.add(umo)
                    continue

                class ObservedDelivery(TweetDeliveryService):
                    failed = False

                    async def push_to_subscribers(self, *args, **kwargs):
                        try:
                            result = await super().push_to_subscribers(*args, **kwargs)
                            self.failed |= result.state is DeliveryState.FAILED
                            return result
                        except Exception:
                            self.failed = True
                            raise

                    async def flush_collected(self, *args, **kwargs):
                        result = await super().flush_collected(*args, **kwargs)
                        self.failed |= bool(result.failed_authors)
                        return result

                sender = ObservedDelivery(self.delivery.context, view, self.delivery.messages, self.delivery.settings)
                poll = PollingService(api, view, sender, self.polling.settings)
                await poll.check_all()
                if sender.failed:
                    self.retry_after[umo] = monotonic() + 120
                    waiting.add(umo)
            await self.collect_pending(api, authors, waiting)
