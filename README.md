# Real Emoji

When you send food emojis to your personal AI assistant, it can react as if it has really eaten what you sent.

Real Emoji 是 AstrBot 的食物 emoji 投喂插件。发送 🌶️ 或 `:hot_pepper:`，代码计算份量和饱食度，再把判定及口感加入本轮临时上下文，由助手依照原有人格即兴回应。插件本身没有模型客户端，也不改系统提示。

## 安装与配置

在测试实例确认 AstrBot 版本与内置 agent runner。本候选版的元数据指定 4.30.3，与隔离 SDK 验证版本一致。目标实例的版本字符串和端到端行为仍需现场确认。把本目录复制为 `AstrBot/data/plugins/astrbot_plugin_real_emoji/`，使 main.py 和 metadata.yaml 位于该目录顶层，在 WebUI 的插件管理中重载。使用已有的正常对话模型与唤醒设置。插件仅依赖 Python 标准库与宿主提供的 AstrBot，无独立 API 密钥。

插件配置中的容量默认为 6 份，每 1800 秒线性回落 1 份，最低为零。二者均为可调工程默认值。每个 emoji 为 1 份，恰好达到容量可以接受，超过则整次拒收。超过食物建议量但容量足够时接受，并提示模型表现吃撑感。连续投喂同种食物累计份量，换食物或饱食度回落至零后重新计数。辣椒只提供辣感事实。

🚫 和 💩 一律拒收。🍷、🍺、🍶 默认拒收；管理员可在私有实例配置中填写已核实成年发送者，格式为平台实例 ID 与发送者 ID 用冒号连接。不要将真实标识放进发行文件。不采信聊天自报的年龄。拒收红酒时可建议 🧃。

## 离线验收

在本目录的父目录执行以下命令。第一项仅需 Python 3.10+。第二项需要测试环境已安装官方 AstrBot 4.30.3，请使用独立可写工作目录以容纳宿主初始化数据。

```sh
python3 -B -m unittest discover -s astrbot_plugin_real_emoji/tests -t . -v
python3 -B -m astrbot_plugin_real_emoji.tests.smoke_sdk
```

测试实例可依次发送 🍬、🍬🍬、🍷、普通文本“喜欢🍬吗”。前两轮应累计到三份且第二轮提示超建议量，未知年龄拒酒，普通文本按原有方式对话。实际措辞由已有模型生成。

## 输入、存储与运行边界

- 识别整条消息内的同种 Unicode 食物或别名，可混用、重复及加空格。混合食物、附带聊天文字、图片、提及或未映射的 QQ Face 段均跳过。SDK Plain 文本段支持拼接。完整映射见 catalog.py，32 种食物的口感与建议份量见 foods.json。
- 会话按 unified_msg_origin 隔离，使用插件 KV 存储饱食度及其更新时间、已吃种类与最近连续数量、三个最爱槽位。保留已有槽位，初始为空。没有自动偏好学习、逐次日记或持久化味觉。群聊共享该会话账本，酒类资格按发送者单独判断。
- 单实例内同会话按顺序处理。正常完成后写账，拒收和失败不更新。预留超时 120 秒会放弃该次更新，即使迟到的回复成功。去重窗口仅保留本进程最近 2048 个完成事件，重启后重放可能重复计入。多进程共写、真实平台送达和端到端延迟尚未验证。
- SDK 冒烟使用真实装饰器注册、过滤器、消息段及事件对象，手动驱动处理器。消息输入和 KV 使用测试数据，未连接 QQ、真实模型或生产实例。
- 宿主和测试 SDK 来源为 [AstrBot 官方项目](https://github.com/AstrBotDevs/AstrBot) 与 [PyPI 4.30.3](https://pypi.org/project/AstrBot/4.30.3/)。不随包分发 SDK 或其传递依赖。emoji 使用 Unicode 字符，由客户端字体呈现，未捆绑图像或字体。

## 许可证

[MIT License](LICENSE)
