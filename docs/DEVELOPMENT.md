# 当前开发状态

更新时间：2026 年 12 月 28 日。版本：1.10.0。状态：正式版 `1.10.0` 已完成多厂商决策模型横向评测与第一性原理环节消融、三线 150 篇参考集真人 PI 分层签收、纯标准库多路由 BYOK 适配器（对外主推单密钥 OpenRouter `liquid/d1.3-ultra`，高精度备选 `gemini-decision-2`，向后兼容 `TYPESAFE_API_KEY` 并拦截旧配置裸 `jev-*` 模型跨路由串号）、缓存不占配额修复、可选出口反夸大探针、周更留存四项能力、`bear-*` 家族松耦合互指文案、本机多癌种早筛日常线 `2026-Q4` 首期闭环，以及 Codex CLI（`0.180.0`，AI 辅助无机材料发现）29 文件洁净运行包端到端验收与 7 项异常/兼容分支复核；Windows 平台、原生 Anthropic 模型驱动的 Claude Code 会话与多周连续日常追更留存统计仍待后续记录。本文件是 Claude Code 和其他 Agent 接手的当前入口。

## 已确认决定

最终名称确认为 **Bear Paper Pick**。展示名用于文档与自然语言，仓库、安装目录和 Skill 标识统一为 `bear-paper-pick`，显式调用为 `$bear-paper-pick`。GitHub 仓库为 [fei0810/bear-paper-pick](https://github.com/fei0810/bear-paper-pick)。此前名称讨论已结束。

Jev 是核心卖点，主流程使用 review；shadow 保留为比较工具。最终选择允许研究者判断，但分层变更、异常结果与未经评估的采用须保留说明。基础模式是显式后备路径，不静默冒充 Jev 成果。

用户主动配置 Jev 后，在研究任务内直接调用，首次使用、分批、重试和后续更新均不重复确认。配置说明提前告知外发字段、研究画像与服务费用；plan 用于本地输入检查，不作为批准步骤。该决定于 2026 年 9 月 29 日由维护者明确，完整边界统一维护在 [隐私与配置](PRIVACY.md)。

源码独立维护，iCloud 研究项目保存画像、种子、候选、已推状态、密钥和原始运行证据。按维护者授权，继公开首个开发预览版 `1.9.0.dev1` 并完成跨领域洁净运行包双期实测与契约收口后，现已发布 `1.9.0` 流程稳定版。更多宿主与真人长期留存验证按 [ACCEPTANCE.md](ACCEPTANCE.md) 持续记录。

许可采用 Apache License 2.0（`Apache-2.0`）。2026 年 9 月 29 日的维护者决定取代此前讨论的非商业和强制开源方案：允许商用、修改、再分发及闭源集成，不要求使用者公开自己的项目或修改源码。再分发须按许可证附带原文、保留相关声明并标注修改；第三方内容与服务按各自条款处理。不得自行追加非商业或必须开源的限制。

## 开发、使用与验收的分工

本仓库是 Skill 的唯一持续开发入口，维护指令、脚本、测试、公共文档与版本。开发和离线检查不需要维护者的 iCloud 项目。研究项目是使用者，保存种子、画像、候选、反馈、已推状态和阅读成果；可以有多个研究项目使用同一个 Skill。

安装目录保存某个版本的运行包，不作为第二个源码仓库。开发时可让 Agent 直接读取本仓库 SKILL.md，在独立数据目录验证；日常使用建议安装已验收的固定版本。源码提交不会自动更新已经复制安装的 Skill，需要显式升级并记录版本或提交 ID。升级更换工具文件，保留研究线数据；格式发生变化时按迁移说明执行。

运行时的连接只有明确的配置和数据接口：通过环境变量或配置文件提供服务设置，通过研究线路径提供输入和输出。个人路径记录在被 Git 忽略的 `.local-workspace.md`，不是代码依赖。当前私人配置仍在维护者的历史项目目录；后续更换位置只需更新本机配置路径。真实 Jev 运行还需要可用服务和合法 key，不能把离线可开发等同于离线可完成推荐。

新用户验收使用固定提交或运行包、独立配置和干净数据目录，按 [ACCEPTANCE.md](ACCEPTANCE.md)执行。它是单独的验收任务，不需要复制出另一个长期维护的产品仓库。原始记录可留在验收者的研究项目，公开仓库只收录脱敏且有权再分发的复现和结论。

## 推荐开发方式

在 Codex 中将本仓库作为独立本地项目打开；Claude Code 和其他 Agent 也从同一仓库入口接手。项目按产品划分，会话按具体任务划分。建议按需建立功能开发、问题修复、新用户验收、发布准备等会话，每个会话给出明确完成条件，结束时将决定、验证范围与待办更新回本文件和 CHANGELOG。此处是组织建议，不代表已经创建这些会话。

单人或不同 Agent 轮流工作时，复用一个本地仓库，每次开始先检查当前分支、提交和未提交改动，结束时保存可审阅提交。需要并行修改时，为各项工作使用独立分支和 worktree；每个 worktree 使用独立测试数据目录，避免代码已隔离却共同改写同一个研究状态。

研究项目中发现问题时，先记录使用的版本、输入、预期行为与实际结果，再把最小脱敏复现交回本仓库修复。改动通过相关检查后，用修复版本在原场景复测；日常研究切换到已验证版本。开发结论以仓库文件和 Git 为准，历史聊天是来源参考；切换 Agent 无须复制全部聊天或另建一套项目规范。

可给接手 Agent 的开场说明：

> 继续开发这个 Skill。先读 AGENTS.md、docs/DEVELOPMENT.md 和当前 Git 状态，复述本次任务及验收条件，再完成指定修改。Jev 保持主流程核心能力，沿用 Apache License 2.0；个人数据留在仓库外。按改动影响验证，更新当前状态与待办。远程发布和新用户验收遵循用户当次明确的任务范围。

## 已实现的主流程

`fetch.py` 取数、按需权威补全（`enrich`）和核验元数据（`verify`）：支持多 ID 与 `--from-file` 批量核对公开书目、OpenAlex `per-page=200`、首跳 `select=id,referenced_works` 以及 `S2_API_KEY` 别名回退，并在上游失败或跳过时写出 `status="failed"` / `"skipped"` 战报。`fetch.py verify` 同时支持 Crossref 与 DataCite（含 arXiv `10.48550/`、Zenodo `10.5281/` 及其他 Crossref 返回 `HTTP 404` 的 DataCite 注册论文，优先提取 `Submitted`/`Published`/`Issued` 而非元数据 `Created` 日期），`digest.md` 按实际核验源准确标注 `Crossref 完整日期`、`DataCite <dateType> 完整日期` 或 `核验未获完整日精度`。`fetch.py enrich` 对缺摘要、缺原生英语标签的候选、预印本及尚未核查关系的新正式论文按需请求 Semantic Scholar `paper/batch`（逐条核对返回的 `externalIds.DOI` 防止错配，传 `--no-s2` 可禁用向 S2 发送公开 DOI）、Crossref `relation`（含 `has-preprint`，记录 `relation_checked` 避免重复请求）与生物医学条件下的 Europe PMC 退避查询；任一上游标明非英语即否决并在出现跨源语种冲突时撤销英文标记；自动识别关联往期 `seen.json` 已读预印本的新正式发表论文。`bibtex_record` 将计算机会议论文 `proceedings-article`/`conference-paper` 渲染为 `@inproceedings` 与 `booktitle`。`fetch.py seen feedback` 支持附加 `--note` 记录用户赞踩原因，`pool archive` 支持 `--dry-run` 预览、`--exclude-from` 优先清理已判 `exclude` 候选并保护多通道 `channels` 与未评估候选。`profile_snapshot.py` 支持 `create` 与 `update` 子命令，可在次周追更时原地推进 `--recent-since`、配置重叠回看天数 `--lookback-days`、增删种子或研究轴（`--remove-seed`/`--remove-axis`）以及持久化不外发的本地 `search_recipes`（`--add-query`/`--add-author`）。

`sift.py status`（别名 `doctor`）零网络调用输出当前版本号、配置状态（缺 Key 时给出两条合规引导）、建议重叠抓数 `--since`、已读预印本转正刊数、候选池规模、当前画像有效缓存数与待新评候选预估输入 token，并支持 `--root <数据根目录>` 一屏汇总多条研究线。`sift.py screen` 在运行前自动写出 `send-plan-*.json`（缓存命中不占用 `--limit` 配额，精确区分本地有效缓存命中、计划新发起的远程请求数、预算暂缓项与预估远程输入 token），预排（`prerank`）同时匹配四字母以上实词与 2–6 字母大写/生信常见缩写（如 `DFT`、`MOF`、`XRD`、`ACI`、`RL`、`ctDNA`），优先保障 `recent_since` 窗口内新作与经典回溯通道候选；开启 `--fresh` 时按当前远程输入指纹（含当前画像、候选摘要、问题集与模型）判定缓存有效性——画像或摘要变化及上次异常响应均自动重评，仅时间窗推进时将全部 `--limit` 配额用于待新评候选，并把往期有效缓存高分备选附入 `carryover_records` 供本期一并审阅与校验采用。候选通过基于 `queue.LifoQueue` 的线程安全 `HTTPSConnection` 池受控并发请求决策模型（单阶段 6 题 `paper-radar-jev-v2`，支持 `JEV_PROVIDER=typesafe|openrouter|liquid|gemini` 纯标准库 BYOK 路由，默认 `typesafe` 兼容，单 Key OpenRouter 默认 `liquid/d1.3-ultra`，Gemini 默认 `gemini-decision-2`；带边界安全快照防漂移校验，`C<=4`，闲置断连重发，遇 `HTTP 429/529/5xx` 遵守 `Retry-After` 退避并动态降级至 `C=1`，收尾显式关闭连接），并发分发前仅对未命中本地缓存的候选原子预留 `--limit` 请求配额（默认 300 以覆盖常规完整候选池、消除词面 Top-40 硬截断漏文，上限 1000）及可选 `--max-input-tokens` 预算；运行期流式追加 `rank-run-*.jsonl`，收尾单次原子写出 `rank-run-*.json`。筛选结果生成 `screening.json`（`bear-sift-screening-v2`）和 `review.md`（呈现按日期全局排序的历史赞踩反馈参考、往期已读预印本正式发表提醒、防跨域与经典被压沉的各层高分速览、官方版本血统提示、每篇书目体裁来源、往期有效缓存备选，以及带标题与 DOI 的 `skipped` 和 `deferred` 清单）。`sift.py deliver` 可选附加 `--audit-claims` 调用轻量出口反夸大探针写出建议性 `claim-audit.json` 与提示。每个研究线目录复用缓存，预算之外的候选明确列为 deferred。

`screening.py` 校验本期画像、候选远程输入指纹、typed answers、引句一致性与排序记录，要求选题中的分歧说明；新格式按入选条目校验，避免 `verify` 写入核验元数据或池内新增未评估候选触发整池重筛，同时保留旧 `bear-sift-screening-v1` 与 `paper-radar-jev-v1` 问题集兼容校验路径。`sift.py validate/render/deliver/register` 使用同一筛选记录；`validate` 阻止同一期同时选入同一作品的多个版本（将计算机正式会议论文 `proceedings-article` 与期刊论文 `journal-article` 同列正式发表），并要求早于 `recent_since` 的跨域回溯条目显式填写 `screening_note`；`deliver` 串联入选条目核验、校验与阅读优先排版的 `digest.md` 渲染（首屏展示可选 `overview` 本期导读、四层推荐与 `[开放全文/PDF]` 直达链接，合并重复通道计数，将通道战报与审计摘要下沉至文末附录，并显式标注上游失败通道与筛选后新增未评估候选），回执 `bear-sift-delivery-v2` 绑定入选书目快照并兼容旧 `bear-sift-delivery-v1` 与 `paper-radar-delivery-v1`。全部入口脚本均兼容 `python3 -I` 隔离运行模式。这是一致性和可追溯性检查，不是 API 来源的密码学证明或科学结论验证。

网络失败保存已完成请求和失败记录，主工作流不自动降级。修复后在新的输出目录重跑，相同输入复用缓存；若用户选择基础模式，记录原因。

## 数据与迁移

来源为 Paper Radar 1.8.0 本地交付版本，原目录和历史证据保留在维护者研究项目中。当前脚本入口由 `radar.py` 改为 `sift.py`；新交付要求提供 `--screening`。以前的已推状态、候选池和画像无需迁移，既有数据目录可保留旧名字。

`paper-radar-profile-v1`、`paper-radar-fetch-run-v1` 及 `paper-radar-jev-rank-run-v3` 审计 schema 保持不变。默认问题集升级为单阶段 6 题 `paper-radar-jev-v2`，同时保留 `questions_for_v1` 与 `REMOTE_CARD_FIELDS_V1` 分支，使历史 `paper-radar-jev-v1` 筛选包继续无损通过校验。已有筛选包 `bear-sift-screening-v1` 和交付 `bear-sift-delivery-v1` 继续沿用；register 仍可读旧 `paper-radar-delivery-v1` 回执。名称统一只改变展示、Skill 标识、安装包根目录和新线默认位置，不重写历史格式标识。`sift.py` 继续作为脚本入口，不新建第二个顶层总控 CLI。

配置入口统一为 `BEAR_PAPER_PICK_ENV_FILE`，旧 `BEAR_SIFT_ENV_FILE` 保留为回退。配置文件路径的顺序为显式 `--env-file`、新环境变量、旧环境变量、安装目录 `.env`；配置字段以进程环境变量优先。取数、外发预览和 Jev 执行复用同一解析函数。已有研究线保留原路径，新线默认目录为 `bear-paper-pick-data`。

初始版本从审阅版显式文件清单导入源码。包含摘要原文的旧 public_benchmark 不复制到公开仓库；原证据留在 iCloud。新用户验收应现场按公开 DOI 取数，若要提交完整第三方文本须先确认再分发许可。

## 验证记录

2026 年 9 月 29 日，最终命名版本在 macOS 的 Python 3.12.14 与 3.14.7 均通过 59 项离线回归，覆盖新旧配置别名、优先级和外发预览与执行的一致性。官方 Skill 格式校验通过，40 个公开文件的清单、文档链接、版本与凭据模式检查通过。当前公开文件及此前 3 个历史提交已检查，未发现已知本机密钥或个人绝对路径，私人配置保持在仓库外。改名前的 58 项测试记录由本次结果替代。

上述离线回归使用合成响应，未调用 Jev API。运行包为 29 个文件，审阅包为 40 个文件，均以 `bear-paper-pick/` 为根目录；重复构建逐字节一致，干净解压后 CLI、许可证与审阅包检查通过。

同日，在本次 Codex desktop 会话与 Python 3.14.7 中，用多癌种早筛真实需求执行首批流程，偏好为技术方法与临床证据兼顾。20 篇候选中实际调用 Jev 10 篇，最终推荐 8 篇，其中 6 篇有 Jev 结果，2 篇由本次 Codex 助手核对直接来源后补充采用。已验证登记幂等、后续剔除已推与画像改变后拒绝旧筛选记录。宿主应用的具体版本未取得；没有独立专家或另一个 Agent 参与复核。这次是既有环境联调，不是隔离的新用户验收。

用户指出候选规模被人为缩小、复核身份不清楚、解读不足。该批只保留为流程运行证据，不作为检索覆盖或 Jev 能力验收。已重写原八篇阅读报告，补充问题、方法、结果分母、证据边界和文献联系，明确实际执行者与各篇来源深度；原回执和已推状态保持不变。对应指令与验收要求已更新，真实需求不再套用十篇连通性样本。报告阅读价值仍需用户评价，独立推荐收益评估与跨 Agent 新用户验收分别记录。

随后扩展至 334 篇去重候选，补查公开摘要后有 305 篇合格输入。使用现有 screen 主流程分两批完成 154 与 151 篇，合计 295 个新请求及 10 篇相同输入缓存；29 篇因输入条件跳过，预算暂缓和异常响应均为零，两批输入绑定校验通过。新增用量为 955,273 个输入 token 与 123,955 个输出 token，未取得货币账单。维护者明确授权后直接完成两批执行，未再逐批确认。本次修改只涉及指令和文档，40 个公开文件的清单及链接检查通过；该会话的实际执行记录不能替代其他 Agent 的新用户行为验收。

同一批 305 篇中，运行前确定的 11 篇相关性检查项在规则前二十位覆盖 3 篇，Jev 前二十位覆盖 7 篇。检查项由本次助手提供，且十篇复用已有结果，因此不是独立盲评，也不代表已测得普遍质量提升。扩展结果同时暴露了会议摘要与正式结果混排、同一试验多个报告占据高位的问题。原始结果、对照排序、来源失败与报告保留在研究项目；原八篇回执与正式已推状态未改动。

首次公开代码提交为 `23d222f`。GitHub 已识别 Apache License 2.0；该提交的 [GitHub Actions](https://github.com/fei0810/bear-paper-pick/actions/runs/36537965173) 已通过 Linux、macOS 与 Python 3.12、3.14 的四种组合。后续文档交接提交的状态可从仓库 Actions 查看。仓库公开及 CI 通过均不替代上述未执行的验收。

继承版本曾在 macOS 上完成 46 项离线测试及两条公开研究线的真实取数和 Jev 调用。24 篇主样本与宿主 Agent 预先标签一致 20 篇，规则基线与 Jev 的可纳入 top 5 打平。这些历史结果属于旧版本，且参考标签不是研究者独立盲标，不能视为新工作流或质量优势的验收。

2026 年 12 月 25 日至 26 日，依次完成阶段 A（入选条目证据解耦、JSONL 流式落盘、失败通道显式渲染、批量 `work`/`deliver`）、阶段 B（单阶段 6 题 `paper-radar-jev-v2`、`LifoQueue` Keep-Alive 受控并发池、按需权威补全 `fetch.py enrich` 与官方版本血统防重选）、阶段 C（阅读优先 `digest.md`、审阅上下文增强 `review.md`、`status`/`doctor`、`profile_snapshot.py update`、`screen --fresh`、带原因反馈、DataCite/arXiv DOI 自动核验、`pool archive --dry-run` 及跨域超窗 `screening_note` 校验）及 `1.9.0` 发布前契约收口（DataCite 与 Crossref 日期来源精确分标、基于当前远程输入指纹的 `--fresh` 缓存备选机制、`send-plan` 缓存与预估输入 token 对账、`enrich --no-s2` 与跨源语种冲突撤销、旧研究线升级数据保留回归）。本机离线回归扩展至 86 项全部通过，40 个公开文件白名单、文档链接、凭据扫描及 `check_repository.py` 可读性脚本预算门禁（`<= 3,500` 行）全部通过，历史 4 份 `paper-radar-jev-v1` 实盘筛选包复核零错误。在切换默认题集前，跨三条研究线（科学智能体、单细胞基础模型、多癌种早筛）冻结覆盖经典回溯、跨域、核心、相邻与排除项的 20 篇样本执行实网 `jev-1.13.0` 对比：0 契约错误，实际输入 token 比为 `0.7572×`（41,123 / 54,309）、输出 token 比为 `0.7240×`（5,627 / 7,772），`priority` Pearson $r=0.9964$、Spearman $\rho=0.9959$，`evidence_readiness` 20/20、`match_axis` 19/20、`layer` 18/20，零篇可用候选滑入 `exclude` 或 `insufficient`。在 334 篇候选池隔离副本上执行实网 `fetch.py enrich`，补回 5 篇权威摘要，在严格仅认上游原生英语标签策略下净增 3 篇合格英文输入（305 增至 308 篇），并零误报识别池内全部 3 组官方预印本与正式发表配对及 1 条池外正式发表线索。

同日，以独立打包解压的 29 文件运行包（基准 `21a2040`）在全新空目录执行非生物医学（计算机软件工程智能体 `swe-agents`，双种子 `10.48550/arXiv.2310.06770` 与 `10.48550/arXiv.2405.15793`）双期闭环实测（宿主为 Claude Code CLI `2.1.353`，实际回执模型为 `zhipu/glm-5.4[1m]`）：独立 Agent 仅读 `README.md` 与 `SKILL.md` 完成第 1 期 302 篇四层检索、35 篇实网 Jev 评估、10 篇入选交付、公开全文精读核对导读与登记，以及第 2 期赞踩原因反馈（`--note`）、`profile_snapshot.py update` 时间窗推进、增量取数归档、25 篇二次 Jev 评估与 6 篇零重推交付，运行包 29 个文件哈希实测前后逐字节不变。针对实测暴露的 arXiv/DataCite DOI 在 Crossref `verify` 返回 404、子命令 `--help` 报错、`python3 -I` 隔离模式模块导入及 `pool archive` 缺预览 4 项真实摩擦，已在源码中全部修复并在原第 2 期入选集（含 3 篇 arXiv 与 1 篇 Zenodo DataCite DOI 及 2 篇 Crossref DOI）上以 `python3 -I` 不加 `--skip-verify` 实网复测 `sift.py deliver` 零冲突通过。此外，在同一 302 篇冻结计算机候选池、同一画像与同一宿主模型回执下（基准 `21a2040`）按预先冻结判据生成 `--mode basic` 与 `--mode jev`（`--limit 35`，两臂均为词面预排前 35 篇子集）单变量双盲对照包，交由三路异构模型（Codex `gpt-6.3-astra` High、AGY `gemini-4-carbon-high`、AGY `claude-opus-5-5-high`）在物理隔离盲箱内独立盲评并先行冻结判词 SHA-256 后解盲：该历史基准上综合票比为 `jev` `2:1`（三评委加权均分 `4.117` vs `4.083`，分差微弱且高度依赖维度权重），其中 `jev` 在跨域同构（`3:0`）、经典与体裁卫生（`3:0`）、晨读意愿（`2:1`）占优并降权瑕疵预印本，而 `basic` 在核心方法密度（`3:0`）与相邻区分度（`2:1`）占优；后续提交已针对该实验暴露的评测审计轴锚定核心层与跨域超窗漏拦收紧了选文准则与校验，因此上述 `21a2040` 单次模型评委分值仅作历史诊断记录，不作为当前版本 Jev 优于通用 Agent 全池直读的普遍质量证明。真人研究者标注的四臂留出集对比（含宿主直读全池基线）、原生 Anthropic 模型会话与第二宿主平台的新用户验收仍按稳定版与后续规划分别记录。

同日，在先行冻结协议与独立只读 Agent 零分数暴露预标的 150 篇三线分层参考集（`mced`、`swe-agents`、`science-agents` 各 50 篇，其中 86/150 位于词面 Top-40 之外；同日已完成真人 PI 按 4 条跨层定标规则签收，原预标冻结文件零改动，另存签收金标后 9 路引擎的 `R@10/20`、`bR@10`、`NDCG@10`、`Layer Acc` 与 `Ex@10=0` 完全稳健，`Keep/Exc Acc` 因下调低特异度夸大预印本同步平移 `-0.0067`）及 23 篇既往独立锚点、三线宿主全池直读基线上，完成 9 路 Decision API 横向实测与 3 项第一性原理消融（合计 3,727 次实网请求，0 错误、0 限流 429、100% 严格契约通过）：直连 `jev-1.13.0` 与 `jev-1.14.0` 表现持平（`NDCG@10` `0.802` vs `0.801`），而 `gemini-decision-2`（`NDCG@10=0.925`、`Layer Acc=0.653`、`11/12` `science-agents` 既往 Codex 预标一致、300 篇约 `$0.055`）与 OpenRouter 单 Key `liquid/d1.3-ultra`（`NDCG@10=0.905`、盲区 `bR@10=0.667`、`11/11` MCED 锚点、300 篇约 `$0.021` / `37s`）及直连 `d1-ultra`（`NDCG@10=0.909`）显著胜出；双全池 591 篇 H1 消融证实单模型全池直扫在质量与速度（`37s` vs `78s`）上均优于“免费 `pplx 2q` 粗筛 + 校准 6q”两级漏斗与词面 Top-40 硬截断；H2 消融证实 `3q` 虽省 37–40% token 但使 `d1.3-ultra` 盲区召回降 `16.7%` 且丢失审计引句（`evidence_readiness` 450 次评估 0 次命中 `needs_full_text`，留待未来大版本清理），AB/BA 可由 `type` 元数据零成本替代；H3 出口反夸大探针在常规 20 题（5 模型全 `10/10`）与 10 题极细微真实笔误集（`d1.3-ultra` 与 `gemini-decision-2` 均 `5/5` 检出、`0/5` 误报、概率间隔 `>=0.61`，10 篇约 `$0.00025`）验证有效。按奥卡姆剃刀将胜出项与 1.10 周更留存四项闭环合入主线，对外文档统一主推单密钥 `OPENROUTER_API_KEY`（`liquid/d1.3-ultra`）并保留 `TYPESAFE_API_KEY` 兼容，补充跨路由裸 `jev-*` 模型配置冲突拦截、全 CLI 入口 `python3 -I` 隔离导入修复及 GitHub Actions macOS 排队矩阵减半（`ubuntu 3.12/3.14 + macos 3.14`）；离线回归扩展至 91/91 全绿，`check_repository.py`（40 公开文件）及双路由隔离 `smoke` 通过。同日将本机多癌种早筛线派生为正式日常线 `mced`（继承往期 8 篇已推状态，推进时间窗至 `2026-10-01` 并配置 10 天重叠回看与 3 条本地检索配方），通过 OpenRouter `liquid/d1.3-ultra` 完成 7 通道 300 篇去重候选补全（`enrich` 新增 12 篇摘要与 23 篇原生英语确认）与全部 227 篇合格候选实网筛选（耗时 44 秒，410,546 输入 token，实付 `$0.0172`，0 异常、0 暂缓）：交付校验自动拦下 1 篇 Crossref 仅具月份无精确发表日的高分候选，`deliver --audit-claims` 在首轮精准检出 1 篇经典回溯理由混入摘要未载试验简称（`p_unsupported=0.6719`），修正后复跑 `10/10` 零标记通过并完成幂等登记（累计已推 18 篇）。

2026 年 12 月 28 日，补充 `SKILL.md` 与 `README.md` 的 `bear-*` 家族松耦合互指文案（提交 `9079e11`），并在独立临时目录解压 29 文件运行包（`1.10.0.dev1`，Python `3.13.12`，全流程 `python3 -I`）执行第二宿主 Codex CLI（`0.180.0`，`--ephemeral`）洁净验收（AI 辅助无机材料发现与晶体结构生成，种子 `10.1038/s41586-023-06735-9` 与 `10.1038/s41586-025-08628-5`，隔离注入 OpenRouter `liquid/d1.3-ultra`、`OPENALEX_API_KEY` 与 `S2_API_KEY`）。首轮因 Codex 严格拒绝越界读取父目录配置文件，完成 229 篇公开四层检索、`enrich`（补 3 篇摘要与 14 条版本关联，匿名 S2 429 优雅继续）及缺 Key 退出 `64` 不静默降级验证；显式授权继承 `BEAR_PAPER_PICK_ENV_FILE` 后接续完成 `fetch.py s2 --limit 20`（增 19 篇至 248 篇）、二次 `enrich`（增 5 篇摘要与 14 篇英语确认）、全池 `225` 篇 OpenRouter 筛选（回执模型 `liquid/d1.3-ultra-20261130`，耗时 `30.644s`，`343,752` input tokens，实付 `$0.0144`，`skipped=23`、`deferred=0`、0 异常、指纹一致）、`deliver --audit-claims`（11 篇 Crossref/DataCite 完整日期核验零冲突、`claim-audit.json` `11/11` `ok` 零标记）、知识阅读报告（标明执行者与摘要证据深度）及双次幂等 `register`（`seen=11`）。29 文件运行包 SHA-256 前后逐字节一致。同步在隔离副本通过 7 项异常/兼容分支验证（缺 Key 双路径引导、显式 `--mode basic`、跨路由裸 `jev-*` 模型冲突拦截、`--limit 3 --plan-only` 暂缓 211 篇、防重推与画像变更拒绝旧筛选记录、旧 `paper-radar-data` 字符串反馈升级保留、本机 `mced` 只读体检），并记录 6 项非阻塞小摩擦（主要条目见 `CHANGELOG.md`）。

## 下一步

保持 `1.10.0` 在本机日常研究线持续运行周更追更，观察跨期 `--fresh` 缓存复用、预印本转正刊提醒、归档与阅读体验；按需排期处理 Codex 洁净验收记录的非阻塞小摩擦（`fetch.py s2` 战报逐请求 `returned` 计数、S2 入选条目 `digest.md` 取数时间显示、`profile_snapshot.py create` 参数对称性及 `claim-audit.json` 独立用量记录）。继续收集研究者独立判断检验阅读价值、已知相关项遗漏与服务用量；Windows 平台与原生 Anthropic 模型驱动的 Claude Code 会话按后续实际测试补充记录。
