#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
魔搭免费 CPU 实例上的接力 runner。

常驻轮询一个 Git 仓库的 jobs/pending/ 目录，发现任务文件后执行，
把日志和退出码写回仓库并 push，Muse 再从仓库取结果。

环境变量：
  RELAY_REPO   仓库地址（不设则用 DEFAULT_REPO）
  RELAY_TOKEN  GitHub PAT（只用于拼 clone/push 的 https 地址，禁止打印到日志）；
               不设则从 runner.py 同目录的 .relay_token 文件读取（权限应为 600，
               该文件在克隆目录之外，永远不会被 commit/push）

仅依赖 Python 3 标准库 + git 命令行。
"""

import json
import os
import shutil
import socket
import subprocess
import sys
import time
from datetime import datetime

POLL_INTERVAL = 60          # 轮询间隔（秒）
WORK_DIR = "./relay-work"   # 本地克隆目录
DEFAULT_REPO = "https://github.com/he-dev-ai/modelscope-relay.git"
HEARTBEAT_INTERVAL = int(os.environ.get("RELAY_HEARTBEAT_SEC") or 600)
TOKEN_FILE = os.environ.get(
    "RELAY_TOKEN_FILE",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), ".relay_token"),
)
_token_from_file = False     # 令牌是否来自文件（来自文件时每轮重读，支持轮换）
_last_heartbeat = 0.0
_boot_recorded = False


def load_token():
    """解析令牌：环境变量优先，其次 .relay_token 文件。读到后写入环境变量供既有代码使用。"""
    global _token_from_file
    env_token = os.environ.get("RELAY_TOKEN", "")
    if env_token and not _token_from_file:
        return env_token
    try:
        with open(TOKEN_FILE, "r", encoding="utf-8") as f:
            file_token = f.read().strip()
    except Exception:
        file_token = ""
    if file_token:
        _token_from_file = True
        os.environ["RELAY_TOKEN"] = file_token
        return file_token
    return env_token


def log(msg):
    """带时间戳打印日志到 stdout。"""
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


def auth_url():
    """把令牌拼进仓库 https 地址；只在内存中使用，绝不打印。"""
    repo = os.environ.get("RELAY_REPO", "") or DEFAULT_REPO
    token = load_token()
    if not repo or not token:
        return repo
    # https://github.com/user/repo.git -> https://x-access-token:<token>@github.com/user/repo.git
    # 注意：fine-grained PAT 必须用 x-access-token 作用户名、令牌作密码；
    # 只把令牌放进用户名位置会让 git 弹密码提示并挂死。
    if repo.startswith("https://") and "@" not in repo:
        return repo.replace("https://", f"https://x-access-token:{token}@", 1)
    return repo


def run_git(args, cwd=None, check=True):
    """执行 git 命令；失败时记录日志并返回 False，不抛异常崩溃。"""
    try:
        r = subprocess.run(
            ["git"] + args, cwd=cwd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, timeout=300,
        )
    except Exception as e:  # git 不存在、超时等
        log(f"git {' '.join(args[:2])} 执行异常: {e}")
        return False
    if r.returncode != 0:
        # git 报错会回显带令牌的 URL，必须先把令牌从输出里抹掉再写日志
        raw = r.stdout or ""
        token = load_token()
        if token:
            raw = raw.replace(token, "***")
        tail = "\n".join(raw.strip().splitlines()[-3:])
        log(f"git 操作失败（{' '.join(args[:2])}）: {tail}")
        if check:
            return False
    return True


def write_status(name, payload):
    """把状态文件写进克隆仓库的 status/ 目录（心跳/启动记录），供 Muse 侧监测存活。"""
    try:
        status_dir = os.path.join(WORK_DIR, "status")
        os.makedirs(status_dir, exist_ok=True)
        with open(os.path.join(status_dir, name), "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
    except Exception as e:
        log(f"写状态文件 {name} 失败（忽略）: {e}")


def maybe_heartbeat():
    """每 HEARTBEAT_INTERVAL 秒写一次心跳文件，随本轮 flush 一起 push。"""
    global _last_heartbeat, _boot_recorded
    now = time.time()
    base = {"pid": os.getpid(), "host": socket.gethostname(),
            "ts": datetime.now().isoformat(), "unix": int(now)}
    if not _boot_recorded:
        write_status("boot.json", base)
        _boot_recorded = True
    if now - _last_heartbeat >= HEARTBEAT_INTERVAL:
        write_status("heartbeat.json", base)
        _last_heartbeat = now


def ensure_repo():
    """clone 仓库到 ./relay-work；已存在则 pull。失败返回 False 下轮重试。"""
    load_token()  # 令牌来自文件时每轮重读，轮换令牌不用重启 runner
    if os.path.isdir(os.path.join(WORK_DIR, ".git")):
        # clone 时代的 origin 里嵌着当时的令牌；令牌一换/一撤销 pull 就失效。
        # 每轮先把 origin 刷新为当前令牌的地址（不打印该地址）。
        run_git(["remote", "set-url", "origin", auth_url()], cwd=WORK_DIR,
                check=False)
        return run_git(["pull", "--rebase"], cwd=WORK_DIR, check=False)
    if os.path.exists(WORK_DIR):
        shutil.rmtree(WORK_DIR)
    log("正在克隆仓库到 ./relay-work ...")
    return run_git(["clone", auth_url(), WORK_DIR])


def sync_push(message):
    """提交全部变更并 push；push 前先 pull --rebase。失败只记录日志。"""
    run_git(["add", "-A"], cwd=WORK_DIR)
    # 没有变更时 commit 会失败，忽略即可
    run_git(["commit", "-m", message], cwd=WORK_DIR, check=False)
    if not run_git(["pull", "--rebase"], cwd=WORK_DIR, check=False):
        log("pull --rebase 失败，本轮跳过 push，下一轮重试")
        return False
    # 显式推到 main：实例 git 默认分支名可能是 master，
    # 只写 HEAD 会把结果推到 master 分支去（已踩过一次坑）。
    return run_git(["push", auth_url(), "HEAD:main"], cwd=WORK_DIR, check=False)


def pick_job():
    """按文件名顺序取 jobs/pending/ 下第一个 *.json 任务。"""
    pending = os.path.join(WORK_DIR, "jobs", "pending")
    if not os.path.isdir(pending):
        return None
    names = sorted(f for f in os.listdir(pending) if f.endswith(".json"))
    if not names:
        return None
    path = os.path.join(pending, names[0])
    try:
        with open(path, "r", encoding="utf-8") as f:
            job = json.load(f)
    except Exception as e:
        log(f"任务文件解析失败 {names[0]}: {e}")
        return None
    job["_file"] = names[0]
    return job


def execute_job(job):
    """执行一个任务：标记 running -> 跑 cmd -> 写结果 -> 移到 done -> push。"""
    jid = str(job.get("id") or os.path.splitext(job["_file"])[0])
    cmd = job.get("cmd", "")
    timeout = int(job.get("timeout") or 1800)

    pending_path = os.path.join(WORK_DIR, "jobs", "pending", job["_file"])
    running_dir = os.path.join(WORK_DIR, "jobs", "running")
    done_dir = os.path.join(WORK_DIR, "jobs", "done")
    results_dir = os.path.join(WORK_DIR, "results")
    for d in (running_dir, done_dir, results_dir):
        os.makedirs(d, exist_ok=True)

    # 1) 状态写入 jobs/running/<id>.json 并 commit+push
    running_path = os.path.join(running_dir, f"{jid}.json")
    status = {"id": jid, "cmd": cmd, "timeout": timeout,
              "state": "running", "started_at": datetime.now().isoformat()}
    with open(running_path, "w", encoding="utf-8") as f:
        json.dump(status, f, ensure_ascii=False, indent=2)
    if os.path.exists(pending_path):
        os.remove(pending_path)
    log(f"开始执行任务 {jid}: {cmd[:80]}")
    sync_push(f"relay: start job {jid}")

    # 2) 用 bash -c 执行 cmd，工作目录为仓库根，输出写入 results/<id>.log
    log_path = os.path.join(results_dir, f"{jid}.log")
    exit_path = os.path.join(results_dir, f"{jid}.exit")
    try:
        with open(log_path, "w", encoding="utf-8") as lf:
            r = subprocess.run(
                ["bash", "-c", cmd], cwd=WORK_DIR,
                stdout=lf, stderr=subprocess.STDOUT,
                text=True, timeout=timeout,
            )
        exit_code = r.returncode
    except subprocess.TimeoutExpired:
        exit_code = 124
        with open(log_path, "a", encoding="utf-8") as lf:
            lf.write(f"\n[runner] 任务超时（{timeout}s），已终止\n")
    except Exception as e:
        exit_code = 1
        with open(log_path, "a", encoding="utf-8") as lf:
            lf.write(f"\n[runner] 执行异常: {e}\n")
    with open(exit_path, "w", encoding="utf-8") as f:
        f.write(str(exit_code))
    log(f"任务 {jid} 执行完毕，退出码 {exit_code}")

    # 3) 任务文件移到 jobs/done/，commit+push 全部变更
    done_path = os.path.join(done_dir, f"{jid}.json")
    status.update({"state": "done", "exit_code": exit_code,
                   "finished_at": datetime.now().isoformat()})
    with open(done_path, "w", encoding="utf-8") as f:
        json.dump(status, f, ensure_ascii=False, indent=2)
    if os.path.exists(running_path):
        os.remove(running_path)
    sync_push(f"relay: finish job {jid} (exit {exit_code})")


def main():
    if not load_token():
        log("错误：没有可用令牌。请 export RELAY_TOKEN，或把 PAT 写入 "
            f"{TOKEN_FILE}（权限 600）后再启动 runner")
        sys.exit(1)
    if not os.environ.get("RELAY_REPO"):
        log(f"未设置 RELAY_REPO，使用默认仓库 {DEFAULT_REPO}")
    # 设置提交身份（仓库历史里能看到是 runner 提交的）
    subprocess.run(["git", "config", "--global", "user.name", "modelscope-relay"],
                   check=False)
    subprocess.run(["git", "config", "--global", "user.email", "relay@localhost"],
                   check=False)
    log("runner 启动，开始轮询任务 ...")
    while True:
        try:
            if ensure_repo():
                maybe_heartbeat()
                job = pick_job()
                if job:
                    execute_job(job)
                else:
                    # 没新任务时也尝试把本地积压的提交推上去：
                    # 网络抖动导致 push 失败的结果靠这个机制自动补推，
                    # 不必等下一个任务来触发。
                    sync_push("relay: flush")
            else:
                log("仓库同步失败，下一轮重试")
        except Exception as e:
            # 任何未预料的错误都不让 runner 崩溃退出
            log(f"本轮异常（已忽略，下轮重试）: {e}")
        time.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    main()
