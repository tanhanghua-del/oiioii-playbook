#!/usr/bin/env python3
"""OiiOii 生成链路封装：提交 -> 轮询 -> 下载，带点数守卫。

用法示例：
    python3 oiioii_task.py run image-text --prompt "..." --model nanobanana3 --out ./out
    python3 oiioii_task.py run video-image --image hogi://image/xxx.jpg --prompt "..." \
        --model vivixw12 --duration 5 --out ./out
    python3 oiioii_task.py status async_video_xxx
    python3 oiioii_task.py download hogi://image/xxx.jpg --out ./out
    python3 oiioii_task.py cost hogi://image/xxx.jpg

退出码：0 成功；2 提交/生成失败（确定性，勿重试）；3 余额不足（提交前拦截）；
        4 轮询超时（任务可能仍在跑，用 status 复查）；5 CLI 调用或解析异常。
"""

import argparse
import json
import os
import subprocess
import sys
import time

CLI = os.environ.get("OIIOII_CLI", "oiioii")
TERMINAL = {"succeeded", "failed", "canceled", "cancelled", "error"}


def emit(payload, code=0):
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    sys.exit(code)


def call(args, timeout=180):
    """调用 oiioii CLI，返回 (parsed_envelope, returncode)。所有调用强制 --json。"""
    cmd = [CLI] + [a for a in args if a != "--json"] + ["--json"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        emit({"ok": False, "error": "CLI_NOT_FOUND",
              "message": "找不到 oiioii 命令；先 npm install -g @oiioii/cli，或设置 OIIOII_CLI"}, 5)
    except subprocess.TimeoutExpired:
        emit({"ok": False, "error": "CLI_TIMEOUT", "message": f"命令超时：{' '.join(cmd)}"}, 5)

    raw = (proc.stdout or "").strip()
    if not raw:
        emit({"ok": False, "error": "EMPTY_OUTPUT",
              "message": "CLI 无输出", "stderr": (proc.stderr or "").strip()[:400]}, 5)
    try:
        return json.loads(raw), proc.returncode
    except json.JSONDecodeError:
        emit({"ok": False, "error": "NOT_JSON",
              "message": "返回不是 JSON 信封（是否漏了 --json？）",
              "stdout": raw[:400], "stderr": (proc.stderr or "").strip()[:400]}, 5)


def err_of(env):
    e = env.get("error") or {}
    if isinstance(e, dict):
        return e.get("code") or "UNKNOWN", e.get("message") or "", e.get("details")
    return str(e), "", None


def balance():
    env, _ = call(["points", "balance"])
    d = env.get("data") or {}
    return {"points": d.get("points"), "tier": d.get("tier"),
            "disabledModels": d.get("disabledModels") or []}


def model_catalog():
    env, _ = call(["inspect", "models"])
    models = ((env.get("data") or {}).get("models")) or []
    return {m.get("key"): m for m in models}


def preflight(model_key):
    """提交前估算成本并做余额守卫：失败任务不扣点，但余额不足会浪费一次注定失败的提交。"""
    catalog = model_catalog()
    meta = catalog.get(model_key)
    if not meta:
        return {"model_found": False, "points_cost": None, "points": balance()["points"]}
    cost = meta.get("points_cost")
    bal = balance()
    info = {"model_found": True, "model_name": meta.get("name"),
            "points_cost": cost, "points": bal["points"], "tier": bal["tier"],
            "locked": meta.get("name") in (bal["disabledModels"] or [])}
    if cost is not None and bal["points"] is not None and cost > bal["points"]:
        emit({"ok": False, "error": "INSUFFICIENT_POINTS",
              "message": f"余额 {bal['points']} 点，本次需要 {cost} 点，已在提交前中止",
              "model": model_key, "preflight": info}, 3)
    return info


def build_submit(kind, a):
    """按类型拼装提交命令。参数缺失时直接报错，不猜默认值。"""
    need_img = kind in ("image-edit", "video-image")
    if need_img and not a.image:
        emit({"ok": False, "error": "MISSING_INPUT", "message": f"{kind} 需要 --image <hogi-uri>"}, 5)
    if kind not in ("audio-music",) and not a.prompt:
        emit({"ok": False, "error": "MISSING_INPUT", "message": f"{kind} 需要 --prompt"}, 5)

    if kind == "image-text":
        args = ["image", "text", "--prompt", a.prompt]
    elif kind == "image-edit":
        args = ["image", "edit", "--image", a.image, "--prompt", a.prompt]
    elif kind == "video-text":
        args = ["video", "text", "--prompt", a.prompt]
    elif kind == "video-image":
        args = ["video", "image", "--image", a.image, "--prompt", a.prompt]
    elif kind == "audio-speech":
        args = ["audio", "seed-audio", "--prompt", a.prompt]
    elif kind == "audio-music":
        args = ["audio", "suno", "--prompt", a.prompt]
    else:
        emit({"ok": False, "error": "BAD_KIND", "message": f"未知 --kind: {kind}"}, 5)

    if a.model:
        args += ["--model", a.model]
    if a.duration and kind.startswith("video"):
        args += ["--duration", str(a.duration)]
    if a.aspect_ratio:
        args += ["--aspect-ratio", a.aspect_ratio]
    if a.resolution:
        args += ["--resolution", a.resolution]
    if a.format and kind == "audio-speech":
        args += ["--format", a.format]
    if getattr(a, "instrumental", False) and kind == "audio-music":
        args.append("--instrumental")
    return args


def poll(task_id, interval, timeout):
    start = time.time()
    last = None
    while True:
        env, _ = call(["task", "status", task_id])
        task = ((env.get("data") or {}).get("task")) or {}
        status = task.get("status")
        if status != last:
            print(f"[poll] {task_id} -> {status} (progress={task.get('progress')})", file=sys.stderr)
            last = status
        if status in TERMINAL or status is None and time.time() - start > 30:
            return task
        if time.time() - start > timeout:
            print(f"[poll] 超时 {timeout}s，任务可能仍在服务端运行", file=sys.stderr)
            emit({"ok": False, "error": "POLL_TIMEOUT", "task_id": task_id,
                  "last_status": status, "message": "用 status 复查，勿重复提交"}, 4)
        time.sleep(interval)


def download(uri, out_dir, filename=None):
    os.makedirs(out_dir, exist_ok=True)
    args = ["record", "open", uri, "--output", out_dir, "--no-open"]
    if filename:
        args += ["--filename", filename]
    env, _ = call(args)
    if not env.get("ok"):
        code, msg, _ = err_of(env)
        emit({"ok": False, "error": code, "message": msg, "uri": uri}, 2)
    data = env.get("data") or {}
    path = data.get("path") or data.get("filePath") or data.get("file")
    if not path:
        emit({"ok": False, "error": "NO_LOCAL_PATH", "message": "返回里没有本地路径",
              "data": data}, 2)
    # CLI 的 --filename 只是给后端的提示名，落盘仍可能是哈希名；本地强制改名
    if filename and os.path.basename(path) != filename:
        target = os.path.join(os.path.dirname(path), filename)
        try:
            os.replace(path, target)
            path = target
        except OSError:
            pass
    return {"path": os.path.abspath(path), "bytes": data.get("bytes"),
            "mime_type": data.get("mimeType") or data.get("mime_type")}


def cmd_status(a):
    env, _ = call(["task", "status", a.task_id])
    task = ((env.get("data") or {}).get("task")) or {}
    emit({"ok": True, "task_id": task.get("backendTaskId") or a.task_id,
          "status": task.get("status"), "progress": task.get("progress"),
          "resourceUris": task.get("resourceUris") or [], "error": task.get("error"),
          "model": (task.get("pendingSubmission") or {}).get("model")})


def cmd_download(a):
    emit({"ok": True, "downloaded": download(a.uri, a.out, a.filename)})


def cmd_cost(a):
    env, _ = call(["points", "cost", a.uri])
    emit({"ok": bool(env.get("ok")), "data": env.get("data"), "error": env.get("error")})


def cmd_run(a):
    pre = preflight(a.model) if a.model else {}
    submit_args = build_submit(a.kind, a)
    if a.dry_run:
        emit({"ok": True, "dry_run": True, "command": [CLI] + submit_args + ["--json"],
              "preflight": pre})
    if pre.get("locked"):
        print(f"[warn] {a.model} 在 disabledModels 清单内，提交很可能失败", file=sys.stderr)

    before = balance()["points"]
    env, _ = call(submit_args)
    if not env.get("ok"):
        code, msg, details = err_of(env)
        emit({"ok": False, "error": code, "message": msg, "details": details,
              "note": "确定性失败，不要重试；失败不扣点"}, 2)

    task_id = (env.get("data") or {}).get("task_id")
    if not task_id:
        emit({"ok": False, "error": "NO_TASK_ID", "message": "提交返回里没有 task_id",
              "data": env.get("data")}, 5)
    print(f"[submit] task_id={task_id}", file=sys.stderr)

    task = poll(task_id, a.interval, a.timeout)
    status = task.get("status")
    if status != "succeeded":
        emit({"ok": False, "task_id": task_id, "status": status,
              "error": task.get("error") or {"code": "GENERATION_FAILED"},
              "note": "失败任务不扣点"}, 2)

    uris = task.get("resourceUris") or []
    artifacts = []
    if not a.no_download:
        for uri in uris:
            try:
                artifacts.append(download(uri, a.out))
            except SystemExit:
                raise
            except Exception as exc:  # 下载失败不掩盖生成成功的事实
                artifacts.append({"uri": uri, "error": str(exc)})

    after = balance()["points"]
    cost_info = None
    if uris:
        env2, _ = call(["points", "cost", uris[0]])
        cost_info = (env2.get("data") or {})
    emit({"ok": True, "task_id": task_id, "status": status, "resourceUris": uris,
          "artifacts": artifacts, "points_before": before, "points_after": after,
          "spent": (before - after) if (before is not None and after is not None) else None,
          "points_cost": cost_info, "preflight": pre})


def main():
    p = argparse.ArgumentParser(description="OiiOii 生成链路封装（提交→轮询→下载）")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="提交并等待完成，可选自动下载")
    r.add_argument("--kind", required=True,
                   choices=["image-text", "image-edit", "video-text", "video-image",
                            "audio-speech", "audio-music"])
    r.add_argument("--prompt")
    r.add_argument("--model", help="inspect models 返回的 key，不是展示名")
    r.add_argument("--image", help="图生图/图生视频的源图 hogi:// URI")
    r.add_argument("--duration", type=int, help="视频时长（秒）")
    r.add_argument("--aspect-ratio")
    r.add_argument("--resolution")
    r.add_argument("--format", help="音频输出格式，如 mp3")
    r.add_argument("--instrumental", action="store_true", help="Suno 纯音乐")
    r.add_argument("--out", default="./oiioii-output", help="下载目录")
    r.add_argument("--interval", type=int, default=8, help="轮询间隔秒")
    r.add_argument("--timeout", type=int, default=900, help="轮询上限秒")
    r.add_argument("--no-download", action="store_true", help="只生成不下载")
    r.add_argument("--dry-run", action="store_true", help="只打印将执行的命令，不提交")
    r.set_defaults(func=cmd_run)

    s = sub.add_parser("status", help="查任务状态（免费）")
    s.add_argument("task_id")
    s.set_defaults(func=cmd_status)

    d = sub.add_parser("download", help="下载 hogi:// 资源（免费）")
    d.add_argument("uri")
    d.add_argument("--out", default="./oiioii-output")
    d.add_argument("--filename")
    d.set_defaults(func=cmd_download)

    c = sub.add_parser("cost", help="查单条资源的实际扣费（免费）")
    c.add_argument("uri")
    c.set_defaults(func=cmd_cost)

    a = p.parse_args()
    a.func(a)


if __name__ == "__main__":
    main()
