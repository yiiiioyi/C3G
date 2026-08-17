# C3G External Policy Service Reachability Diagnosis — Rerun

日期：2026-07-13

## Material Passport

```text
task: Task 1 / S1-D1 rerun
status: SERVICE_PROCESS_NOT_FOUND
configured_endpoint: http://127.0.0.1:8765
service_started_by_codex: false
local_policy_loaded: false
next_gate: STOP_BEFORE_S1_D2
```

## 结论

本次重跑仍未在当前 `gpu03` network namespace 中发现预注册 endpoint 的 listener 或持久
service process：

- `ss -ltnp '( sport = :8765 )'` 返回空 listener 表；
- 持久进程命令行中没有 8765 service；唯一命中是本次只读诊断 shell 自身；
- `GET /health` 与 `GET /identity` 均返回 `[Errno 111] Connection refused`；
- 仓库和 `/home/yixiuhong` 有界文件搜索均未找到
  `FROZEN_POLICY_DEPLOYMENT_IDENTITY.json` 或
  `POLICY_SERVICE_DEPLOYMENT_REPORT.md`；
- `configs/external_policy_identity.json` 仍登记
  `http://127.0.0.1:8765` 且 `expected_identity=null`。

因此 configured endpoint 无法与 deployment report 比较，PID/container/host/port 证据也不能
唯一闭合。状态为 `SERVICE_PROCESS_NOT_FOUND`，不得进入 S1-D2。

## 执行环境

| 项目 | 观测值 |
|---|---|
| hostname | `gpu03` |
| user | `yixiuhong` |
| network namespace | `net:[4026531840]` |
| initial Git commit | `fc51f2158543f9e71cbd208d2e8a9f6bcae6b53c` |
| initial worktree | clean |
| configured endpoint | `http://127.0.0.1:8765` |

## Gate 逐项结果

| Task 1 条件 | 结果 |
|---|---|
| configured endpoint 与 deployment report 一致 | FAIL：deployment report 不存在 |
| endpoint 从 gpu03 namespace 可达 | FAIL：connection refused |
| `/health` 合同响应 | FAIL：无响应 |
| `/identity` 合同响应 | FAIL：无响应 |
| PID/container/host/port 证据唯一 | FAIL：未提供/未发现 |
| 未使用 8091 等无证据 endpoint | PASS |
| service 由用户管理 | NOT PROVEN：没有 deployment evidence |
| C3G 未启动服务 | PASS |
| C3G 未加载本地 policy | PASS |

## 边界

- 没有扫描其他端口。
- 没有猜测或修改 endpoint。
- 没有修改或自动填充 identity。
- 没有启动、停止或重启服务。
- 没有加载本地 π0.5。
- S1-D2、S1-D3 与 R3-T1 均未执行。

本次记录追加于首次 `SERVICE_ROOT_CAUSE_UNRESOLVED` 诊断之后，没有覆盖历史失败。
