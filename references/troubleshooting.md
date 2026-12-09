# 排障对照表

来源标注：**【实测】**表示本次真实触发过；**【推断】**表示按错误码语义推断、未实际复现。给用户结论时要把两者分开，别把推断当已验证。

## 一、安装与授权

| 现象 | 真实原因 | 处理 | 来源 |
|---|---|---|---|
| `oiioii: command not found` | 只装了 WorkBuddy 技能包，没装 CLI（技能只是说明书） | `npm install -g @oiioii/cli`；验证 `oiioii --version` | 实测 |
| `auth login` 长时间无任何输出 | 默认会唤起浏览器且不打印链接，在等授权 | 终止后加 `--no-browser`，把链接交给人在本机浏览器打开 | 实测 |
| 授权链接点确认后无反应 | 回调地址是 `127.0.0.1:<port>`，必须同一台机器 | 在本机浏览器完成授权；跨机场景不可用 | 实测 |
| `AUTH_INVALID` | 凭据失效或配置文件被改坏 | 先 `auth status` 确认，再重登；别重复登录几次 | 推断 |
| 需要重新登录时 | 配置在 `~/.oiioii/config.json` | `oiioii auth login --workbuddy --no-browser --json` | 实测 |

## 二、工作区

| 现象 | 真实原因 | 处理 | 来源 |
|---|---|---|---|
| `WORKSPACE_REQUIRED` | 没有激活的工作区，不是权限/网络/余额问题 | `workspace create --name "..." --set-current` 或 `workspace set <id>` | 实测 |
| 想看"项目/画布"列表 | CLI 没有该命令（`project` 子命令是给 coding agent 读代码目录的） | 项目与画布只能在网页端 `oiioii.tv/space/<workspace_id>` 查看 | 实测 |
| `workspace assets list` 首次报 `NETWORK_ERROR` | 首次调用偶发失败 | 原样重试一次即成功，别改参数 | 实测 |

## 三、生成阶段（错误码优先级最高）

| 错误码 | 真实原因 | 处理 | 来源 |
|---|---|---|---|
| `GENAI_MEMBER_ONLY` | 模型会员专属。**与禁用清单无关**，模型可以既不在 `disabledModels` 里又不可用 | 不要重试；换图片/音频验证链路，或让账号开通会员 | 实测（三个视频模型各触发一次） |
| `MODEL_CONSTRAINT_VIOLATION` | 参数不满足模型约束。如 `grokimagine15` 要求至少 1 张参考图（`field: reference_image_count_min`） | 读 `error.details.field` 补输入：改用 `video image --image <hogi-uri>` 或 `video generate` 指定 `--mode`；不要靠改提示词硬试 | 实测 |
| `INSUFFICIENT_POINTS` | 点数不足。注意 `--draft` 草稿模式也按全价校验，不存在"草稿免费" | 报余额并停下；不要降级模型或分辨率凑合出片 | 实测 |
| `QUOTA_EXCEEDED` | 额度用尽 | 同上 | 推断 |

**重要事实：失败任务不扣点。** 所以用一次提交去"探路"成本接近于零——比读文档猜模型能不能用更可靠。三次失败后余额一分未变是实测结论。

## 四、轮询与产物

| 现象 | 真实原因 | 处理 | 来源 |
|---|---|---|---|
| `task wait` 返回空输出 | 输出被吞，任务可能早已成功 | 改用 `task status` 读 `data.task.status`，别用沉默判断失败 | 实测 |
| 自己写脚本读 `data.status` 得到 `null` | 状态字段在 `data.task.status`，不在 `data` 顶层 | 按 `data.task` 解析；同节点还有 `progress`、`resourceUris`、`error` | 实测 |
| 拿到 `hogi://` 却下载失败 | 该 URI 不是 HTTP 链接，是内部资源标识 | `record open <uri> --output <dir> --no-open --json` | 实测 |
| `record open --filename` 没改名 | 该参数只是给后端的提示名 | 落盘名仍可能是哈希名，本地再 `os.replace` 改名 | 实测 |
| 任务一直 `queued` 不动 | 队列排队或后端异常 | 先 `status` 复查 `progress`；超过轮询上限不算失败，别重复提交 | 推断 |

## 五、时序与判据（最容易判断错的三处）

1. **提交 ≠ 完成**：提交返回 `task_id` 才算入队，产物要等 `succeeded` 且 `resourceUris` 非空。
2. **`task_id` 是唯一凭据**：丢了只能翻任务列表。提交返回里同时有 `task_id`（服务端）与 `local_task_id`（本地），**对外报的是前者**。
3. **`status` 是唯一结论**：只有 `succeeded` 能往下走；`failed` 直接读 `error.code`，不要看有没有输出。

## 六、免费账号能做什么（速答）

- 能：图片（5–25 点）、音频（0.2–7 点）、文生图/图生图/语音/音乐全链路
- 不能：**任何视频生成**（3 个名义可用模型全部会员专属）
- 不能：剧本扩写、多集编排、成片剪辑（不在 CLI 能力范围）
