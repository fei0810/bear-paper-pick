# Bear Paper Pick 开发入口

继续开发先读 [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) 的当前状态、已确认决定和下一步。运行 Skill 读 [SKILL.md](SKILL.md)；执行跨 Agent 新用户验收读 [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md)。本机研究项目路径若已配置，保存在被 Git 忽略的 `.local-workspace.md`。

产品固定为纯本地优先、零第三方依赖的 Python 标准库 Agent Skill 单一引擎（`sift.py` / `fetch.py`），承接本地工作区内的下游精读、核验与写作闭环：不新建 `pick.py` 第二顶层 CLI，不在核心仓塞入私有检索工具或付费搜索依赖（外部检索器一律输出标准 DOI/W 号经 `fetch.py work --from-file` 核验入池），不在云端（如 Cloudflare Workers）重写双栈筛选引擎或改做托管多租户服务，也不做基于赞踩反馈的黑盒画像自动改写。

Jev 是统一结构化筛选契约（默认 review、可追溯输入、候选与画像绑定及分歧采用说明），支持多厂商 BYOK 路由：对外主推单密钥 OpenRouter `liquid/d1.3-ultra`（高精度备选 `gemini-decision-2`），未显式设 `JEV_PROVIDER` 时仍优先匹配 `TYPESAFE_API_KEY` 保向后兼容；多密钥并存须显式设 `JEV_PROVIDER`，非 `typesafe` 路由禁止混用旧 `.env` 硬编码的裸 `jev-*` `JEV_MODEL`。基础模式须显式选择并标注原因。排序分只描述研究匹配，不可声称科学质量或未经评估的效果收益。

本仓库是唯一持续开发入口；安装目录保存运行版本，研究项目保存用户数据。开发与日常使用的分工、跨 Agent 接手和并行 worktree 约定见开发状态中的对应章节。

公开维护内容与用户运行数据分开。只接受上游原生英语摘要标签，禁引入本地停用词猜测器或借无摘要标题语种放行外发；`proceedings-article` 与 `journal-article` 同列正式发表，核心排序禁硬编码生物医学专属压制规则。保持旧画像、候选、已推与缓存标识兼容；改变格式时同时说明迁移与回退。旧名称的 schema 和问题集标识是兼容契约，不做全局字符串替换。

代码变更须在 `-I` 隔离模式下运行 `python3 -I -m unittest discover -s tests -v` 与 `python3 -I scripts/check_repository.py`（验证无当前目录隐式 `sys.path` 依赖、公开文件零本机绝对路径及 `scripts/*.py <= 3,500` 行软预算）；GitHub Actions macOS 任务固定使用 x64 池（如 `macos-15-intel`）与 Node 24 Actions，避开 `macos-latest`（`arm64` 池）排队抢机取消。指令变更还需检验真实 Agent 行为；记录宿主与版本、输入、产出、失败和复测。本地回归、在线服务和新用户验收分别报告。

维护者已确认 Bear Paper Pick 名称并授权推送首个 GitHub 开发版本。稳定版 Release 与后续远程发布按用户当次任务范围执行，新用户验收仍留给后续 Claude Code 和其他 Agent。文档用完整段落组织，维护当前决定，历史事实只放在开发记录中，不让旧说明覆盖当前行为。
