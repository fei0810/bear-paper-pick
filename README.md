# Bear Paper Pick

用 Jev 沿着你的研究方向筛选论文，持续形成值得阅读的四层清单。

Bear Paper Pick 是一个面向研究者的 Agent Skill。给出少量种子论文和研究目标，它组织公开文献检索，用 Jev 判断研究方向匹配、相邻启发与跨域迁移线索，再由宿主 Agent 结合证据完成选题。输出包括阅读清单、BibTeX、Jev 摘要依据、采用说明和可追溯的已推记录。与 `bear-*` 研究技能家族保持松耦合互指、零运行依赖：无种子的单次新领域冷启动摸底或想法查重可交由 `bear-onboard` / `bear-scoop`（若已安装），本技能专司基于已确认种子的跨周有状态追更与全池校准筛选；筛出的重点论文如需追踪改稿差异或核查数据分母与引文，可下游交接 `bear-paper-evolve` 或 `bear-crosscheck`。

当前版本为 **1.10.0** 正式版（由 Paper Radar 1.8.0、`1.9.0.dev1` 与 `1.9.0` 演进）。展示名为 **Bear Paper Pick**，仓库与 Skill 调用标识为 `bear-paper-pick`。源码在 [fei0810/bear-paper-pick](https://github.com/fei0810/bear-paper-pick) 持续维护；本版已完成 91 项离线回归、多厂商 Decision API 适配器（主推单密钥 OpenRouter `liquid/d1.3-ultra`，支持 Google `gemini-decision-2`、Liquid `d1-ultra` 并向后兼容 TypeSafe `jev-1.13.0`）、全池直扫（默认 `--limit 300`）、可选出口反夸大探针、周更留存闭环、`bear-*` 家族松耦合互指，以及 Codex CLI（`0.180.0`，AI 无机材料发现）与 Claude Code CLI（`zhipu/glm-5.4[1m]`，软件工程智能体）洁净运行包验收。尚未实测的平台与长期留存指标见 [新用户验收](docs/ACCEPTANCE.md) 与 [开发状态](docs/DEVELOPMENT.md)。

## Jev 怎样参与推荐

主流程固定采用 Jev review：从研究画像的正向轴、排除轴和逻辑形出发，对有英文摘要的候选做结构化判断；将判断、对应摘要句和复核信号组成 `review.md`。宿主 Agent 据此写选题，改变 Jev 分层、采用排除项或未完成评估的论文时，必须记录 `screening_note`。最终阅读清单展示这些依据，交付回执绑定对应筛选记录，避免换了画像仍沿用旧结果。

四层输出分别是核心近邻、相邻启发、跨域同构和经典回溯。Jev 提供的匹配分不是论文质量分；经典须补充历史或引用依据，跨域须说明迁移边界。当前没有独立研究者盲评证明 Jev 优于基础筛选。

缺少服务配置时主流程明确报错，绝不静默降级。Agent 会提示两条明确路径：配置决策 API 密钥启用默认 Jev 契约主流程（推荐单密钥 `OPENROUTER_API_KEY` 调 `liquid/d1.3-ultra`，高精度备选 `GEMINI_API_KEY` 调 `gemini-decision-2`，或使用 `LIQUID_API_KEY` / 向后兼容的 `TYPESAFE_API_KEY`），或由用户明确选择基础模式（`--mode basic --reason`）并留下原因；基础模式不调用决策模型，并在产出首屏标明。`shadow` 只用于独立对照，不是主工作流的默认模式。

## 安装与第一次使用

运行代码只依赖 Python 标准库。开发目标为 Python 3.12 及以上；继承版本曾在 macOS 的 3.12 与 3.14 测试，新版本本轮验证记录见 [开发状态](docs/DEVELOPMENT.md)。Windows 当前要求串行写状态，尚未正式验收。不同 Agent 的安装方式与触发行为须按 [新用户验收](docs/ACCEPTANCE.md) 实测。

先取得独立源码仓库：

```bash
git clone https://github.com/fei0810/bear-paper-pick.git
cd bear-paper-pick
git rev-parse HEAD
```

记录当前提交，便于复现和反馈。开发时可直接让 Agent 阅读本仓库的 [SKILL.md](SKILL.md)。若宿主支持本地 Skill 目录，可将本目录安装为 `bear-paper-pick`；运行包保留该目录名。Claude Code 常用 `~/.claude/skills/bear-paper-pick/`，Codex 常用 `~/.codex/skills/bear-paper-pick/`。安装后，Codex 中可用 `$bear-paper-pick` 显式调用，或直接说“用 Bear Paper Pick”；具体宿主的发现与触发仍需实测。不要把研究数据放入安装目录。

复制 `.env.example` 为 `.env`，推荐优先填写单密钥 `OPENROUTER_API_KEY`（默认路由至 `liquid/d1.3-ultra`，每篇约 1.7k 输入 token，300 篇常规全池约 `$0.02`）；也可配置高精度备选 `GEMINI_API_KEY`（默认 `gemini-decision-2`，300 篇约 `$0.055`）、`LIQUID_API_KEY`（`d1-ultra`）或沿用既有的 `TYPESAFE_API_KEY`（默认 `jev-1.13.0`，每篇约 2.1k–2.5k 输入 token）。多密钥并存时请显式设置 `JEV_PROVIDER=openrouter|gemini|liquid|typesafe`（留空时为兼容历史环境优先匹配 `TYPESAFE_API_KEY`），从旧配置切换路由时请清空硬编码的 `JEV_MODEL=jev-*`。也可设置 `BEAR_PAPER_PICK_ENV_FILE` 指向仓库外的配置文件，所有脚本共用它；旧 `BEAR_SIFT_ENV_FILE` 继续兼容，新旧同时设置时优先用新名称。进程环境变量中的配置值优先于文件。配置完成后可运行 `python3 scripts/sift.py status` 做零网络环境检查（显示当前版本号、生效路由与模型及研究线未缓存候选的预估输入 token，绝不打印密钥明文）。示例里没有可用密钥；API 服务费用由使用者承担，本项目不包含额度。

对 Agent 说：

> 用 Bear Paper Pick，以我提供的两篇种子建立研究线，关注我指定的问题和方法，启用 Jev，生成第一期四层阅读清单。数据放在我指定的项目目录；候选不足时说明缺额。

或继续已有研究线：

> 用 Bear Paper Pick 更新这条研究线，先读当前画像和已推记录，生成本期清单，说明 Jev 判断与最终选择的差异。

配置 Jev 即启用任务内自动调用，无需逐次确认。发送内容包括公开题名、DOI、年份、刊名、英文摘要，以及研究画像中的方向描述；画像可能透露研究意图，调用费用由使用者承担。Agent 在本地核对预览后直接执行。完整边界见 [隐私与配置](docs/PRIVACY.md)，实际命令见 [工作流](references/workflow.md)。

## 源码与研究项目配合

在本 Git 仓库开发和修复 Skill；在自己的研究项目中使用 Skill，保存研究线与阅读成果。两者通过配置和显式 `LINE` 路径连接，开发不依赖维护者的 iCloud。安装目录是运行版本，源码更新后需要显式升级；已有 `paper-radar-data` 不必改名或搬迁。[开发方式与兼容性](docs/DEVELOPMENT.md)说明跨 Agent 接手、版本更新及旧数据兼容边界。

## 开发与后续验收

```bash
python3 -m unittest discover -s tests -v
python3 scripts/check_repository.py
python3 scripts/package_skill.py --profile runtime --output ../bear-paper-pick-dev.tar.gz
```

GitHub Actions 检查 Linux（Python 3.12、3.14）与 macOS（Python 3.14）的离线回归和仓库清单；当前验证结果见 [开发状态](docs/DEVELOPMENT.md)。真实服务测试、新用户验收和稳定版发布按 [验收计划](docs/ACCEPTANCE.md)执行。参与开发先读 [CONTRIBUTING.md](CONTRIBUTING.md)；Agent 接手先读 [AGENTS.md](AGENTS.md)。

## 许可

采用 [Apache License 2.0](LICENSE)（`Apache-2.0`），允许商业使用、修改、再分发和闭源集成，不要求使用者公开自己的项目或修改源码。再分发时须附带许可证，按条款保留相关版权与归属声明，并在修改过的文件中注明修改。许可证包含贡献者的相应专利授权，不授予一般商标使用权。具体以许可证原文为准；[许可与第三方内容](NOTICE.md)说明适用范围。
