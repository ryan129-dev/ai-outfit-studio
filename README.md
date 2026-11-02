# 衣见 · AI Outfit Studio

选一套衣服，用 AI 生成穿搭照。可以放自己的照片，也可以不放，先看看穿出来是什么样。

在电脑上用，图片自动保存到“下载／衣见成片”。需要这台电脑的 Codex 已经用 ChatGPT 账号登录。

## 最简单：让 Codex 帮你装

把下面这段话发给电脑上的 Codex：

> 帮我从 https://github.com/lzq976291321/ai-outfit-studio/releases/latest 下载 ai-outfit-studio.zip，解压到本机。先阅读包里的 AGENTS.md 和 README.md，检查环境并启动网页。已有目录不要覆盖，不要替我连接账号或生成。

网页打开后，你自己点右上角“连接本机 ChatGPT”，选衣服，再点生成就行。

## 想自己启动也可以

1. [下载最新版 ZIP](https://github.com/lzq976291321/ai-outfit-studio/releases/latest/download/ai-outfit-studio.zip)，解压。
2. 电脑需要 Python 3.10+、Node.js 20+ 和 curl，不用装项目依赖。
3. 在解压后的文件夹打开终端，运行：

```sh
python3 -B start.py
```

Windows 可以用 `py -3 start.py`。启动后打开 [本地页面](http://127.0.0.1:8765/)，再手动连接账号。端口被占用时，加上 `--port 8766` 换一个。

## 用之前知道这几件事

- 可以一次选多套，也能换姿势和摄影风格，每套生成一张。
- 图片会交给 ChatGPT 处理，使用你的账号额度；不是离线生图。
- 清单和设置刷新就清空，已经保存到电脑的成片不会丢。
- 目前主要给电脑用，手机不能独立连接。导入图片不会自动拆衣服，也没有社区或商城。

更多操作和开发检查见[使用说明](docs/usage.md)，素材来源与许可见[这里](THIRD_PARTY_NOTICES.md)。
