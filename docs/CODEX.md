# 给 Claude 的网站接入任务书

## 可以直接交给 Claude 的第一条任务

> 在现有网站后端接入 AI-Director，先阅读 README、AGENTS、docs/WORKFLOW.md、docs/FORMAT.md 和本文件。先做不调用付费生成的纵向切片。用户上传视频并选帧后，后台在每任务独立目录运行 analyze，Codex 分 read、adapt、direct 三次输出结构化文件，前端能看每个关键节拍的原片依据、选角、道具决定、镜头时间线、拟用条数和秒数。用 examples/cloud-inn 做固定验收。生成按钮服务端默认关闭。加入媒体适配、逐轮授权、幂等执行、原片审片和对照交付后，再用批准的测试账号灰度。不要把 CLI、密钥、模型返回的任意路径或 shell 暴露给浏览器。提交实现、迁移、测试、回滚方式和未覆盖风险。

## 责任分界

网页 → 业务 API → 持久化作业队列。一个项目可有多个不可变 revision。每一版固定源素材摘要、授权状态、导演代码提交和工单。重开浏览器从数据库恢复，不依赖某个对话仍在线。

|模块|负责|禁止|
|---|---|---|
|浏览器|上传、入出点、产品资料、剧本和资产确认、费用确认、对照播放器|持有服务密钥、拼 shell、以模型返回的 URL 直接下载|
|业务后端|鉴权、租户隔离、对象存储、队列、版本、预算账本、进度与审计|用模型的一句“已批准”代替用户授权|
|Codex 规划进程|读证据、改编、选角、逐镜表演、提示词和审片记录|读取 TokenHub 密钥、付费、决定财务状态|
|媒体工作进程|FFmpeg、REA、图像服务、ASR、局部粗模、受控素材导入|执行用户上传脚本或任意生成代码|
|付费工作进程|在受信目录中重验计划和资产，提交一次，轮询和归档|对不确定的 POST 自动重试、给浏览器转发签名链接|

`tools/codex_stage.py` 是可运行的 Python 进程适配示例。它本身不是租户安全边界。每次执行使用独立容器或虚拟机、只含一个 job 的干净 Git 副本、专属临时 HOME/CODEX_HOME、无无关插件与共享凭证、只读工具与代码挂载、受限 CPU/内存/时间/磁盘。只有指定任务目录可写，付费回执与凭证在另一进程。CLI 工作区沙箱不能替代这些隔离。不要把工作区里的任意用户目录直接传入。

## 1　先跑一个阶段

固定经过验收的 CLI 版本，记录 `codex --version` 与 `codex exec --help`。本轮本机参数核验版本为 0.174.0-alpha.17。依 [OpenAI 非交互模式](https://developers.openai.com/codex/noninteractive/) 和 [CLI 参数](https://developers.openai.com/codex/cli/reference/) 核对部署版本。使用服务环境获准的模型认证，先验证可用模型、图像输入、运行环境及费用归属。不要复制个人桌面的登录态。

```sh
python tools/codex_stage.py demo read
# 以下命令实际调用 Codex，可能产生模型费用，先配置独立运行环境
python tools/codex_stage.py demo read --run
```

第一条只输出 argv 和 stdin。第二条要求 `jobs/demo/brief.json` 和阶段输入存在。等价调用形态如下，程序应像示例一样传参数数组并通过 stdin 提供指令。命令中的路径由服务端确定。

```sh
codex exec --ephemeral --json -C . -s workspace-write --output-schema schemas/stage-result.json -o jobs/demo/result-read.json -
```

`--json` 是进程事件流。`-o` 指定最后一条结构化回复的位置，`--output-schema` 约束该回复。两者都不能替代磁盘文件的业务验证。适配器将原始事件写进私有日志。网站若需实时进度，应逐行读取并只投递允许的事件和计数，忽略未知字段，绝不把原始模型事件、命令、文件内容和可能的凭证直接送给前端。为 stdout、stderr 分别设置读取上限与超时。取消时终止整个作业进程组并保留状态。

**不能假设 CLI 自带桌面生图和视频工具。** 给读片工位提供原帧图、镜头索引和转写，必要时按已验证版本用 `-i` 传筛选过的图。大视频不要塞进提示词。图片生成、素材授权核对、H3 和对象存储由宿主适配。用户要求盲测时工位不要挂载历史案例或带答案的素材路径。

## 2　阶段输入与产物

|阶段|挂载或预生成|必须验证后才能放行|
|---|---|---|
|read|匿名原片、原始范围、REA、关键图或转写|observations.json，运行 prepare_reference.py 纯观察模式，校验镜号|
|adapt|产品事实、观察、允许保留项、时长|plan.json、adaptation.json、story.md，后端执行 handoff|
|direct|编剧交接、正式剧本、可用资产目录|performance.json、media.json、prompts、assets-needed.md，执行 check|
|素材准备|参考图、声音、白模与实帧，由宿主导入|按单元 preflight，缺依赖就等上游，审图后才能真的提交|
|review|只读真实返回、原声、帧检、转写、任务单|逐条 review.md 与字幕，最后 beats.json，复核后 assemble|

无原片剧本跳过 read。单条计划应先完成全片再解锁付费。单元 2 和 3 可以并发的前提是它们需要的同一出口已经验收。第 4 条若要用第 3 条的实际演员，禁止提前提交。

阶段回复的 [JSON Schema](../schemas/stage-result.json) 仅描述一次 Agent 交接，示例：

```json
{"stage":"direct","status":"needs_input","summary":"缺少女管事冷脸图","artifacts":["performance.json","assets-needed.md"],"issues":["迎客表情与逐客状态冲突"],"next_action":"等待独立图片服务生成参考"}
```

服务端验 schema、stage、路径、文件类型、大小、摘要、最低产物清单和业务检查器。模型返回的 ready 只是阶段意见。工位写出的文件进入隔离暂存区，再由后端复制允许的普通文件到受信版本。拒绝符号链接、硬链接、重解析点、路径穿越、超长文本和隐藏目录。不要执行模型编写的脚本。对照 HTML 模板只用后端可信版本，在隔离来源下提供视频访问。

## 3　建议网站 API（本仓库没有启动 HTTP 服务）

- `POST /director/jobs` 接收已有资产 ID、帧区间、产品资料和语言，返回 jobId、revision、status。浏览器不传本地路径。
- `POST /director/jobs/{id}/stages/{stage}` 仅允许固定枚举。每个阶段绑定 revision 和幂等键，返回 202 与 runId。
- `GET /director/jobs/{id}` 返回状态、公开诊断、待确认内容、目标帧数、生成用量及用户有权看到的资产 ID。用 SSE 或 WebSocket 推送已净化的进度。
- `POST /director/jobs/{id}/approvals` 由有权限的用户确认 revision、计划摘要、模型、分辨率、条数、总秒数、可选金额上限、重抽政策和有效期。前端清楚显示每项及剩余额度。金额上限由业务端按采购合同核算，示例 Python 工具只核秒数。
- `POST /director/jobs/{id}/units/{n}/submit` 校验授权、依赖、实际预检摘要和剩余预算，原子预占后排队。`GET /director/jobs/{id}/units/{n}` 查询进度。确认和提交分别记审计。
- `POST /director/jobs/{id}/assemble` 只允许已批准、回执齐全且评审通过的版本。外部导入需单独权限，不能让前端自由传 `--external`。
- `POST /director/jobs/{id}/cancel` 停止未开始的工作，查清在途计费，取消不等于退款。

## 4　状态、幂等与恢复

`created → analyzed → adapted → directed → awaiting_assets → awaiting_approval → rendering → reviewing → assembled → delivered`。任何阶段可进入 needs_input、failed 或 cancelled。单个计费槽有 reserved、submitted、running、succeeded、failed、unknown。unknown 不允许自动回到 reserved。

推荐至少保存 projects、revisions、stage_runs、assets、approvals、generation_slots、reviews 七类记录。generation_slots 在租户、授权轮次、单元号上有唯一约束。每一条还存 approval ID、payload 哈希、引用资产哈希、供应商任务 ID、用量、状态、上游依赖、首次提交和最后核对时间。版本变化必须重新检查，不得靠复制 job 绕开同轮预算。

```text
事务内锁定授权记录
  确认用户、版本、期限、计划、当前单元摘要与上游验收
  已有槽则返回原记录
  已预占条数和秒数加本次不能超限
  插入唯一槽并扣减可用预算，写 outbox
提交事务
受信执行器独占领取槽，将发送意图持久化，再 POST 一次
  有任务号 → 只调 GET 直至终态
  断连、进程崩溃或响应不确定 → unknown，转人工对账
  成功 → 下载、校验、入库、留取出口，随后解锁依赖
```

本地 `.state` 独占文件只保护同一文件系统里的槽位，不能替代分布式账本。指纹不是签名。必须由受信后端判权，从冻结副本重新计算后传给 submit。重试 GET 使用有界退避，拒绝不安全重定向和内网地址，CDN 与 TokenHub 仅允许受控出口。下载大小、媒体时长、解码资源与输出格式都要限额。原始素材、声纹、日志和供应商 URL 按最短必要期限保留，支持用户删除。

## 5　上线验收和回滚

1. 运行离线样例和 17 项测试。伪造一个错图、一个漏掉开阵的末句、一个多一帧的选区，确认被拒绝。
2. 用假供应商模拟重复点击、并发消费者、POST 成功后连接断开、轮询超时、进程重启、下载中断和过期 URL。保证同一槽永不二次 POST。
3. 运行仅含测试资产的 Codex 阶段。验证实际看见关键帧，模型输出无法读其他租户、无法请求计费、无法把路径或 HTML 注入浏览器。验证取消、幂等、资源限制、费用展示和用户复核流程。
4. 接入图像与音频服务后，核对资产版本、声线许可和预算。再做一轮有明确授权的小额试拍。没有执行真实线上试拍前不能标为生产验证完成。
5. 发布时固定代码、依赖和提示词版本。先关闭生成开关，逐步开放。回滚只禁用新提交，保留历史产物和对账、轮询路径，不能清空槽位。
