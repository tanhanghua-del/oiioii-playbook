---
name: oiioii-playbook
display_name: "OiiOii 实操手册"
display_name_en: "OiiOii Playbook"
description: OiiOii（oiioii CLI）生成图片、视频、音频的实操手册，覆盖"提交 → 轮询 → 下载"三段式、会员门槛与禁用清单的区分、错误码排障、点数预算守卫，并附带一键脚本。This skill should be used when the user asks to generate images, video, or audio with OiiOii/oiioii, mentions Oii N 3、文生图、图生图、文生视频、图生视频、hogi、点数、会员专属, or debugs a stuck or failed OiiOii generation task.
category: media
version: 1.0.1
agent_created: true
---

# OiiOii 实操手册

## 用途

把 OiiOii 的生成链路跑成可复现的固定动作：侦察 → 选型 → 提交 → 轮询 → 下载 → 核对扣费。核心价值不在"会调命令"，而在避开三类静默失败：模型被会员门槛挡住、状态解析错位置、把 `hogi://` 当下载链接。

## 触发场景

- 用户要 OiiOii 出图、出视频、配音或生成音乐
- 用户问点数余额、单次成本、某个模型能不能用
- 任务卡住、失败、报错码，需要排障
- 用户提到 `oiioii`、`hogi://`、Oii N 3 / Oii Vix / Oii Omini / Seed Audio / Suno

## 铁律（违反任一条就会出错）

1. **一切调用加 `--json`**。返回是信封结构 `{ok, type, data, error}`，按字段判断，不要解析人类可读文本。
2. **提交 ≠ 完成**。提交只返回 `task_id`，产物要等轮询到终态。
3. **状态字段在 `data.task.status`**，不在 `data.status` 顶层。同节点还有 `progress`、`resourceUris`、`error`。解析错位置会拿到 `null`，表现为"任务像没跑完"，实际早已成功或失败。
4. **`hogi://` 是内部资源标识，不是 HTTP 链接**。必须走 `record open` 落盘。
5. **`disabledModels` 只能当"明确锁定"名单，不能当可用性依据**。不在清单里 ≠ 能用；会员门槛只有真提交后才暴露。可用性的唯一验证方式是提交一次并读 `error.code`。
6. **失败任务不扣点**。因此"先提交一次探路"的成本接近于零，比读文档猜更可靠。只有成功的任务按模型 `points_cost` 扣费。
7. **`--model` 填 `inspect models` 返回的 `key`**，不填展示名。两者常无字面关系（Oii Imagine 15 的 key 是 `grokimagine15`，Oii Omini 的是 `geminiomni`），务必现查。

## 标准流程

```bash
# 1. 侦察：能力、模型、余额
oiioii inspect capabilities --json
oiioii inspect models --json          # key / points_cost / input_capabilities / durations
oiioii points balance --json          # points / tier / disabledModels

# 2. 工作区（无激活工作区会报 WORKSPACE_REQUIRED）
oiioii workspace set <workspace_id>
# 或新建：oiioii workspace create --name "名称" --language zh --set-current --json

# 3. 提交
oiioii image text --prompt "..." --model <key> --aspect-ratio 3:4 --json
oiioii image edit --image <hogi-uri> --prompt "..." --model <key> --json
oiioii video text --prompt "..." --model <key> --duration 5 --aspect-ratio 16:9 --json
oiioii video image --image <hogi-uri> --prompt "..." --model <key> --duration 5 --json

# 4. 轮询到终态（queued → running → succeeded / failed）
oiioii task status <task_id> --json

# 5. 下载产物
oiioii record open <hogi-uri> --output ./out --no-open --json

# 6. 核对扣费
oiioii points cost <hogi-uri> --json
oiioii points balance --json
```

## 一键脚本（推荐）

`scripts/oiioii_task.py` 封装全流程并带点数守卫。优先用它，避免手写轮询与解析出错。

```bash
# 完整链路：提交 → 轮询 → 下载 → 结构化输出
python3 scripts/oiioii_task.py run --kind image-text \
  --prompt "电影感竖构图：橘猫穿复古宇航服漂浮在星云中" \
  --model nanobanana3 --aspect-ratio 3:4 --out ./oiioii-output

python3 scripts/oiioii_task.py run --kind video-image \
  --image hogi://image/xxx.jpg --prompt "镜头缓慢推近，星云翻涌" \
  --model vivixw12 --duration 5 --out ./oiioii-output

# 只查状态 / 只下载 / 只查单价（这三条不花钱）
python3 scripts/oiioii_task.py status <task_id>
python3 scripts/oiioii_task.py download <hogi-uri> --out ./oiioii-output
python3 scripts/oiioii_task.py cost <hogi-uri>
```

`--kind` 是**必填选项**（不是位置参数），写成 `run image-text` 会直接报参数错误。取值：`image-text`、`image-edit`、`video-text`、`video-image`、`audio-speech`、`audio-music`。

脚本行为约定：

- 提交前读 `points balance` 与 `inspect models` 估算本次成本；余额不足则在提交前中止（退出码 3），不浪费一次注定失败的提交。
- 轮询默认 8 秒一次、上限 900 秒；超时不算失败，退出码 4，任务可能仍在服务端继续，用 `status` 复查后再决定。
- 失败时打印 `error.code` 与 `error.message`（退出码 2）。`GENAI_MEMBER_ONLY`、`MODEL_CONSTRAINT_VIOLATION` 属确定性失败，**不要重试**。
- 成功时输出 JSON：`task_id`、`status`、产物本地路径、`points_cost`、余额前后对比。

**验证状态（2026-12-09 实测，两个分支都跑过）**：

- 成功分支：`--kind image-text --model nanobanana3`，扣 6 点，余额 54 → 48，产物 2.8 MB 落盘，退出码 0。
- 失败分支：`--kind video-text --model geminiomni`，终态 `GENAI_MEMBER_ONLY`，退出码 2，**未扣点**。

## 选型与预算

先读 `references/models-and-cost.md`：模型域划分、免费账号真实能力边界、2026-12-09 实测快照。

关键判断：

- **免费账号无法生成视频**。三个名义可用的视频模型全部会员专属。不要向用户承诺视频产出。
- 图片与音频是免费账号唯一可靠的验证路径（最低 5 点 / 约 0.2 点）。
- 余额低于单次成本时不要降级模型凑合，直接说明额度不足。

## 排障

按 `references/troubleshooting.md` 对照现象查。三个高频错误：

| 错误码 | 含义 | 处理 |
|---|---|---|
| `GENAI_MEMBER_ONLY` | 模型会员专属，与禁用清单无关 | 换图片/音频验证链路，或让用户开通会员；不要重试 |
| `MODEL_CONSTRAINT_VIOLATION` | 参数不满足模型约束（如必须给参考图） | 读 `error.details.field` 补齐输入，别改提示词硬试 |
| `INSUFFICIENT_POINTS` | 点数不足（含 `--draft` 草稿模式，草稿也按全价校验） | 报余额，不做降级替换 |

## 能力边界

- 不做剧本扩写、多集编排、成片剪辑：CLI 只覆盖单点生成、上传、工作区、Story 与任务查询。
- 不保证跨镜头角色一致性：那需要角色资产，不是单张图。
- 单价、模型清单、禁用名单随版本变化。每次开工前用 `inspect models` 与 `points balance` 复核；本文数字来自 0.1.25 版、2026-12-09 的实测。

## Resources

- `scripts/oiioii_task.py`：提交/轮询/下载/查价一站式封装，带余额守卫
- `references/models-and-cost.md`：模型域、key 对照、免费账号能力边界、成本换算
- `references/troubleshooting.md`：实测错误码与排障对照表
