# 变更记录

## 1.10.0（2026-12-28），多厂商决策路由、周更留存与洁净验收正式版

补充 `SKILL.md` 与 `README.md` 与 `bear-*` 研究技能家族的松耦合边界互指（零运行依赖）：无种子的单次新领域冷启动或查重交由 `bear-onboard` / `bear-scoop`（若已装），本技能专司基于已确认种子的跨周有状态追更与全池校准筛选，重点论文可下游交接 `bear-paper-evolve` 或 `bear-crosscheck`。完成第二宿主（Codex CLI `0.180.0`，`python3 -I`）在 AI 辅助无机材料发现与晶体结构生成方向（GNoME + MatterGen 双种子）上的 29 文件洁净运行包端到端验收：候选池 `248` 篇、`enrich` 补全摘要与原生英语确认、OpenRouter `liquid/d1.3-ultra`（实际回执 `liquid/d1.3-ultra-20261130`）全池筛选 `225` 篇（耗时 `30.644s`、`343,752` input tokens、实付 `$0.0144`、0 异常、0 暂缓）、`deliver --audit-claims` 核验 `11` 篇完整日期且 `0` 夸大标记、幂等 `register` 通过、7 项异常/兼容分支全部通过且 29 文件运行包哈希前后一致；同时如实记录非阻塞小摩擦（`fetch.py s2` 战报逐请求 `returned` 计数显示 `0`、S2 入选条目取数时间未在 `digest.md` 展开、`profile_snapshot.py create` 需配合 `update` 写入回看窗与检索配方、`claim-audit.json` 未保存独立用量与费用）。

基于跨三条异构研究线 150 篇分层参考集（已完成真人 PI 分层签收，冻结预标与签收金标结论一致）、23 篇既往独立锚点及双全池 591 篇实网评测与消融结论，在保持纯 Python 标准库零第三方依赖与既有 `paper-radar-jev-v2` / `bear-sift-screening-v2` 契约兼容的前提下升级决策路由：`jev_rank.py` 支持 `JEV_PROVIDER=typesafe|openrouter|liquid|gemini` BYOK 路由（对外推荐单 Key OpenRouter `liquid/d1.3-ultra` 与高精度备选 Google `gemini-decision-2`，支持 Liquid 直连 `d1-ultra` 并向后兼容 `TYPESAFE_API_KEY`，含跨路由旧 `.env` 裸 `jev-*` 模型串号拦截、边界安全快照前缀防漂移校验及 Gemini 缺省 `model` 的 `model_echoed=False` 透明标记）；修复缓存命中占用 `--limit` 请求配额的缺陷；按奥卡姆剃刀将 `sift.py screen` 默认 `--limit` 提升至 `300` 以消除词面 Top-40 硬截断对跨域与经典论文的漏杀，拒绝引入更慢且拉低精度的两级免费粗筛漏斗与默认 AB/BA 调用；`review.md` 新增各层高分速览防止跨域与经典被核心层压沉；`sift.py deliver` 新增可选 `--audit-claims` 轻量出口反夸大探针，输出建议性 `claim-audit.json` 与警示而不静默改写推荐理由。补齐 `profile_snapshot.py` 与 `check_repository.py` 的 `python3 -I` 隔离模式导入兼容并新增全 CLI 入口隔离回归测试；精简 GitHub Actions CI 矩阵为 Linux（3.12/3.14）与 macOS（`macos-15-intel`，3.14）并升级 Node 24 Actions 以消除托管 macOS 队列抢占取消。

完成重度用户周更留存四项闭环：`profile_snapshot.py update` 支持 `--lookback-days` 重叠回看窗、`--remove-seed`/`--remove-axis` 与本地不外发的 `search_recipes`（`--add-query`/`--add-author`）；`fetch.py pool archive` 保护多通道 `channels` 候选并支持 `--exclude-from` 优先清理已判排除项；`fetch.py enrich` 对新入池正式发表论文补查 Crossref `has-preprint`（记录 `relation_checked`）并与 `seen.json` 对碰，在 `review.md` 与 `status` 输出往期已读预印本正式发表提醒；`sift.py prerank` 补齐 2–6 字母大写及生信常见短缩写精确词匹配，`bibtex_record` 将会议论文正确映射为 `@inproceedings` 与 `booktitle`，历史反馈改为按日期全局排序，`sift.py status --root <根目录>` 支持多条研究线周一晨读一屏汇总。

## 1.9.0（2026-12-26），首个流程稳定版

### 发布前契约收口与跨期缓存备选修正

按三路独立产品与代码审查结论完成发布前契约收口：修复 `sift.py render` 将 DataCite 核验日期统一误标为 `Crossref 完整日期` 的问题，按 `metadata_verification` 实际注册源分别标注 `Crossref 完整日期`、`DataCite <dateType> 完整日期` 或 `核验未获完整日精度`，并在 DataCite 日期提取中确保 `Submitted`/`Published`/`Issued` 优先于元数据 `Created` 日期。

将 `sift.py screen --fresh` 与 `sift.py status` 从按历史 `candidate_id` 跳过升级为按当前远程输入指纹（画像 + 候选摘要 + 问题集 + 模型）核验本地有效缓存：当研究轴修改、摘要更新或往期返回存在契约异常时自动纳入重评；仅时间窗推进时将全部 `--limit` 配额用于待新评候选，并把往期有效缓存的高分未入选条目附入 `carryover_records` 呈现在 `review.md` 中供本期直接复核采用。`send-plan-*.json` 与 `sift.py status` 新增当前版本号、有效缓存命中数、计划新远程请求数及预估远程输入 token 对账，并在缺少 `TYPESAFE_API_KEY` 时输出明确的双路径合规引导。

对齐 Semantic Scholar 外发与语种冲突契约：`fetch.py enrich` 新增 `--no-s2` 可选开关以支持完全关闭向 Semantic Scholar `paper/batch` 发送公开 DOI，并在跨源出现非英语标记时保护既有非英语判断或撤销存在冲突的英文标签；在 `docs/PRIVACY.md`、`SKILL.md` 与 `docs/ACCEPTANCE.md` 同步外发范围与验收进展，在 `check_repository.py` 建立可读性友好的脚本规模自动检查，并新增旧研究线升级数据保留回归测试。

### 阶段 C 阅读体验、次周追更闭环与跨领域实测修复

重构 `digest.md` 为阅读者优先排版：首屏展示可选 `overview` 本期导读与阅读顺序、四层推荐理由、原文引句及 `[开放全文/PDF]` 直达链接，合并同一论文的重复命中通道计数并消除冗余标点，将通道战报、上游失败提示与筛选运行参数统一下沉至文末 `## 方法与审计记录`。增强 `review.md` 选文上下文，为每篇评估卡片补齐发表日期、刊物、文献类型、命中通道与施引种子，并在 `skipped` 与 `deferred` 列表中附带论文标题、年份与 DOI，便于核查缺额原因。

打通次周持续追更与反馈闭环：`fetch.py seen feedback` 支持 `--note` 记录赞踩原因，并在下一期 `review.md` 顶部自动生成只读 `## 历史反馈参考`；`profile_snapshot.py` 新增 `update` 子命令支持原地推进 `--recent-since`、增删种子与更新研究轴；`sift.py` 预排优先保障 `recent_since` 窗口内新作与经典回溯通道候选，`sift.py screen` 新增 `--fresh` 仅评估往期完整运行尚未覆盖的新候选；新增零网络调用的 `sift.py status`（别名 `doctor`）汇总配置、活跃候选与反馈状态。

根据计算机软件工程智能体方向洁净环境双期实测暴露的真实摩擦与三路异构模型同池双盲评审共识完成闭环改进：`fetch.py verify` 新增 DataCite 官方接口支持（直连核验 `10.48550/`、`10.5281/`、`10.17605/` 等预印本/制品 DOI，并对其他 Crossref `HTTP 404` 自动回退 DataCite），失败时明确指出具体候选 ID 与 DOI；`fetch.py` 任意子命令位置均支持 `-h`/`--help`；`fetch.py pool archive` 新增 `--dry-run` 归档预览；全部入口脚本补齐 `python3 -I` 隔离模式导入兼容；`sift.py validate` 要求早于 `recent_since` 的跨域条目显式填写 `screening_note` 说明跨期采用依据；`SKILL.md` 明确既有基准审计优先归入 `adjacent` 以保障 `core` 方法密度，并要求推荐理由的范围限定与发表时序严格锚定元数据及摘要字面证据。

### 阶段 B 单阶段载荷瘦身、稳健连接池与权威补全

经跨三条研究线 20 篇跨层样本实网对比验证后，将默认 Jev 问题集切换为单阶段 6 题 `paper-radar-jev-v2`：保留 `layer` 的全部 6 个选项（含 `canonical`），移除全仓未消费的 `analogy_status` 与 `transfer_boundary`，并从远程候选卡片中移除重复的 `abstract_sentences`（同步更新 `support_sentence` 指令指向选项分句，本地审计记录继续保留确定性切句），实测输入 token 降至 `0.7572×`、输出 token 降至 `0.7240×`。`jev_rank.py` 与 `screening.py` 完整保留 `questions_for_v1` 与 `REMOTE_CARD_FIELDS_V1` 校验分支，历史 `paper-radar-jev-v1` 筛选包无需重跑即可通过校验。

将 `JevClient` 传输层升级为基于 `queue.LifoQueue` 的线程安全 `http.client.HTTPSConnection` Keep-Alive 连接池（并发上限 `C<=4`，上下文与收尾 `try...finally` 显式关闭全部连接杜绝 SSL 套接字泄漏）：对闲置连接断开自动换新连接透明重发；遇 `HTTP 429/529/5xx` 严格遵守 `Retry-After` 退避并将活跃并发动态降级至串行 `C=1`；并发提交前通过线程安全配额门禁原子预留 `--limit` 请求额度（`sift.py screen` 默认保持 40，显式上限放宽至 1000）及可选 `--max-input-tokens` 预算。

新增显式子命令 `fetch.py enrich`：仅对缺摘要、缺原生英语标签的候选及预印本按需查询 Semantic Scholar `POST /graph/v1/paper/batch`（逐条严格核对返回的 `externalIds.DOI` 与请求 DOI 一致，拒绝盲目按序配对与冲突摘要）、Crossref `relation` 与生物医学条件下的 Europe PMC 退避查询。严格只接受上游原生英语标签（OpenAlex `en`、Europe PMC `eng`、Crossref `en`，任一源标明非英语即否决，不引入本地停用词猜测器）。自动识别官方 `is-preprint-of`、`has-preprint` 与 `published_doi` 双向写入候选 `version_links`，在 `review.md` 顶部聚合提示，并在 `sift.py validate` 拦截同一期同时选入同一作品的多个版本（将 `proceedings-article` 与 `journal-article` 同列正式发表）。

### 阶段 A 基础设施与契约修复

新增 `bear-sift-screening-v2` 与 `bear-sift-delivery-v2` 契约，解耦整池 `pool_hash` 对 `fetch.py verify` 核验时间戳和无关候选新增的误锁死，同时保留 `bear-sift-screening-v1`、`bear-sift-delivery-v1` 与 `paper-radar-delivery-v1` 的完整兼容校验。`validate_picks` 仍强制核查入选条目的远程输入指纹、完整答案契约、重算排序与摘要引句一致性，并在摘要与 `digest.md` 中透明报告筛选后新增的未评估候选数。Jev 8 题问题集（`paper-radar-jev-v1`）、默认 `review` 模式与默认 `--limit 40` 保持不变。

消除 `jev_rank.run_rank` 每篇重写整份运行文件的二次写放大，改为流式追加 `rank-run-*.jsonl` 并在收尾或中断时单次原子写出兼容的 `rank-run-*.json`（提供 `load_run_jsonl` 容错读取尾部截断并拒绝中间损坏）。同步消除 `screening.py` 循环内重复建索引、`sift.py` 重复读取上下文与校验，以及 `fetch._save_unlocked` 重复读 `seen.json` 与线性扫描去重。

补齐 `S2_API_KEY` 配置别名回退与失败通道战报闭环：`fetch.py --report` 在上游失败（exit 3）与可选通道跳过（exit 2）时仍写出规范战报，`sift.py render` 将失败通道显式渲染为上游失败而非零结果。新增 `profile_snapshot.py create --recent-since/--max-per-seed`、`fetch.py work` 多 ID 批量查询与 `--from-file` 外部发现列表导入、OpenAlex `per-page=200` 与 `refs`/`canon` 首跳 `select=id,referenced_works`、`sift.py screen` 自动落盘 `send-plan-*.json`，以及串联核验与渲染的 `sift.py deliver` 子命令。

### 真实阅读场景的指令修订

按维护者决定，用户配置 Jev 即启用研究任务内自动调用，取消首次、逐批和重试时的重复确认。将外发范围及费用说明前置到配置文档，明确本地 plan 是审计步骤，统一更新执行入口、使用说明与验收要求。宿主平台的独立权限检查仍生效。

同一真实场景已扩展至 334 篇候选，305 篇完成 Jev 评估，其中 295 篇新请求、10 篇缓存，29 篇因输入条件跳过，无预算暂缓或异常响应。原始记录与报告留在研究项目，公开开发状态记录验证边界及会议摘要、同研究多报告混排的待办。未执行独立盲评或跨 Agent 新用户验收。

移除新用户验收中默认十篇的小额测试建议，区分检索覆盖、服务请求预算与连通性检查。首批阅读清单明确交付知识报告，逐篇解释研究问题、设计、结果边界和文献联系，并写明实际执行者及来源阅读深度。报告与脚本生成的审计文件分别管理，修订解释文字保持原回执与已推状态。多癌种早筛的首批联调已执行，其候选规模与解读未达到用户要求；报告修订及后续扩展测试分别记录，不声称独立质量或跨 Agent 验收通过。本次未新增运行依赖。

## 1.9.0.dev1，首个公开开发版本

项目最终命名为 Bear Paper Pick，仓库、安装包和调用标识统一为 `bear-paper-pick`。保留已有 Git 历史与数据格式，作为独立 GitHub 项目持续开发。Jev 从可选影子判断进入默认 review 工作流；新增本期筛选记录、审阅材料、分歧采用说明以及交付中的 Jev 摘要依据。新增筛选与交付的输入一致性校验，保留旧研究数据与回执读取能力。

文档拆分为用户入口、Skill 执行、开发接手与新用户验收。加入 Apache License 2.0、贡献说明及离线 CI 配置。源码与 iCloud 研究项目通过显式路径协作，不迁移私人数据。该版本为开发预览，未执行跨 Agent 新用户验收。

2026 年 9 月 29 日，按维护者决定，将尚未发布版本的许可由 PolyForm Noncommercial 1.0.0 改为 Apache License 2.0，允许商用和闭源集成，同步许可证原文、Skill 元数据、贡献说明与开发交接。此次未修改运行逻辑。

明确源码开发、安装版本、研究数据与新用户验收的分工，补充 Codex 与其他 Agent 的接手方式、并行开发和升级约定。配置路径统一为 `BEAR_PAPER_PICK_ENV_FILE` 并保留旧 `BEAR_SIFT_ENV_FILE` 回退；预览、Jev 执行和取数共用路径解析，新增优先级与一致性回归。新研究线默认目录改为 `bear-paper-pick-data`，旧 schema、已推状态和缓存保持兼容。

## 来源版本 1.8.0

已完成取数、校验、渲染与已推登记的本地闭环，修复并发状态、身份去重、打包和 Jev 契约问题。历史实测范围与限制见 [开发状态](docs/DEVELOPMENT.md)。
