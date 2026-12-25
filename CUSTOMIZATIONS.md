# 自用版项目记录

## 当前状态

用户确认插件目前稳定运行。这里记录个人 fork、运行环境、已完成的定制和容易混淆的配置，供以后排错和更新时参考。

## 仓库与安装来源

- 个人 fork：`shortcsc/astrbot_plugin_twitter`
- 自用改动分支：`custom`
- `master` 保留作上游同步基线；日常自用修改放在 `custom`。
- `metadata.yaml` 的显示名为“Twitter 推文转发（自用版）”，更新仓库地址指向个人 fork。
- 保持插件标识 `astrbot_plugin_twitter`，替换原插件使用；不要让原版和自用版同时运行。

## 运行环境

- AstrBot PC 桌面版，用户截图中为 v4.30.5。
- 消息平台：QQ 官方机器人。
- Nitter：部署在 Linux 云服务器 Docker 容器中，容器名为 `nitter`，端口 8080；配套 Redis 容器。不要把公网 IP、密钥或机器人凭证写进仓库。
- 自定义字体文件保存在 AstrBot 数据目录之外的本地位置。字体需要在实际执行截图渲染的 `astrbot-t2i-service` 环境中可用；仅安装在 Windows 桌面系统上不保证服务端渲染能找到。

## 已实现的个性化改动

- 推文截图 CSS 字体名使用“**大签字笔体**”，正文 22px。字体文件不提交进仓库。
- 翻译成功且译文与原文不同时，分别生成纯原文截图和纯译文截图；引用帖按对应版本显示。截图外的媒体附件不重复追加。
- 开启单独发送媒体时，仅追加监控账号自己发布的媒体。转帖原帖和引用原帖的媒体保留在截图预览中，不单独发送。
- 帖子链接使用短格式 `https://x.com/i/status/{推文ID}`。
- QQ 官方机器人通过原生 Markdown 发送可点击的“查看原帖”。由于 QQ 消息类型限制，链接与截图分成两条消息发送。
- 自动识别推文链接后停止继续处理同一事件，避免截图发出后 AI 再额外回复。
- QQ 官方机器人推文发送使用普通消息发送服务，避免把 `MessageChain` 对象交给 `event.chain_result()`。
- QQ 官方视频发送：AstrBot 从 MP4 地址下载到临时本地文件，再将文件交给 QQ 官方适配器上传；其它平台继续沿用 URL 视频组件。发送完成后临时文件清理；超限或失败时回退为视频链接。
- 订阅面板支持显示已在线 QQ 官方平台的已知群订阅。QQ 官方平台不提供通用群列表查询，因此面板依据在线平台实例和已保存的群会话来判定是否可管理。

## 容易混淆的配置

### Nitter 视频配置

在服务器 `/root/nitter/nitter.conf` 的 `[Preferences]` 段配置，不要把偏好项只放在 `[Config]` 段：

```toml
[Preferences]
hlsPlayback = true
proxyVideos = false
```

在 QQ 视频链路中：
- `hlsPlayback = false` 时插件可能从 Nitter 页面拿不到视频地址。
- `hlsPlayback = true` 且 `proxyVideos = true` 时曾返回 Nitter 代理的 `.m3u8` 播放列表，QQ 官方上传会报“富媒体文件下载失败”。
- `hlsPlayback = true` 且 `proxyVideos = false` 会暴露 MP4 源地址，供自用版插件先下载，再交给 QQ 上传。

修改后重启 Nitter 容器：`docker restart nitter`。

### 链接解析与 Agent 摘要查询

- “推文链接解析模式”控制新链接的解析：自动模式直接发链接；命令模式使用 `/推特解析 <推文链接>`；关闭则不解析。
- `twitter_agent_query_enabled` 允许 Agent 查询本会话最近成功推送的摘要，默认关闭。它不负责抓取任意新推文链接，也不要求日常使用链接解析命令。

## 分支更新与安全

1. 将上游更新同步到 fork 的 `master`。
2. 把 `master` 合并进 `custom`，逐项检查本文件列出的行为。
3. 解决冲突后再更新 AstrBot 中安装的自用版。
4. 不要从 Ars1027 原仓库直接更新自用安装。
5. 不提交字体文件、HMAC key、服务器 IP、机器人 Token 或其它凭证。

## 相关提交

- `14d619e`：插件显示名和更新仓库地址指向自用 fork。
- `5d6e110`：QQ 官方机器人视频改为本地下载后上传。
- `8575d44`：订阅面板识别在线 QQ 官方平台的已知群订阅。
