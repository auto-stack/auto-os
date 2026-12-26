# V-02 原生程序监督

`supervise.c` 只依赖 Linux x86_64 系统调用。父进程在 `/tmp` 独占创建两个文件并立即 unlink，保留两个独立的打开句柄。子进程用 dup2 重定向 fd 1 和 2，再执行冻结的 `/bin/hello-ac.elf`。父进程只等待该 PID，按偏移读到 EOF，向串口报告两流的原始十六进制和 wait4 状态字。程序不从串口反推子进程输出。

## 单独构建

在新的 Linux 工作目录执行。将 `src` 指向本目录。来宾用静态 PIE，`readelf` 应显示无 INTERP、无重定位。用原路径安装已校验的 `hello-ac.elf`，将监督程序与反例分别安装到来宾的 `/bin`。

```bash
set -eu
flags='-std=c11 -Wall -Wextra -Werror -Os -ffreestanding -fno-stack-protector -fPIE -static-pie -nostdlib -mgeneral-regs-only -fno-asynchronous-unwind-tables -Wl,--build-id=none'
gcc $flags "$src/supervise.c" -o supervise
readelf -lWr supervise
for test in extra stderr exit7 group7 fault; do
    gcc -nostdlib -static-pie -Wl,--build-id=none "-D${test^^}" "$src/negative.S" -o "$test"
    gcc $flags "-DPROGRAM=\"/bin/$test\"" "$src/supervise.c" -o "check-$test"
done
gcc $flags '-DCAPTURE_DIR="."' '-DPROGRAM="./child"' "$src/supervise.c" -o local-check
```

## Linux 对照

在上述独立目录运行，`elf` 指向只读原件。每个子进程使用单独的工作目录。禁止将反例放到原件路径。

```bash
set -eu
ulimit -c 0
echo "11877c66cd142f0a19acb49972f08d88a4d2d585796fabbd8f09d9cce7348bd8  $elf" | sha256sum -c -
for test in hello extra stderr exit7 group7 fault; do
    mkdir "run-$test"
    file=$test
    expected=1
    if [ "$test" = hello ]; then file=$elf; expected=0; fi
    install -m755 "$file" "run-$test/child"
    code=0
    (cd "run-$test" && ../local-check) || code=$?
    test "$code" = "$expected"
done
```

## 来宾判读

每例独立启动。正例用 `ROOTPROC=/bin/supervise`。原件 SHA-256 必须吻合，监督程序退出 0，串口完整行应为以下格式，其中 PID 取自本次 fork。

```text
OS127_NATIVE pid=42 wait_status=0 rc=0 signal=0 stdout_hex=48656c6c6f2c20776f726c64210a stderr_hex= matched=1
```

`matched` 只比较两流和原始状态字。必须另查同轮 debugcon 的 fork、execve 路径及原件正常调用 `exit_group(0)`，拒绝异常终止。上游 `linux-object/src/thread.rs` 的 `exit_linux` 忽略退出值，最后一个线程消失时 `zircon-object/src/task/process.rs` 的 `terminate` 可能将故障记成 0。`rc` 和 `signal` 按 Linux wait 状态字解释，遇到上游直接写入退出码时以 `wait_status` 原值定位差异。

反例使用 `ROOTPROC=/bin/check-<名称>`，都先写对 14 字节。每例应有 `matched=0`、监督退出 1。若故障被内核记成 0，记录该失败并保留日志。监督自身报错、缺记录、超时均不能充当成功拒绝反例。

| 名称 | Linux 预期差异 |
| --- | --- |
| extra | stdout 末尾多一个 `00` |
| stderr | stderr 为 `48` |
| exit7 | exit(7)，wait_status 为 1792 |
| group7 | exit_group(7)，wait_status 为 1792 |
| fault | UD2 触发 SIGILL，signal 为 4，rc 为 -1 |
