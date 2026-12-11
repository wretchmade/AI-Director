# 使用说明

下文从仓库根目录运行，示例任务叫 `demo`。所有命令都使用同一个 Python。路径含空格时加引号。Windows PowerShell 可将 `python` 替换为 `& .\.venv\Scripts\python.exe`。输出为 UTF-8。新任务请用新目录，禁止直接修改 examples 下的样例。

## 环境

1. Git 和 Python 3.11。计划检查和测试只需标准库。
2. 本地媒体处理需要 PATH 上的 FFmpeg 和 ffprobe。确认 FFmpeg 有 libx264、AAC、ass、ebur128、alimiter 和 overlay。Windows 默认 Microsoft YaHei，Linux 安装 Noto Sans CJK SC，缺字体可能出现方框。可在 `pipeline/styles.ass` 修改字幕样式。
3. 读片可选安装已固定版本的 REA。建议隔离环境，OCR、Whisper 模型首次使用可能下载文件，生产机按需预缓存。装包前审查第三方依赖。Codex CLI 仅在使用 Agent 助手时需要。
4. TokenHub Key 仅在独立生成端需要。下列安装和检查命令均不提交视频任务。

```sh
python -m venv .venv
# Linux / macOS
. .venv/bin/activate
# Windows PowerShell 改用 .\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-rea.txt
python -m pip install -r requirements-media.txt
python -m pip install faster-whisper==1.2.1
python director.py doctor
ffmpeg -version
ffprobe -version
rea-video decompose --help
python -m unittest discover -s tests -v
```

doctor 只检查可执行文件是否在 PATH，不验证登录和额度。启用完整 17 项测试时，PowerShell 先执行 `$env:DIRECTOR_MEDIA_TEST='1'`，POSIX 先执行 `export DIRECTOR_MEDIA_TEST=1`。再运行上述 unittest。媒体测试在临时目录生成色块和正弦波，验证装段、裁切、合成、检片和对照页。不会访问计费服务。

## 先试已有样例

```sh
python director.py check examples/cloud-inn
python -c "import shutil; shutil.copytree('examples/cloud-inn','jobs/replay')"
python director.py handoff jobs/replay
python examples/cloud-inn/blocking.py jobs/replay/assets
```

最后一条需要 NumPy、Pillow、FFmpeg，导出托钟、震灯和跳勺的运动参考。它不会生成人物、图像参考或付费成片。样例没有上传真实媒体，所以 `preflight` 报缺少 `托钟.jpg` 属于预期。用自己的媒体时必须重新核对绑定表和画面。不要用样例剧本提交试错来验证安装。

## 新片操作顺序

### A　从视频开始

```sh
python -c "from pathlib import Path; Path('jobs/demo').mkdir(parents=True,exist_ok=True)"
# 将获准使用的参考片放到 jobs/demo/source.mp4
python director.py analyze jobs/demo jobs/demo/source.mp4
python director.py inspect jobs/demo/source.mp4 jobs/demo/source-review --asr small
```

`analyze` 跑本地 REA 的镜头与包装拆解，不开 VLM、分轨、内置语音识别及说话人分离。默认开启可用 OCR，`--no-ocr` 可关闭。结果在 `rea/`，复制一份 `breakdown.json` 到任务根目录。失败先看 `analysis.log`。如已有同片分析直接放入 breakdown，无需重复运行。inspect 的 `--asr` 可以省略，也可以传已缓存的 faster-whisper 模型目录。以 `review.json` 的时码和 sheet.jpg 找关键位置，出口图是 exit.jpg。分镜和转写需要复核。

选区采用原片第 0 帧起算、左闭右开。只做前 25.2 秒的 30 fps 剧情时，start=0，end=756。若提前裁了素材，则所有证据和镜号以裁后的文件重新编号。当前打包版限制恒定整数帧率。混合帧率或 29.97 素材应先转目标 CFR 再统一分析。查看某个原帧可用：

```sh
ffmpeg -v error -i jobs/demo/source.mp4 -vf "select=eq(n\,393)" -frames:v 1 jobs/demo/f393.jpg
```

先写 `brief.json`，包括用户指定选区、目标产品、产品事实、戏剧假设、不可变元素、想看什么和排除什么。参照[样例](../examples/cloud-inn/brief.json)。AI 读片时给它原片、关键帧和音轨证据。只喂一行标题不能完成读片。

### B　交接到编剧

按[文件协议](FORMAT.md)放置概述、人物、梗、关键节拍、创意选择和计划。需要分开读片与创意时，先运行底层命令，它不要求已有剧本或 plan：

```sh
python .agents/skills/ad-drama-remake/scripts/prepare_reference.py jobs/demo/breakdown.json jobs/demo/observations.json jobs/demo/reference.json --frames 0 1286
```

示例末帧仅适用于本次选区。正式版写好 `plan.json` 和 `adaptation.json` 后：

```sh
python director.py handoff jobs/demo
```

得到 `handoff.json`，含原帧与镜号、改编决定、输入摘要。交接输出不能替代原始输入，后面每次检查都会从头重算。先审剧本时可到这里停下。盲测应将纯观察稿与对话历史隔离，严禁把参考答案放进读片提示。

**已有剧本入口**　在 plan 里加 `"input":"script"`，start=0，end=目标帧数，写 `story.md` 和含 decisions 的 adaptation。允许没有 REA、observations、原片证据；保留要实现的观众体验、改写和验收问题。若要角色亲口收尾仍须指定 closing_line。后续装段相同。

### C　演出设计与资产

依次写 `story.md`、`performance.json`、`media.json` 和 `prompts/1.txt` 起的每条 H3 提示词。参考[样例](../examples/cloud-inn/)。导演先定每拍时间与出口，才决定要图、音频还是运动参考。图片和声音接入可使用宿主能力或人工提供，默认包没有代接生图账号。将已验证有权使用的文件放入 `assets/`，只用文件名。每个表演状态单独列，拒绝阶段别混进迎客照。

```sh
python director.py check jobs/demo
python director.py preflight jobs/demo 1
```

check 需要整个创作计划，但无需所有媒体已就位。它检查时长、窗口、编号、情绪、预算、候选和收尾。preflight 还会读取本单元真实媒体、装配 H3 请求并计算 approval，输出不含图片内容、Key 或任务 ID。任何媒体、计划或当前提示词有变都要重做预检。approval 是内容指纹，不能代替用户授权。

### D　独立执行端付费生成

只在用户授权本轮条数、累计秒数、规格和重抽策略后操作。v1 只支持零重抽。生产由密钥服务短时注入 `TOKENHUB_API_KEY`，不要写入代码、提示词、前端或命令历史。确认 TokenHub 账户、费率、模型名和接口仍可用。下面是**真实计费命令**，不要照抄运行。

```sh
python director.py submit jobs/demo 1 --approve "已授权且与刚才预检一致的指纹"
python director.py poll jobs/demo 1 --wait 900
```

每条先写独占的 `.state/N.json` 占位再 POST。超时、异常或没有任务号时视作未知，保留占位，先向平台核账。已有 ID 时仅重新 poll。首次下载须由运维核准服务返回的 HTTPS CDN 主机名并配置 `DIRECTOR_MEDIA_HOSTS`，多项用英文逗号隔开，只写主机名，禁止通配。未配置时会报告待核主机并停止下载，确认后重跑 poll。下载不转发鉴权头、不跟随跳转，最高 256 MiB。另配出站网络白名单。

poll 默认查一次，带 wait 时约每 15 秒查一次，网络调用自身也有超时。返回 running 等状态可继续轮询，接口退出 0 仍须检查业务状态。终态 failed 或 expired 要记录失败，禁止换目录绕过预算。successful 文件在 `takes/1.mp4`，业务状态值是 `succeeded`。提交后保留原始资产和输入不变。

### E　从上一条接下一条

```sh
python director.py inspect jobs/demo/takes/1.mp4 jobs/demo/review/1 --asr small
```

看实际接触点和出口，先静音后原声，按同一条原片记录偏差。如果下一镜需要实际出口，从 `review/1/exit.jpg` 或更准确的原帧取图。只在得到授权时从本人清晰对白取声线，截取前听一遍，剔除其他人、片名和强音效。不要直接把一整个多人场景当声线。将实际文件名写进下一条的绑定计划。已提交单元原绑定不得改名覆盖。

《穿云套房》的顺序是 1 → 2、3 → 4。第 2 条使用第 1 条尾帧和师叔声线，第 3 条只依赖第 1 条声线并共用灯图。第 4 条使用第 3 条吃面人、下铺实帧和管事声音，加第 1 条师叔声线。已锁定的 plan.dependencies 不可中途改。上段明显失败时先暂停受影响的下游，向用户报告，不自动补拍。

### F　字幕、合成与对照

按每条原片局部秒数写 `subtitles/N.json`。无字幕也要写空数组。不要把计划台词当成实际转写。可选 crop 只处理同一条内的局部取景，示例为原始第 3 条 F273–296。不同素材必须移除或重写该文件。

```sh
python director.py assemble jobs/demo
python director.py inspect jobs/demo/out/film.mp4 jobs/demo/review/final
python tools/compare.py jobs/demo
```

默认验收成功回执、请求指纹和原片哈希。若拿的是外部已生成素材、迁移的旧原片或本地模拟文件，显式用 `assemble jobs/demo --external`，交付记录会标 external。该模式只处理剪辑，不可用来核销站内付费任务。

输出 `out/film.mp4`、`out/edit.ass`、`out/delivery.json`。接近 −16 LUFS 的单条增益匹配上限为 ±8 dB，峰值限制和最终读数见交付记录。帧率与总帧数按计划，音频 48 kHz 双声道。跳转节奏用 `beats.json` 再手工核准，运行 compare 需要 source.mp4、成片和非空 beats。用浏览器打开 `compare.html`，点击一拍，两边分别从自己的时码播放。一起移动页面和视频；不要把含原片的页面直接发布给无权限用户。

## 常见故障

|现象|首先处理|
|---|---|
|找不到 rea-video|确认运行的是安装依赖的虚拟环境，PATH 包含其 Scripts 或 bin。|
|参考稿不同步|检查分析文件与观察是否同片同帧率，是否混用了裁片帧号。|
|missing cue 或 wrong picture|比对逐镜原文、短语大小写、破折号、图序和单行时间窗。|
|提示词通过但表演平|检查是否绑定了相反状态的图，关键台词是否切到说话者，声线与语气是否冲突。|
|unknown、FileExistsError|禁止删除回执和重发。在平台查是否已受理；有任务 ID 的仅恢复轮询。|
|媒体下载被拒|核对受信 CDN、网络出口及有效期，再 poll；不要公开签名链接。|
|字幕乱码或方框|确认字体可用、ASS 滤镜和 UTF-8。|
|合成失败|逐条核对音视频轨、时长、字幕区间、裁切尺寸和原媒体摘要。样例的裁切不适合其他原片。|
