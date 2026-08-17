# C3G External Policy Service Reachability Diagnosis

日期：2026-07-13

## Material Passport

```text
task: S1-D1
status: SERVICE_ROOT_CAUSE_UNRESOLVED
configured_endpoint: http://127.0.0.1:8765
service_started_by_codex: false
local_policy_loaded: false
next_gate: STOP_BEFORE_S1_D2
```

## 结论

当前 C3G 执行环境无法访问预注册 endpoint。当前 network namespace 内没有 TCP 8765
监听者，`GET /health` 与 `GET /identity` 均返回 connection refused。

无法从现有证据唯一判定用户报告的服务是：未在本机启动、启动在另一个 host/network
namespace、或位于未发布 8765 的容器。当前用户没有 Docker daemon 的只读访问权限，因而不能
进一步验证容器内部监听状态。按 fail-closed 原则，状态为
`SERVICE_ROOT_CAUSE_UNRESOLVED`，不更新 endpoint，不进入 identity 注册或 inference。

## 执行环境

| 项目 | 观测值 |
|---|---|
| hostname | `gpu03` |
| user / uid | `yixiuhong / 1054` |
| C3G root | `/home/__compress_data/yixiuhong/C3G`（与 `/home/yixiuhong/C3G` 同一工作区） |
| current Git commit | `6d0565f575af1ece48a7ac92dec3ebf1880d32f2` |
| initial worktree | clean |
| self network namespace | `net:[4026531840]` |
| registered endpoint | `http://127.0.0.1:8765` |
| registered identity | `expected_identity: null` |

## Listener 与进程证据

- `ss -ltnp '( sport = :8765 )'` 返回空 listener 表。
- 没有发现命令行包含 8765 的持久服务进程。
- PID `2108359` 是用户已有的 `ghostguard` terminal pilot，命令行直接运行本地 policy，
  network namespace 与 C3G 相同，但不是 HTTP service，也没有监听 8765；Codex 未启动、停止
  或修改该进程。
- root-owned `uvicorn` PID `519957` 的命令行明确监听 `0.0.0.0:8091`。它没有 policy、pi0
  或 C3G deployment identity 证据，不能把 8091 当作实际 endpoint。
- Docker CLI 存在，但当前用户访问 `/var/run/docker.sock` 被拒绝；Podman 列表为空。

## Endpoint 请求

| endpoint | result |
|---|---|
| `GET http://127.0.0.1:8765/health` | `URLError: [Errno 111] Connection refused` |
| `GET http://127.0.0.1:8765/identity` | `URLError: [Errno 111] Connection refused` |

## 边界判断

- 没有端口扫描。
- 没有修改 `configs/external_policy_identity.json`。
- 没有自动信任或登记 identity。
- 没有启动、停止或重启任何服务。
- 没有加载本地 π0.5。
- S1-D2、S1-D3、R3-T1、真实 CCD 与 Opportunity Smoke 均未执行。

下一步只有在预注册 endpoint 对当前 network namespace 可达后，才允许从 S1-D1 重新检查并
进入 S1-D2。
