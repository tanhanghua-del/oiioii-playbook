# 模型域、key 对照与成本

数据来源：`oiioii inspect models --json` + `oiioii points balance --json`，实测于 2026-12-09，CLI 0.1.25，账号 tier = free，余额 54 点。启动任务前必须重新跑一次这两条命令，价格与可用性都会变。

## 一、先弄清三组概念

| 概念 | 来源 | 性质 |
|---|---|---|
| 模型 catalog（48 个） | `inspect models` → `data.models[]` | 全量清单，含 `key` / `points_cost` / `input_capabilities` / `durations` |
| 明确锁定名单 | `points balance` → `data.disabledModels[]` | 只标"被禁用"的模型，**不含会员门槛** |
| 实际可用性 | 只能靠提交一次 + 读 `error.code` | 终极判据 |

**推论**：`disabledModels` 之外 ≠ 能用。2026-12-09 实测中，三个视频模型都不在锁定名单里，实际全部返回 `GENAI_MEMBER_ONLY`。

## 二、免费账号的真实边界（实测）

- **图片**：21 个全部可用，5–25 点/张
- **音频**：4 个全部可用，0.2–7 点/次
- **视频**：名义 3 个，**实际 0 个可用**（全部会员专属）

## 三、视频模型（名义可用，实测全部被会员门槛拒绝）

| key | 展示名 | 点数 | 输入与时长 | 实测结果 |
|---|---|---|---|---|
| `vivixw12` | Oii Vix W1.2 | 8 | 文/图/视频/音频，5–15s | `GENAI_MEMBER_ONLY` |
| `grokimagine15` | Oii Imagine 15 | 5 | **需 1 张参考图**（实为图生视频），5–15s | `GENAI_MEMBER_ONLY` |
| `geminiomni` | Oii Omini | 5 | 文/图/视频，4/6/8/10s | `GENAI_MEMBER_ONLY` |

注意 `grokimagine15`：catalog 的 `input_capabilities` 写的是 text，实际提交文生视频会被 `MODEL_CONSTRAINT_VIOLATION` 拦下，要求至少 1 张参考图。**catalog 的字段不可当契约用。**

已锁定（禁用清单内）的主流视频模型，不要尝试：`kling40` 21 点、`seedance25` 20 点、`seedance25flash` 18 点、`seedance20` 14 点、`wan30` 13 点、`viduq4`/`viduq3pro`/`viduq3mix` 6 点、`minimaxh3` 7 点、`happywan` 10 点等。

## 四、图片模型（按价格升序，全部可用）

| key | 展示名 | 点数 |
|---|---|---|
| `hunyuanimage35` | HunYuan Image 3.5 | 5 |
| `nanobanana3` | Oii N 3 | 6 |
| `gptimage2` / `gptimage25flare` / `gptimage25sunburst` / `gptimage26flare` / `gptimage26sunburst` | Oii Image 2.x 系列 | 7 |
| `nanobanana2` / `nanobanana21` / `nanobananapro` | Oii N 系列 | 7 |
| `midjourneyv81` / `midjourneyv82` / `midjourneyniji6` / `midjourneyniji7` / `midjourneyniji8` | Oii Style 系列 | 7 |
| `novelai` / `novelai50` | OII Story AI | 7 |
| `seedream50pro` | Seedream 5.0 Pro | 8 |
| `seedream55` | Seedream 5.5 | 10 |
| `klingimage40` | Kling Image 4.0 | 12 |
| `minimaxh3image` | MiniMax H3 Image | 25 |

链路验证首选 `nanobanana3`：6 点、2K 出图稳定、失败率低。

## 五、音频模型

| key | 展示名 | 点数 | 备注 |
|---|---|---|---|
| `elevenlabsv4` | Oii Eleven V4 | 0.2 | 语音合成，最省 |
| `seedaudio10` | Seed Audio 1.0 | 0.2 | 支持参考音频 ≤3 |
| `seedaudio15` | Seed Audio 1.5 | 0.2777 | 参考音频 ≤6，可带 1 图 1 视频 |
| `suno` | Oii Music | 7 | 音乐，可用 `--instrumental` 出纯音乐 |

音频是最便宜的能力验证入口，0.2 点级，适合先验链路再动图片。

## 六、成本换算（以 60 点初始额度为例）

| 场景 | 单次 | 60 点可跑 |
|---|---|---|
| HunYuan Image 3.5 | 5 | 12 次 |
| Oii N 3 | 6 | 10 次 |
| Seedream 5.5 | 10 | 6 次 |
| Seed Audio 1.0 | 约 0.2 | 约 300 次 |
| 任一视频模型 | 5–8 | **0 次**（会员门槛） |

## 七、成本核对

生成成功后立刻核对，别等额度见底才发现：

```bash
oiioii points cost <hogi-uri> --json      # data.entries[].chargedAmount 为实扣
oiioii points balance --json              # 余额
```

判读要点：`chargedAmount` 是负数表示扣费；`pricingBreakdown.pricingId` 是价目表编号（Nano Banana 3 = 92）；`pricingExplanation` 按当前价目表重算，历史调价时可能与实扣不同，**以 `chargedAmount` 为准**。
