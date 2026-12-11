# 来源、依赖与复现边界

|组件|本次取舍|
|---|---|
|本地 ad-drama-remake|保留三项交接检查脚本和导演要求，去掉个人工区路径，增加统一 CLI、测试与本地工作手册。|
|[REA 视频分析](https://github.com/JuneYaooo/rea-video/tree/684c5ac5df231225f8d601d2fe68c4dbb907493f)|由 requirements-rea.txt 固定 Git 提交。实测环境的 rea_video 内 83 个 Python、Markdown、YAML 与 JSON 文件按 LF 归一后与该提交一致。上游标注 Apache-2.0，安装时仍需审查间接依赖与模型权利。没有复制上游项目。|
|[waoowaoo 历史快照](https://github.com/waooAI/waoowaoo/tree/dfec20e32298ed675050329e4a41477024148399/src/lib/creative-skills/skills)|历史制作参考了 creative-core、script-development、creative-direction、asset-development、video-direction、music-direction 的顺序。本仓库提供独立整理的操作说明，不分发该软件或六份上游文档，默认流程不下载、不调用该仓库。|
|[Elastic License 2.0](https://www.elastic.co/licensing/elastic-license)|工区所用 waoowaoo 快照附此许可证，对向第三方提供其大量功能的托管或管理服务有限制。若网站要嵌入上游软件、原文或开放其功能，先单独核实适用条款与授权。本说明不作上线法律结论。|
|MiniMax H3 / TokenHub|照本轮实测请求结构重写了可选适配器。使用方提供自己的账户、合同、额度和可用模型。没有引入其他账号的 Key、凭据存储代码、请求 ID、供应商回执及下载地址。服务端协议和价格以上线时账户为准。|
|Codex CLI|参考[官方非交互模式](https://developers.openai.com/codex/noninteractive/)及[参数](https://developers.openai.com/codex/cli/reference/)，示例未依赖私有桌面认证。|
|FFmpeg / ASR / 生成图片|依部署环境自行提供，实测使用 Python 3.11、faster-whisper 1.2.1 small。离线计划检查不依赖第三方 Python 包。|

## 复现范围

公开样例包含整理后的文字、选区镜号、提示词、表演表、局部字幕、动作参考代码和参数。没有把原片、客户图片、生成视频、声音样本、付费账户数据纳入版本库。参考形象是否被识别，和是否可以商用，是两个需要分别核实的问题。网站发布前应核对上传、肖像、音色、模型输出、音乐和二次创作权利。

本仓库未替所有者选定对外开源许可证。上游许可各自有效。实际发布范围和商用授权由项目所有者决定。
