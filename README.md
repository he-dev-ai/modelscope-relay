# 魔搭免费 CPU 实例 ↔ Muse 接力工具包

## 这是干嘛的

Muse 自己这台机器的算力有限，有些吃 CPU 的活（视频合成、语音转录、TTS 批量配音、批量数据处理）跑起来慢。这套工具包让魔搭的免费 CPU 实例变成 Muse 的“外置干活机”：

1. **Muse 把任务写成一个 JSON 文件**，提交（push）到共用 GitHub 仓库的 `jobs/pending/` 目录；
2. **魔搭实例上的 `runner.py` 常驻轮询**这个仓库，发现新任务就自动执行，把状态、日志和退出码写回仓库并 push；
3. **Muse 再从仓库取回结果**（`results/<id>.log` 和成品文件），交付给用户。

全程走 Git 中转，不需要公网 IP、不需要打通网络，魔搭实例 10 小时停机的特性也不怕：任务和结果都在仓库里，实例重启后接着干。

```
Muse ──push 任务 JSON──▶ GitHub 仓库 jobs/pending/
                              │  runner 每 60 秒轮询
魔搭实例 ──执行 cmd──▶ results/<id>.log + 成品 ──push──▶ 仓库
                              │
Muse ◀──pull 取结果────────┘
```

## 部署三步

### 第 1 步：建一个 GitHub PAT（细粒度令牌）

在 GitHub 网页端建一个 **fine-grained PAT**：

- 仓库范围：只选这一个共用仓库（如 `he-dev-ai/ai-workspace`）
- 权限：只给 **Contents: Read and write**，其他一概不给
- 有效期按需选（如 90 天），到期重新建一个即可

### 第 2 步：启动魔搭实例，粘贴部署命令

启动魔搭免费 CPU 实例，进入终端，把本工具包的 `runner.py` 和 `install.sh` 放到实例上（或直接在实例里 `git clone` 你的工具包仓库），然后执行：

```bash
export RELAY_REPO=https://github.com/he-dev-ai/ai-workspace.git
export RELAY_TOKEN=<第 1 步建的 PAT>
bash install.sh
```

`install.sh` 会检查 git / python3 / ffmpeg，把 runner 拷到 `~/modelscope-relay/` 并用 nohup 后台启动。

### 第 3 步：验证

往仓库的 `jobs/pending/` 放示例任务 `example-hello.json`（本工具包已附带），等 1~2 分钟，看仓库里是否出现：

- `jobs/done/example-hello.json`（任务已完成）
- `results/example-hello.log`（应包含 `hello from modelscope`、CPU 核数、内存和 Python 版本）
- `results/example-hello.exit`（内容应为 `0`）

三样都有，就是接通了。

## 任务文件格式

放在 `jobs/pending/` 下，文件名任意（按文件名顺序执行），内容示例：

```json
{"id": "example-hello", "cmd": "echo hello from modelscope && nproc && free -h && python3 --version", "timeout": 120}
```

- `id`：任务编号，结果文件按它命名（`results/<id>.log` / `results/<id>.exit`）
- `cmd`：要执行的 shell 命令，在仓库根目录下用 `bash -c` 执行；产出的成品文件放在仓库目录里，runner 会一并 commit + push 回去
- `timeout`：超时秒数，超时会被终止并记退出码 124

任务状态流转：`jobs/pending/` → `jobs/running/<id>.json` → `jobs/done/<id>.json`。

## 安全说明

- **PAT 只授权这一个仓库的 Contents 读写**，泄漏了损失也只限于这个仓库，且随时可在 GitHub 上撤销重建。
- **不要把令牌发到任何聊天里**（包括发给 Muse）。令牌只直接粘贴到魔搭实例的终端里，用 `export RELAY_TOKEN=...` 设置。
- runner 拼 clone/push 地址时在内存里使用令牌，**不会把令牌打印到日志**；runner 的日志可以放心贴出来排障。
- 共用仓库保持私有，不要公开。

## 停机恢复说明

魔搭实例每连续运行约 10 小时会自动停止，这是正常的。恢复很简单：

1. 重新启动实例；
2. 重新 `export RELAY_REPO=...` 和 `export RELAY_TOKEN=...`（环境变量不随实例保留）；
3. 重新运行启动命令：`bash install.sh`（或 `cd ~/modelscope-relay && nohup python3 runner.py > runner.log 2>&1 &`）。

runner 会重新 clone/pull 仓库接着轮询。**已完成的任务在 `jobs/done/` 里，不会被重复执行**；停机时正在跑的任务会重新出现在 `jobs/pending/` 之外的情况不存在——若停机恰好发生在执行中，该任务停留在 `jobs/running/`，需要人工确认后把它改名放回 `jobs/pending/` 才会重跑。
