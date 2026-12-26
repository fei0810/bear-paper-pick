# Jev 摘要筛选策略

Jev 是主工作流的默认语义筛选引擎。候选公开字段与英文摘要，加上正负画像轴和逻辑形组成远程输入。调用约定统一见 [隐私与配置](../docs/PRIVACY.md)：用户配置后，在研究任务内直接调用，不重复征求确认。`sift.py screen` 在发起网络请求前自动写出同排序与预算下的完整 `send-plan-*.json` 审计文件；需要零网络离线核对时可单独运行 `--plan-only`。真实 .env 和本地数据不进入发布包。

仅显式标记 `abstract_language=en`、有题名、ID 和限长摘要的候选可发送；标记来自数据源，不能为了补齐数量而猜测。S2 当前缺少语言字段，因此通常会跳过，而非因为来源名称被禁止。preflight 同时剔除种子、已推和同批重复项。摘要超过 24000 字符或切句超过 254 条会跳过，确保有限选项接口可接受。

问题集继续保持单阶段 6 题 `paper-radar-jev-v2`（保留 `layer` 的全部 6 个选项含 `canonical`，`screening.py` 继续兼容历史 `paper-radar-jev-v1` 筛选包）。除 TypeSafe 直连（`jev-1.13.0`/`jev-1.14.0`）外，同一纯标准库适配器支持 `JEV_PROVIDER=openrouter`（推荐 `liquid/d1.3-ultra`）、`liquid`（`d1-ultra`）与 `gemini`（`gemini-decision-2`）：非 TypeSafe 端仅在传输层拍平 `negative_conflict.instructions` 字典（Gemini 省略 `noul.criteria` 并对缺省响应 `model` 显式标记 `model_echoed=False`），本地缓存与指纹契约不变；响应模型通过边界安全前缀匹配兼容 OpenRouter 日期快照回显并拦截模型漂移。每项题型、选择、取值、概率键、有限数值、概率合计和响应模型都校验；缓存命中不再占用 `--limit` 请求配额。

跨三线 150 篇分层盲标参考集（已完成真人 PI 分层签收）与双全池 591 篇实测显示：`liquid/d1.3-ultra` 与 `gemini-decision-2` 均显著优于 `jev-1.13.0`/`1.14.0` 与词面 `prerank` Top-40 硬截断，而两级免费粗筛漏斗更慢且拉低排序质量，故主线采用单模型宽池直扫（默认 `--limit 300`）并在 `review.md` 顶部提供“各层高分速览”防止跨域与经典被核心层压沉。`sift.py deliver --audit-claims` 可选触发轻量 `no_unsupported_claim` 出口探针，以建议性 `claim-audit.json` 警示越出摘要字面范围的推荐理由，不静默改动正文。`evidence_readiness` 题在 450 次评估中 0 次命中 `needs_full_text`，暂保留以兼容 `v2` 缓存，留待未来大版本清理。

主流程 sift.py screen 固定 review。独立实验的 shadow 保存输入顺序；review 按可用层概率与 fit 构成的启发式排序。排序前仅将已通过舍入检查的层概率归一化，原始答案不变。此分数不是经用户校准的偏好概率、科学质量或推荐成功率。confidence 只描述返回分布，默认不设拦截阈值。经典标签须另有引用或历史证据，跨域标签须另写同构与迁移边界；两者都标记为需独立复核。

每条完成请求立即由单写入锁追加到当次运行的 `rank-run-*.jsonl` 日志，运行结束或中断时单次原子写出兼容的 `rank-run-*.json`（中断记 `failed_partial` 与当前失败候选 ID）。完成的运行文件不覆盖重用；缓存绑定候选、画像、问题及固定模型。缓存损坏可重新请求，输入文件损坏须报告。传输默认通过线程安全的 `LifoQueue` `HTTPSConnection` 池复用 Keep-Alive 连接（并发上限 `C<=4`，收尾显式关闭连接），对闲置连接断开自动换新连接重发，遇 `HTTP 429/529/5xx` 严格按 `Retry-After` 指数退避并将活跃并发降级至 `C=1`；并发分发前原子预留 `--limit` 请求配额（及可选 `--max-input-tokens` 预算上限）。Jev 不直接改写候选池或已推状态。screen 将其结果绑定到本期选题和 digest：分层差异、异常回答与未评估采用需要 screening_note，原始判断和采用说明一起进入交付。

当前数据只建立工程可用性与小样本行为诊断。未完成用户盲标、跨线留出评测、漏推评估和人工时间测量，因此不作性能提升声明。对照试验应冻结相同候选与画像，在看到结果前记录比较规则；缓存命中只能证明重放一致，模型稳定性必须另做独立请求。

TypeSafe 官方文档说明请求不用于训练，零数据留存取决于企业方案；不要把公开摘要边界误写成“没有任何研究信息外发”。条款以服务方当前文档为准。[模型说明](https://docs.typesafe.ai/models) [API 契约](https://docs.typesafe.ai/api) [Score 定义](https://docs.typesafe.ai/primitives/score)

`screening.json`（现行格式 `bear-sift-screening-v2`，兼容旧 `bear-sift-screening-v1`）含本地画像与逐条审计记录。画像或入选候选的远程输入字段（如题名、摘要、跨年年份）修改后须重新 screen，相同远程输入可命中缓存；仅追加核验时间戳、同年日期或池内新增未评估候选不会失效已评估入选条目的绑定。基础模式通过显式参数生成同格式记录，并写明原因，不声称使用了 Jev。
