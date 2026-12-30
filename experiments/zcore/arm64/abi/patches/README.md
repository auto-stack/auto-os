# K-05 C 的 ARM64 增量补丁

仅用于上游 `8de51f4ee053bcaaf435897febf648bcb4d45479` 和 [A、B 七补丁](../../patches/README.md)。按编号依次应用，本表每行依赖此前各行。用 [制备器](../prepare.py) 的 kernel 子命令传入同一份 payload 清单，ab 仅装 A、B，c 用隔离索引从上游重放全部增量并核私有源码实际二进制差异。定位中间状态可在另一私有副本按序应用到目标编号。撤回对照使用记录所列的前一版制品和串口，不能在已交付证据目录逆向覆盖。各轮命令、首次失败和相邻正例见[执行记录](../../../../../docs/reports/plan-156.md)。

| 补丁 | 来源及改动 | 撤回对照与复验 |
|---|---|---|
| 0008-gnu | 独立的 AArch64 ELF 预检和映射，按 Linux 辅助向量进入解释器。仅复用 x86 0005 的页长逻辑，借鉴 0004、0006、0007 对 GNU 节、回退及随机数的处理。保留实际 exec、权限更新、文件映射与原始调用。HWCAP 仅报两种 CPU 共有的 FP、ASIMD。随机源沿用 HAL，未检验其安全性 | before01 两种加速均在解析解释器节时 panic。rg01～03 分离出 mmap、rseq、mprotect。rg04 经过装载、拒绝与静态原件 |
| 0009-threads | 在 0008 上参考 K-02 0010 的 TID 语义。ARM64 单独核 x3、x4，明确 clone3 回退，线程运行前完成登记。按队列锁比较、入队和掩码唤醒，超时及撤销移除等待者。合并冗余串口日志以保留 5 ms 的原始等待 | rg05 被 clone3 杀进程，rt01 在 0x3d0f00 panic，rt03 的 0x8a 得 ENOSYS，t03more 的 join 假唤醒。rt04 绝对时限只有一个定时器样本，rt05 四轮通过 |
| 0010-reap | 继承 0009。区分 ARM64 GNU fork 与线程，补 WNOHANG、subreaper、真实父引用与终止通知、退出释放。ARM 计数器换算改用商与余数 | p00 拒绝 GNU fork。rp01 在 wait4(-1,WNOHANG) 后超时，孙进程仍认旧父。rp02 的 adopt、wait、hello、fault 均到达预期状态 |
