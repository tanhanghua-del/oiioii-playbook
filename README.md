# OiiOii 实操手册（oiioii-playbook）

一个给 AI Agent 用的技能包：把 [OiiOii](https://www.oiioii.tv/) 的图片 / 视频 / 音频生成链路，跑成可复现的固定动作——**侦察 → 选型 → 提交 → 轮询 → 下载 → 核对扣费**。

它真正的价值不在"会调命令"，而在避开三类**静默失败**：

- 模型被会员门槛挡住，但模型清单里看不出来
- 轮询解析错了字段位置，任务早成功了却以为还在跑
- 把 `hogi://` 内部资源标识当成 HTTP 下载链接

> 数据快照：`@oiioii/cli` 0.1.25 · 2026-12-09 实测。点数、模型清单、禁用名单会随版本变化，开工前请自行复核。

---

## 前置条件

这个技能是"说明书"，真正干活的是本机的 **oiioii CLI**。少装了它，技能会加载但一切静默失败。

```bash
npm install -g @oiioii/cli
oiioii --version          # 先确认这个，再谈技能
oiioii auth login         # 浏览器授权，凭据落在 ~/.oiioii/config.json
```

授权后建议先建工作区，否则调用会报 `WORKSPACE_REQUIRED`：

```bash
oiioii workspace create --name "我的创作空间" --language zh --set-current --json
```

## 安装技能

**方式一：直接下载分发包**

下载 [`dist/oiioii-playbook.zip`](dist/oiioii-playbook.zip)，解压到技能目录：

```bash
unzip oiioii-playbook.zip -d ~/.workbuddy/skills/
ls ~/.workbuddy/skills/oiioii-playbook/SKILL.md   # 能 ls 到就是装好了
```

**方式二：从仓库克隆（便于跟随更新）**

```bash
git clone https://github.com/tanhanghua-del/oiioii-playbook.git \
  ~/.workbuddy/skills/oiioii-playbook
```

**方式三：项目级安装**（只在某个项目里生效，不污染全局）

```bash
git clone https://github.com/tanhanghua-del/oiioii-playbook.git \
  <你的项目>/.workbuddy/skills/oiioii-playbook
```

> ⚠️ **不要重命名 `SKILL.md`**。技能加载只认这个文件名，改成别的（比如加个中文前缀）技能会**静默失效**——不报错、不提示，只是不再被调用。这是实际踩过的坑。

## 什么时候会触发

- 要让 OiiOii 出图、出视频、配音或生成音乐
- 问点数余额、单次成本、某个模型能不能用
- 任务卡住、失败、报错误码
- 提到 `oiioii`、`hogi://`、Oii N 3 / Oii Vix / Oii Omini / Seed Audio / Suno

## 七条铁律

| # | 规则 | 违反的后果 |
|---|---|---|
| 1 | 一切调用加 `--json`，按字段判断 | 解析人类可读文本，遇到格式变化就崩 |
| 2 | **提交 ≠ 完成**，产物要等轮询到终态 | 把 `task_id` 当成品，后续全部落空 |
| 3 | 状态在 **`data.task.status`**，不在 `data.status` | 拿到 `null`，误判"还在跑"，实际早已结束 |
| 4 | `hogi://` 是内部标识，必须走 `record open` | 当链接去 curl，下载不到东西 |
| 5 | `disabledModels` 只代表"明确锁定"，**不是可用性依据** | 不在清单里就以为能用，提交后撞会员墙 |
| 6 | 失败任务不扣点，一次探路成本≈0 | 花大量时间读文档猜，不如直接提交一次 |
| 7 | `--model` 填 `inspect models` 的 `key`，不填展示名 | 展示名与 key 常无字面关系，填错直接报错 |

第 7 条举例：Oii Imagine 15 的 key 是 `grokimagine15`，Oii Omini 的是 `geminiomni`，Oii N 3 的是 `nanobanana3`——**永远现查，不要猜**。

## 一键脚本

`scripts/oiioii_task.py` 封装全流程，带点数守卫。

```bash
# 完整链路：提交 → 轮询 → 下载 → 结构化输出
python3 scripts/oiioii_task.py run --kind image-text \
  --prompt "电影感竖构图：橘猫穿复古宇航服漂浮在星云中" \
  --model nanobanana3 --aspect-ratio 3:4 --out ./oiioii-output

# 不花钱的三条：只查状态 / 只下载 / 只查单价
python3 scripts/oiioii_task.py status <task_id>
python3 scripts/oiioii_task.py download <hogi-uri> --out ./oiioii-output
python3 scripts/oiioii_task.py cost <hogi-uri>
```

`--kind` 是**必填选项**（不是位置参数），写成 `run image-text` 会直接报参数错误。取值：`image-text`、`image-edit`、`video-text`、`video-image`、`audio-speech`、`audio-music`。

**脚本本身的验证状态**（2026-12-09 实测，两个分支都跑过）：成功分支用 `--kind image-text --model nanobanana3`，扣 6 点、余额 54 → 48、产物 2.8 MB 落盘、退出码 0；失败分支用 `--kind video-text --model geminiomni`，终态 `GENAI_MEMBER_ONLY`、退出码 2、未扣点。

**退出码**（便于程序化编排）：

| 码 | 含义 | 该怎么办 |
|---|---|---|
| 0 | 成功，产物已落盘 | — |
| 2 | 确定性失败，打印 `error.code` | `GENAI_MEMBER_ONLY` / `MODEL_CONSTRAINT_VIOLATION` **不要重试** |
| 3 | 余额不足，**提交前**中止 | 报余额，不做降级替换 |
| 4 | 轮询超时 | **不算失败**，任务可能仍在服务端跑，用 `status` 复查 |

## 模型与成本（免费账号）

| 域 | 可用 | 最低成本 | 结论 |
|---|---|---|---|
| 图片 | 21 个 | 5 点（HunYuan Image 3.5） | 链路验证首选 |
| 音频 | 4 个 | 约 0.2 点（Oii Eleven V4） | 成本几乎可忽略 |
| 视频 | 名义 3 个 | 5–8 点 | **实测全部会员专属，出不来** |

三个名义可用的视频模型，逐一提交后全部被会员门槛拦下：

| key | 展示名 | 点数 | 输入与时长 | 实测结果 |
|---|---|---|---|---|
| `vivixw12` | Oii Vix W1.2 | 8 | 文/图/视频/音频，5–15s | 会员专属，任务失败 |
| `grokimagine15` | Oii Imagine 15 | 5 | 需 1 张参考图（实为图生视频），5–15s | 会员专属，任务失败 |
| `geminiomni` | Oii Omini | 5 | 文/图/视频，4/6/8/10s | 会员专属，任务失败 |

完整模型清单、key 对照与成本换算见 [`references/models-and-cost.md`](references/models-and-cost.md)。

## 排障

| 错误码 | 含义 | 处理 |
|---|---|---|
| `GENAI_MEMBER_ONLY` | 模型会员专属，与禁用清单无关 | 换图片/音频验证链路，或开通会员；**不要重试** |
| `MODEL_CONSTRAINT_VIOLATION` | 参数不满足模型约束（如必须给参考图） | 读 `error.details.field` 补齐输入，别改提示词硬试 |
| `INSUFFICIENT_POINTS` | 点数不足（含 `--draft`，草稿也按全价校验） | 报余额，不做降级替换 |
| `WORKSPACE_REQUIRED` | 没有激活工作区 | `workspace create --set-current` 或 `workspace set <id>` |

更完整的对照表（每条标注【实测】或【推断】）见 [`references/troubleshooting.md`](references/troubleshooting.md)。

## 能力边界

**能做的**：单点图片/视频/音频生成、图生图、上传与资源管理、工作区、Story、异步任务查询。

**不做**：剧本扩写、多集编排、成片剪辑——CLI 只覆盖单点生成，不是完整制片工具。

**不保证**：跨镜头角色一致性。那需要角色资产，不是单张图能解决的。

**未验证项**（欢迎 PR 补充实测）：

- 视频生成的成功链路——需要会员账号
- 图生图的实际效果与参数边界
- Story 无交互工作流
- 工作区资产库的复用方式

## 目录结构

```
.
├── SKILL.md                        # 技能主文件（触发词、铁律、流程）
├── references/
│   ├── models-and-cost.md          # 模型 key 对照、免费账号边界、成本换算
│   └── troubleshooting.md          # 排障对照表（实测/推断已标注）
├── scripts/
│   └── oiioii_task.py              # 一键脚本：run / status / download / cost
├── docs/
│   ├── oiioii-playbook-manual.pdf  # 完整技术手册（A4，19 页，适合转发）
│   └── oiioii-playbook-manual.docx # 同上，可编辑版
├── dist/
│   └── oiioii-playbook.zip         # 分发包，解压即用
└── README.md
```

想要一份能直接发给同事的读物，看 [`docs/oiioii-playbook-manual.pdf`](docs/oiioii-playbook-manual.pdf)——10 章正文 + 2 个附录，把 SKILL.md 与两份 references 的细节都展开了。

## 贡献

发现新的错误码、模型变更或成本差异，欢迎提 Issue 或 PR。提交排障条目时请带上：CLI 版本、错误码、原始返回片段，以及是否实际扣点——**没实测过的请标"推断"**，不要把猜测写成结论。

## License

[MIT](LICENSE)
