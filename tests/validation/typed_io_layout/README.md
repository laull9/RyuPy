# 真实原生类型与启动期编解码接口（隔离实验）

这是手动的 Linux x86-64 验收门，不是产品入口。要求 .NET SDK 10.0.404、gcc、git、可用的 NuGet 包、同树 CLI、PBS 3.12.13+20260807 常规 GIL 发行和锁定的 Click 8.1.7 源码发行包。仅使用可信测试输入和全新的仓库外工作目录。参考命令：

```sh
export DOTNET_ROOT=/path/to/dotnet
lab="$PWD/tests/validation/typed_io_layout"
bash "$lab/build.sh" /path/to/ryupy /path/to/python /path/to/click-8.1.7.tar.gz /tmp/io-lab
cd /tmp/io-lab
/path/to/python/bin/python3.12 -BS "$lab/native.py" /path/to/ryupy /path/to/python /path/to/click-8.1.7.tar.gz
```

- 先核对原始 sdist、入口和 libpython 哈希。两份应用均从原始包导入；上游源码不裁剪、不改写。CP 正常输出与独立 code 对象跟踪逐字节相同后，再验证编译产物。静态 source plan 本身不证明执行。
- 默认入口应在原始普通基类守卫失败。D、E 仅安装跨域类桥；托管标准库提供 io/codecs/typing，不安装 Python 模块提供器。原项目不用 bytes 候选。实例化真实包装器时，只有临时副本应用现有 bytesio_foreign 的一个 Runtime hunk；原 Runtime 写入失败用作反例。
- C 边界仅冻结受支持版本已加载的真实类型和引导期缓存的 UTF-8 CodecInfo。只返回新引用，宿主关闭前清理。冷编码与未知编码拒绝是明确的未支持行为；raw-control 仅供反例说明原始 lookup 可动态加载 Python。
- D 先装桥，所有辅助调用都走 PythonCall。E 在审计已开启后、装桥前注册托管标准库，固定引导管理只取得 GIL 租约，不改变普通用户回调的调用合同。比较空载和真实项目的启动帧全表、模块路径、阶段计数、剩余运行帧和关闭状态。
- 测试专用 Runtime 在 PushFrameCore 额外记录 CLR 当前调用栈，保留 PE、方法令牌、IL 哈希和偏移。只统计同名正文非跳板；与 CP 记录和不带观察器的 Release 输出分开核验。不同构建的函数令牌可能不同，不能把空 MVID 当作证据。
- 可选 NativeAOT 步骤先以同一 CLI 和源码重新生成 standalone PE。快速门在独立进程禁用动态代码，确认普通 JIT PE 遇到受限 ABC 守卫，而具有兄弟菱形凭据的 AOT PE 成功；每次加载核对程序集实际路径，避免同名 DLL 抢先；静态引用 AOT PE 并验证 ILC 响应文件，二进制在中文及空格路径内与独立相对路径 PBS 库一同移动。不代表产品 OneFile、任意编码或全包兼容。原始 TextIOWrapper 仍可接受任意编码，返回的 CodecInfo 仍可触达 Python 对象；本门只证明固定输入，不构成生产授权。启动和运行钩子覆盖均不完整。

## 交付边界

本门只接受固定输入。正式 CI 应从受信任发行渠道独立锁定 Linux 镜像、SDK、ILCompiler、gcc、PBS 安装归档与元数据、Click sdist、CLI 源树和产物摘要，拒绝歪 PE、额外路径、符号替换、未关闭宿主，以及解释器审计漏报。手动验证中的二进制哈希不等价于上游发行证明。

产品若接入，需要独立的版本化符号策略和生命周期合同。原生 getter、描述符、weakref 释放、GC 或异常清理均可能触发用户对象；本实验不授权旁路这些回调。应覆盖外来多继承镜像、注册回滚、弱引用和源码剥离后的 traceback/get_source 语义，并验证 payload 与解包后均不含用户 .py/.pyc 副本。不能仅依据未出现运行帧或删除输入目录声称无源码。

## 只读 Linux 验收

`typed-io-layout.yml` 仅在独立手动任务或 WIP 上本门的文件改变时运行，工作流只有 contents: read。全新宿主从同一提交构建 CLI；以仓库的 `ci_prepare_portable.request` 和 `cpython_portable.prepare` 做官方冷启动，解压前核验安装、元数据归档各自上游 SHA-256，使用 prepare 的返回路径，不搜索系统 Python 或猜测缓存位置。GitHub 令牌仅传给发行准备步骤。SDK 和编译器分别锁为 10.0.404、10.0.15，专用宿主从按哈希固定的六个 NuGet 包独立恢复，不替换 SDK 任务或复制机器上的动态库。

在上述本机命令中执行 `native.py` 前，另设 `export IO_FEED=/path/to/new-feed` 并执行 `/path/to/python/bin/python3.12 -IBS "$lab/locked.py" feed`，该目录必须不存在。工作流同时保留同树源、真实 CLI 与各 DLL 的摘要，先以产品 CLI 真正发布 standalone，再以其保留的 PE 做实验宿主的静态引用。产品 standalone 的编译本身不代表其默认入口已能运行该样例。实验宿主只验证两份程序，不替代默认 CLI、OneFile 或生产授权。

原版入口 30 字节基线与额外 104 字节实例分开核验；长度只是输入漂移守卫，结果按本次 CP 字节判定。额外负例包括错误的真实 JIT/异程序 PE、预加载同名程序集、接口关闭、篡改审计副本中的库路径、未关闭状态、引用计数及覆盖错误。篡改的是单独的报告副本，不冒充真实泄漏。正式通过仍须保留同一提交的 Actions 结果，之前的本机试验不算通过。

## 真 CLI 的独立实验开关

此处不再用实验宿主。标准构建不公开开关。Linux x86-64 的 **特性构建** 仍须显式请求
`--native --experimental-native-text-abi`。示例（全新目录；使用上面锁定的 PBS、ILC 和源码发行）：

```sh
export PATH="$IO_PBS/bin:$PATH" DOTNET_ROOT=/path/to/dotnet
cargo build --locked -p ryupy-cli --features native-text-abi
cli="$PWD/target/debug/ryupy"
py="$IO_PBS/bin/python3.12"
lab="$PWD/tests/validation/typed_io_layout"
work="$(mktemp -d)"
cc -O2 -Wall -Wextra -Werror -UNDEBUG -I"$IO_PBS/include/python3.12" -I"$IO_PBS/include" \
   -Iruntime/RyuPy.CPython/native "$lab/check_typed.c" -L"$IO_PBS/lib" \
   -Wl,-rpath,"$IO_PBS/lib" -lpython3.12 -o "$work/check_typed"
"$work/check_typed" "$IO_PBS"
"$py" -BS "$lab/product.py" "$cli" "$SDIST" "$work/jit"
"$py" -BS "$lab/limitations.py" "$cli" "$work/known"
for mode in standalone onefile; do
   "$py" -BS "$lab/product_aot.py" "$cli" "$SDIST" "$work/$mode" "$mode"
done
```

- 普通原生图完成后才附加类型化的两个接口。不按库名选择，不执行包委派；
  `io`、`codecs` 等模块仍由托管标准库注册。独立入口只接受 schema 3，拒绝额外模块、
  可变搜索路径、schema 2 静态导入门和 `--omit-compiled-sources`；不能互相借权。
  受控输入按当前原生图不随包带应用/第三方 .py 或 .pyc，但仍保留三个启动编码源、
  libpython 和私有 shim。没有验证源码反射，也不能宣称不含嵌入源码片段。
- 固定发行并在用户入口前核验 C 模块、方法表、类型所属模块、别名、编码缓存及七个字段；
  GIL 下只取真实对象新引用，不解锁任意编码查找。真实 C 布局和 CodecInfo 对象
  可达的其他方法、描述符及回调并不受此门完整覆盖。这不是安全沙箱。
- 独立反例：托管 `sys.stdout` 不具备 C 实例布局，类型与新授权的 `io.TextIOWrapper`
  不同，不能伪造。后续须独立验证原生资源、缓冲、重定向、关闭、回调和异常顺序。
  冷编码拒绝和类型不等均为已知不兼容。30 字节入口不使用额外 bytes 桥。
- 目录和单文件分别发射，校验实际 ILC 路径、输入摘要与来源。先删输入和构建树，
  再在中文空格路径分别运行普通和带审计版本；单文件还检查临时展开位置和清理。
  跟踪不完整，运行帧为零不等于零解释器依赖，不能由此声称全包或默认通过。
