# 运行与交付

以下命令在 Skill 根目录执行，`LINE` 指向独立研究线。第一期可以是较长时间窗的冷启动阅读清单；weekly 应把画像中的 `selection_policy.recent_since` 更新为实际本期起点，不能把旧存货称为新发表。

## 画像与取数

```bash
# 零网络检查本地环境与研究线水位（不会输出密钥值）
python3 scripts/sift.py status
LINE=../bear-paper-pick-data/demo
mkdir -p "$LINE"
python3 scripts/fetch.py work W4392168151
# 支持多 ID 批量核对或 `--from-file discovery.json` 导入外部检索发现的公开 DOI/W 号。
# 核对真实来源后，将种子的 W 号与 DOI 写入 "$LINE/seeds.txt"。
python3 scripts/profile_snapshot.py create --line demo \
  --seed W4392168151 --axis evaluation="Evaluate single-cell foundation models against simple baselines." \
  --logical-form "Test whether learned representations generalize under perturbations." \
  --recent-since 2026-07-01 --max-per-seed 2 \
  --out "$LINE/profile_snapshot.json"
# 后续周更可直接推进时间窗或增补种子/画像轴（建议保留上一期快照备份）：
# python3 scripts/profile_snapshot.py update "$LINE/profile_snapshot.json" --recent-since 2026-10-01
python3 scripts/fetch.py seen init "$LINE/seen.json"
python3 scripts/fetch.py cites W4392168151 --since 2026-07-01 --to 2026-09-29 --limit 50 \
  --save "$LINE/candidates.json" --raw-dir "$LINE/runs/raw" --report "$LINE/runs/core.json"
python3 scripts/fetch.py search '"single-cell" AND "foundation model"' --since 2026-07-01 --to 2026-09-29 --limit 50 \
  --save "$LINE/candidates.json" --raw-dir "$LINE/runs/raw" --report "$LINE/runs/adjacent.json"
# 可选：对缺摘要/缺原生英语标签的条目及预印本按需补查 S2 Batch、Crossref relation 与生物医学 Europe PMC。
python3 scripts/fetch.py enrich "$LINE/candidates.json" --raw-dir "$LINE/runs/raw" --report "$LINE/runs/enrich.json"
python3 scripts/sift.py status --pool "$LINE/candidates.json" --profile "$LINE/profile_snapshot.json"
```

日期只是可运行示例，每期使用实际窗口。跨域检索词来自画像的逻辑形，不硬加 LLM 等与领域无关的限定词。refs 最多解析 100 篇并按共引规则入池；canon 目前每个种子最多采样 100 篇施引文献，属于采样正典线索，不承诺完整引文网络。

冷启动先覆盖用户关心的主要方法、研究对象与证据类型，再沿种子引用和领域代表性研究检查遗漏。按通道的实际命中、噪声与新增候选调整检索，记录停止依据。取回上限控制检索工作量，screen 上限控制服务请求量，两者都不是模型能力上限，也不是充分覆盖的证明。报告分别给出原始取回、去重候选、可发送、已评估、暂缓和入选数量；多个查询的总命中可能重叠，不能相加称为独立论文数。发现关键相关论文未入池或缺摘要时，先补查直接来源并留下取证记录，再决定是否重跑。

`--save` 默认只输出汇总，`--verbose` 才显示全部候选。search 按 OpenAlex 相关度取回，cites 和 authorworks 按发表日期倒序分页；超过 `--limit` 会明确报告截断。检索默认搜索标题、摘要和 OpenAlex 可用的全文字段，因此同词噪声仍需要语义筛选。原始响应含公开来源信息和本地检索词，留在数据目录，不进入 Jev payload 或发布包。

## Jev 主流程

先读取 [Jev 策略](jev-policy.md)。设定本期输出目录；`sift.py screen` 在真正调用 Jev 前会自动先在输出目录下写出 `runs/send-plan-*.json` 审计预览。若需要在无密钥或断网条件下单独预览，可运行 `--plan-only`（零网络、无需密钥）。已有 Jev 配置时，直接执行筛选命令，无需等待用户逐次批准。

```bash
REVIEW="$LINE/review/2026-W40-r1"
python3 scripts/sift.py screen --pool "$LINE/candidates.json" --profile "$LINE/profile_snapshot.json" --out "$REVIEW"
# 默认 --limit 300 覆盖常规完整候选池（缓存命中不占配额）；持续周更仅评新候选与变更项可追加 --fresh
```

读取 `review.md`：顶部依次展示按日期排序的近期历史赞踩反馈参考（如有）、往期已读预印本正式发表提醒、防跨域与经典被核心层压沉的各层高分速览，以及官方版本血统提示（`journal-article` 与 `proceedings-article` 同列正式发表，同一期不可同时选入同一作品的多个版本）；每篇候选均附带 `刊名｜发表日期｜文献类型｜发现通道｜施引种子` 书目行与 Jev 分层、命中研究轴、摘要句和复核信号；底部 `skipped` 与 `deferred` 均列出具体标题、刊名与 DOI 以便核查是否需要 `enrich` 或手工查证。`screening.json` 保存完整本地审计并绑定候选与画像。`sift.py screen` 默认 `--limit 300`（上限 1000，缓存命中不占配额，亦可附加 `--max-input-tokens`），默认并发 `--concurrency 4`（遇 `429/529/5xx` 按 `Retry-After` 退避并自动降级至串行 `C=1`）。宿主 Agent 按结果选题，并对改变分层、排除项、异常回答或未经评估的采用填写具体 `screening_note`；不得用“人工确认”这种空话代替证据。

screen 固定使用 review，即使旧 `.env` 仍为 shadow；直接调用 jev_rank.py 的对照实验可保留 shadow。缺 key 或 API 失败会报错，不会自动变成基础模式。若用户选择基础模式，用独立输出目录执行：

```bash
python3 scripts/sift.py screen --pool "$LINE/candidates.json" --profile "$LINE/profile_snapshot.json" --out "$LINE/review/2026-W40-basic" --mode basic --reason "用户本期明确选择不使用远程服务"
```

以上原因仅是示例，必须改为真实原因。后续 `--screening` 指向实际使用的目录。screen 输出已经存在时使用新的修订目录，不覆盖；缓存和逐条 Jev 审计保存在研究线目录中，重试按输入命中缓存。候选没有合格英文摘要时不会发出请求，记录会显示评估数量为零。

## 选题文件

`profile_snapshot.json` 的 `layer_targets` 控制每层配额。可增加 `selection_policy`，例如 `{"recent_since":"2026-07-01","max_per_seed":2}`。`recent_since` 硬性约束近邻与相邻；经典允许跨时间回溯；跨域优先选时间窗内实证工作，若确需跨期采用早于 `recent_since` 的异域工作，须在对应 pick 中填写 `screening_note` 说明跨期采用依据。已发表日期必须不晚于本期 as_of。旧数据只有年份时会明确显示“仅年份”；需要确认本期资格时，缺完整日期会被拒绝。

```json
{
  "line": "demo",
  "run_id": "2026-W40",
  "as_of": "2026-09-29",
  "overview": "本期围绕单细胞扰动泛化问题，建议先读核心近邻中的简单基线对照实验。",
  "picks": [
    {"id": "W4412929241", "layer": "core", "why": "直接比较单细胞扰动预测模型与简单基线。"}
  ],
  "shortfalls": {
    "core": "本期只有一篇完成来源核验。",
    "adjacent": "尚无足够证据支持的相邻候选。",
    "canonical": "本期没有新增经典条目。"
  }
}
```

示例 ID 必须已经存在于当前候选池，不能为通过校验而手写书目。跨域项另加非空 `isomorphism`，经典项另加非空 `canonical_basis`，内容由 Agent 根据实际证据填写。需要分歧采用说明时，在对应 pick 中加入 `"screening_note":"基于实际证据说明为何改变 Jev 判断或采用未评估项"`。这些自由文本的科学质量仍由研究者审核，代码仅检查是否存在和机械约束。

## 书目核验、校验、渲染、登记

```bash
# 推荐：deliver 串联未核验入选条目的 Crossref/DataCite verify、重新加载候选池、validate 与 render（可选附加 --audit-claims 运行轻量出口反夸大探针）。
# 若已核验或需离线渲染，追加 --skip-verify；若 verify 跨年改变了某入选条目年份，需使用新 REVIEW 目录重筛。
python3 scripts/sift.py deliver --screening "$REVIEW/screening.json" --pool "$LINE/candidates.json" --profile "$LINE/profile_snapshot.json" \
  --selection "$LINE/selection.json" --out "$LINE/digest/2026-W40" --raw-dir "$LINE/runs/verification" --audit-claims \
  --channel-report core="$LINE/runs/core.json" --channel-report adjacent="$LINE/runs/adjacent.json" \
  --channel-skip 'cross_domain=本期未找到可核验同构候选' --channel-skip 'canonical=本期未刷新经典通道'
# 检查 digest.md、references.bib（及 claim-audit.json）和来源链接并交付后登记。
python3 scripts/sift.py register --pool "$LINE/candidates.json" --profile "$LINE/profile_snapshot.json" --receipt "$LINE/digest/2026-W40/receipt.json"
```

每层可以传多个真实 fetch 报告；上游失败时 `fetch.py --report` 会写出 `status="failed"` 报告，`render` 会显式展示为上游失败而非零结果；未运行的通道用 `--channel-skip 层=真实原因`。战报展示通道取回量及截断信息，不把相加结果称为去重量。render 和 deliver 均拒绝覆盖已有目录；需要修改时使用新的期次修订目录。新回执 `bear-sift-delivery-v2` 绑定入选书目快照哈希、画像哈希、screening.json 和交付文件哈希，并复核入选条目未撤稿且无身份冲突；仅池内新增未评估候选不再迫使重筛，但会在摘要中如实标注未评估新增数。register 从池里取标题，不接受模型重新输入标题。

seen 是推送状态的唯一来源，候选池可以保留已推条目作为历史。prerank、Jev preflight 和最终 validate 都重新剔除已推，避免同时维护两个不同步的 status 字段。profile_snapshot 的 seed_ids 与 seeds.txt 取并集剔除：seed_ids 是画像的种子引用，seeds.txt 是经过人工确认的跨源版本注册表。

## 阅读报告

首批阅读清单默认交付可获得领域知识的 `reading_guide.md`，并链接脚本生成的 digest 与 BibTeX。正文先解释本期问题、主要技术路线与证据层次，再给出有理由的阅读顺序。每篇用完整段落讲清研究问题、设计与关键方法、主要结果及其适用范围，以及与其他入选论文的联系。必要数字须带研究人群、分母或指标定义；病例对照性能、前瞻性筛查表现和临床收益分别解释。推荐理由不能代替论文解读，篇幅以这些问题是否回答充分为准。

按实际取得的材料注明摘要、公开全文或已读章节。补查全文优先使用出版方及合法开放来源；读取工具可替换，不因临时使用其他 Skill 而增加产品依赖。作者结论、报告分析和未验证假设要能区分。仅有摘要时缩小结论范围，不补写未取得的方法细节。

在报告中直写实际执行者，例如“本次 Codex 助手完成检索、来源核对与报告撰写；Jev 完成摘要级研究匹配判断”。如有独立研究者或另一个 Agent 参与，写明其实际工作；“宿主复核”或“人工确认”不能替代身份与动作说明。检索漏斗、请求用量、逐篇 Jev 分歧及失败记录放入方法附录或链接的运行记录，正文集中解释知识。

交付前对照最终选题核对每篇的题名、DOI、年份、数字、来源和阅读深度，确认用户能从正文理解论文之间的差异与未解决问题。阅读报告是 Agent 撰写的独立文件，当前 render 不会自动生成或将其纳入回执；单独记录报告版本和检查结果。仅修改解释文字时保留已绑定的 digest、回执及 seen；改变选题或绑定输入则重新走筛选、渲染与登记。

## 安全停止

出现上游错误时保留原始日志并报告通道失败；不要把无结果与失败混成同一状态。不能从摘要推断精确实验事实，不能以同 DOI 之外的相似标题自动合并版本。S2 无 key 时明确跳过。Jev 缺 key 或失败时修复重试，或者按用户选择使用显式基础模式，不把未评估写成通过。

`verify` 按 DOI 优先通过 Crossref 核验，Crossref 返回 404 时自动回退 DataCite（含 arXiv `10.48550/` 与 Zenodo `10.5281/`，优先提取 `Submitted`/`Published`/`Issued` 日期而非元数据创建日）。仅有月份的刊期不会被补成每月第一天；存在完整在线日期时优先采用并按核验源记录来源，原日期保留。题名或 DOI 冲突会隔离条目，Jev 与最终选题均拒收。上游均无记录不等于论文不存在，可另查出版方或预印本页；不得把失败写成已核验。
