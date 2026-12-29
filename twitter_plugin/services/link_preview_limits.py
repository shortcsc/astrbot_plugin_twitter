"""限制群聊自动解析的频率和并发。"""

from collections import OrderedDict
from time import monotonic


class GroupLinkPreviewLimits:
    def __init__(self, clock=monotonic):
        self.clock = clock
        self.users = OrderedDict()
        self.groups = OrderedDict()
        self.active = 0

    @staticmethod
    def _expire(entries, now, interval):
        while entries and now - next(iter(entries.values())) >= interval:
            entries.popitem(last=False)

    def try_start(self, platform: str, group: str, sender: str) -> bool:
        """在事件循环内同步检查并占用名额，不排队积压请求。"""
        now = self.clock()
        self._expire(self.users, now, 30)
        self._expire(self.groups, now, 10)
        user_key, group_key = (platform, sender), (platform, group)
        if self.active >= 2 or group_key in self.groups or (sender and user_key in self.users):
            return False
        if len(self.groups) >= 16384 or (sender and len(self.users) >= 16384):
            return False
        self.groups[group_key] = now
        if sender:
            self.users[user_key] = now
        self.active += 1
        return True

    def finish(self) -> None:
        self.active = max(0, self.active - 1)

    def cancel_claim(self, platform: str, group: str, sender: str, started: float) -> None:
        """仲裁未获解析权时撤销冷却，保留后续请求的记录。"""
        for entries, key in ((self.groups, (platform, group)), (self.users, (platform, sender))):
            if entries.get(key) == started:
                entries.pop(key, None)
