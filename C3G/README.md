# C3G CPU-only 任务包

本目录包含三份核心文件和一份可直接复制的启动指令：

1. `C3G_SMALL_PAPER_METHOD.md`
   小论文的完整方法、数据、训练、指标、baseline、消融和停止条件。

2. `C3G_CODEX_MASTER_TASK.md`
   可直接交给 Codex 的总任务。包含大任务、小任务、验收标准和 CPU-only/无智能体约束。

3. `C3G_PROGRESS.md`
   项目进度事实来源。Codex 每完成一个小任务后必须更新。

4. `C3G_CODEX_START_PROMPT.txt`
   可直接粘贴给 Codex 的第一条指令。

## 给 Codex 的启动指令

将本目录复制到 C3G 仓库根目录，然后向 Codex 发送：

> 阅读 `C3G_CODEX_MASTER_TASK.md`、`C3G_SMALL_PAPER_METHOD.md` 和 `C3G_PROGRESS.md`。严格按 P0 开始逐项执行。只使用 CPU，不启动或加载本地 π0.5，不创建任何智能体、子智能体或后台任务。每完成一个小任务，运行对应测试并更新 `C3G_PROGRESS.md`。缺少真实缓存数据时只完成代码、fixture、测试和配置，并将正式实验标记为 BLOCKED，不得伪造结果。

## 重要边界

Codex 的 CPU-only 限制意味着：

- 可以实现所有框架、数据处理、轻量 critic、指标和测试；
- 可以使用 mock 或缓存数据；
- 可以调用用户已经管理的外部策略服务；
- 不会本地启动 π0.5；
- 没有缓存或外部策略服务时，无法产生最终论文所需的闭环 π0.5 仿真结果。
