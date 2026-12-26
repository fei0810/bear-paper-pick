# 隐私与本地配置

Jev 接收公开题名、DOI、年份、刊名、英文摘要及引句题选项中的摘要分句，以及研究画像的正向轴、负向轴、逻辑形和语言（远程候选卡片不再重复携带切句数组）。研究画像可能透露研究方向，API 服务可能产生费用，由使用者承担；配置入口应说明这些内容。

用户主动配置 Jev 即表示启用该服务。执行其研究任务时，在上述数据范围、所配置的服务地址和用户已有预算约束内直接调用，不再要求首次、逐批、重试或后续更新的额外确认。已有可用配置继续沿用；配置缺失时再说明需要配置。不得将偶然发现的他人凭据当作用户配置，也不得把此约定扩大为向其他服务发送未公开研究材料的授权。

`sift.py screen` 在发起网络请求前自动写出本地 `send-plan-*.json` 审计预览（区分本地有效缓存命中数、计划新发起的远程请求数、预算暂缓项与预估远程输入 token）；`--plan-only` 无需 key 且零网络，供独立离线检查输入与预算。预览是运行审计，不是等待用户批准的步骤。宿主平台自身的权限机制仍独立生效，Skill 不额外叠加确认；若平台拒绝执行，保留拒绝原因并如实报告，不绕过限制。

PDF、全文、私人笔记、原始用户反馈、线名、种子列表、检索配方（`search_recipes`）、关注作者、通道名和本地路径均不进入决策模型请求。英文标记来自数据源原生字段，任一上游标明非英语或存在语种冲突时均不标为英文，不为了补齐数量而猜测。此外，公开书目检索与核验按功能访问 OpenAlex、Crossref、DataCite 及生物医学条件下的 Europe PMC；`fetch.py s2` 推荐通道仅在配置 `SEMANTIC_SCHOLAR_API_KEY`（或 `S2_API_KEY`）时启用，而显式运行 `fetch.py enrich` 时默认也会向 Semantic Scholar `paper/batch` 发送待补摘要候选的公开 DOI（无密钥时为匿名公开查询，传 `--no-s2` 可完全关闭向 Semantic Scholar 发送请求）。完整资格与判断约束见 [Jev 策略](../references/jev-policy.md)。

密钥由进程环境变量、`BEAR_PAPER_PICK_ENV_FILE` 指向的文件或安装目录 `.env` 提供；对外推荐优先使用单密钥 `OPENROUTER_API_KEY`（默认 `liquid/d1.3-ultra`）或高精度备选 `GEMINI_API_KEY`（默认 `gemini-decision-2`），并支持 `JEV_PROVIDER=typesafe|openrouter|liquid|gemini` 显式路由（留空时为兼容历史配置维持 `TYPESAFE_API_KEY` → `OPENROUTER_API_KEY` → `LIQUID_API_KEY` → `GEMINI_API_KEY` 自动探测，多密钥并存时请显式设置 `JEV_PROVIDER`，且非 `typesafe` 路由禁止混用旧 `.env` 硬编码的裸 `jev-*` 模型名）。旧 `BEAR_SIFT_ENV_FILE` 继续作为回退；Semantic Scholar 密钥优先读取 `SEMANTIC_SCHOLAR_API_KEY`，缺失时回退 `S2_API_KEY`。文件路径按显式 `--env-file`、新环境变量、旧环境变量、安装目录 `.env` 的顺序选择；具体字段仍以进程环境变量为优先。文件不进 Git、安装包和运行记录。源码更新不改写用户配置。

本地 plan、screening 和审计记录含研究画像，仍应按用户研究资料管理。发布问题报告时提取最小复现，避免公开整个运行目录。服务方当前的数据处理条款需在实际使用时核对，不宣称默认零留存或没有研究信息外发。
