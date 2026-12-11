# 任务目录与数据契约 v1

从仓库根目录执行。所有 JSON、Markdown、提示词均使用 UTF-8。任务目录当作可信执行端创建的本地目录，持久化版本。客户只能上传允许的媒体，不能指定运行目录、路径、模型端点或执行脚本。

```text
jobs/<job-id>/
  brief.json              产品、选区、约束、已知事实
  source.mp4              用户视频，剧本入口可无
  rea/ breakdown.json     分析全量结果与镜头索引
  observations.json       读片事实
  plan.json               本轮规格、预算上限、单元帧数和依赖
  adaptation.json         改编决策和末句
  handoff.json            命令生成的编剧交接
  story.md                剧本、时间线、选角
  performance.json        状态、触发、画面证据
  media.json              各单元有序文件名
  prompts/N.txt           实际 H3 文本，从 1 开始
  assets/                 已确认的图像、音频、运动视频
  .state/                 私有占位、任务 ID、请求摘要及状态
  takes/N.mp4             单次返回的原片
  review/N/               单条证据
  subtitles/N.json        原片局部时间字幕
  crop.json               可选局部裁切
  beats.json              可选双片定位点
  out/                    交付与技术报告
```

直接对照[完整样例](../examples/cloud-inn/)，下面只展开容易误用的字段。

## 时间与额度

```json
{
  "version": 1, "input": "video", "product": "一盏镇山河", "title": "穿云套房",
  "fps": 24, "start": 0, "end": 1286, "model": "minimax-video-h3",
  "resolution": "768P", "ratio": "9:16", "seconds": [14,12,15,13],
  "frames": [332,285,358,311], "dependencies": [[],[1],[1],[1,3]],
  "max_units": 4, "max_seconds": 54, "rerolls": 0, "ending": "spoken"
}
```

- `seconds` 是发给模型的整数秒。`frames` 是交付时间槽。两者可有差异，所有 frames 之和必须等于 end − start。返回的真实秒数还会有偏差。合成根据实际文件分别调速，超过 0.5 至 2 倍范围即中止。
- `dependencies` 与单元一一对应，只允许引用更早编号。并发与否由依赖决定。`max_units/max_seconds` 是上限，不能替代用户签字或服务端强制预算。`ending=action` 时不提供 closing_line，仍须人工验收动作。
- `input` 默认 video。script 从第零帧起，用 story.md 和 adaptation.json，跳过 REA 与观察稿。不会伪造来源镜号。

## 读片到创意

`breakdown.json` 最小结构为 `source.fps` 和 `shots[]`。镜头须有 id、start_frame、end_frame。每个证据帧只能落在一个镜头。`observations.json` 包含 schema_version=1、selection、overview 以及下列数组。所有 id 跨组唯一，证据帧是原文件帧号。

|数组|字段|
|---|---|
|characters|id、observable、performance、function、evidence_frames|
|motifs|id、observable、candidate_name（未知填 null）、identity_basis、popularity_status、function、evidence_frames|
|key_beats|id、trigger、observable、viewer_effect、evidence_frames，至少两帧严格递增|

`selection` 的字段是 fps、start_frame、end_frame_exclusive。没有可靠梗或关键拍时用空数组，切勿用虚构证据填满。`adaptation.decisions[]` 的 source_ids 只引用已知 id，包含 preserve、translation、acceptance。每一个 key_beat 都必须覆盖。剧本入口的 decisions 只要求后三项。

`visual_choices[]` 对每个 motif_id 做一次选择，写 mode、preserve、chosen、payoff。invention 还需至少三个不重复候选 candidates，其中之一精确等于 chosen。其余模式见[工作法](WORKFLOW.md)。自动检查只能排除字面重复，创意是否有实质差别要人看。`closing_line` 用完整压轴对白，程序检查末段所有 d 标签的末尾，忽略标点与语言标签。

## 镜头与参考

```json
{
  "shots": [
    {"unit": 1, "window": "0–1.45", "actor": "师叔", "entry": "路过", "exit": "硬撑",
     "trigger": "铜钟坠向狗", "cue": "knees buckle", "image": "托钟.jpg"}
  ],
  "exclude": {"1": ["青莲.jpg", "淋汤.jpg"]}
}
```

数组按单元和镜头时间排列，允许同一时间窗有多个演员。相同 actor 的上次 exit 必须与下次 entry 一致。变化必须有 trigger。关键镜头在英文原文中逐字包含 cue 与对应的 `<Picture N>`。每段至少一个表演核对项。exclude 为本单元禁止使用的资产文件名，无法识别改名后的错图，需审图。

`media.json` 是数组的数组，顺序对应单元。`["托钟.jpg","贴耳.jpg","托住.mp4"]` 分别编号 Picture 1、Picture 2、Video 1。参考都放在 assets 根目录，禁止子目录、绝对路径、同名重复和软链接。v1 只支持 JPG、PNG、MP4、WAV。最多 9 张图、3 段音频、3 段视频，合计最多 12 个。图边长 256–5760、宽高比 0.4–2.5。音视频每个 2–15 秒，每类总计至多 15 秒。单图小于 30 MiB，其他小于 15 MiB，原始合计小于 48 MiB，请求小于 64 MiB。以上为本适配器的保守检查范围，服务端仍可能拒绝。

每份提示词用下列六个字段，独立成行。时间以单条本地时间从 0 连续写到请求秒数，使用 `–` 或 `-`，与表演计划完全一致。每个时间窗的叙述写在同一行。下面为单独一段的语法示意，完整四段见[实际提示词](../examples/cloud-inn/prompts/1.txt)。

```text
subject_definitions:
<Picture 1> the actor and his costume.
summary:
Four-second vertical live-action challenge.
retention_analysis:
Same face and red ribbon. His voice is live.
detailed_description:
[0–4] Tight frontal tracking on <Picture 1>. He clenches his jaw, then shouts <d>[Mandarin] 一盏镇山河，开阵！</d> Hold until the last word.
overall_soundscape:
Clear spoken Mandarin, wind behind him.
non_diegetic_music:
None.
```

## 交付

- `subtitles/1.json` 例 `[[0.1,1.4,"仙尊！","Talk"],[1.5,3.9,"开阵！","Hook"]]`。首尾是该条未调速原片的局部秒数。时间递增，禁止 ASS 控制字符。最终字幕跟随各单元调速与偏移。
- `crop.json` 例 `{"3":[273,297,222,610,416,728]}`。键为 1 起的单元，值依次是原片起帧、排他止帧、左上角 x、y、宽、高。裁切矩形为偶数，比例须与该单元一致。每单元当前支持一段。crop 不改变时间线。
- `beats.json` 每行 `["开门看房","看清两层床",28.58,35.38,28.35,34.76]`。后四个值为原片起止秒、成片起止秒，按播放文件各自的绝对时间填写。
- `delivery.json` 记录 origin、帧率、帧数、实际秒数、响度、真峰值、输出哈希和逐条来源。`verified_h3` 证明收据、输入和原片摘要一致，不能证明导演通过。`external` 表示缺少本工具的完整回执链。
