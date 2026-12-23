# Linux x64 终端尺寸私有对照

仅 Debian/Ubuntu x86-64 glibc 实验。这里不是注册新模块，不调用项目 JIT 或 AOT。
在本目录用 .NET 10 和两个普通 GIL 解释器运行：

    dotnet build Probe.csproj -c Release
    /absolute/python3.12 -EBS verify.py /absolute/python3.9 /absolute/python3.12 /absolute/dotnet

解释器固定 3.9.25、3.12.13。每版 101 个独立输入，各跑真正 CP 与 .NET
子进程，stdin 为 81×19 的独立 PTY；stdout 为 pipe 或指定尺寸的另一
PTY。结果走 stderr。只对比值、顺序及异常类别，低层 pipe 另对比 ENOTTY。
不是运行时延迟或吞吐测试。

* CP 路径使用真实 os.terminal_size（检查 tuple 身份、字段及顺序）、
  shutil.get_terminal_size，raw 为 os.get_terminal_size；absent 只在独立
  CP 子进程删除低层入口，检查是否短路。CLR 路径用实际 Linux TIOCGWINSZ，
  .NET 私有 Dimensions 只是观测结果，禁止作为 Python 类型或 API 发布。
* 原生标准流尚无 fileno，故显式安装受控描述符对象到 sys.__stdout__；
  Python natural 组保留原始 __stdout__，CLR natural 组仍显式配置 fd 1。
  sys.stdout 放入触发即报错的对象，stdin 不是默认终端。
  Python 的 closed、oserror 使用真实已关闭文件及 StringIO.fileno；
  CLR 故障组对应明确的 ValueError/OSError，不能据此声明公开流已支持。
* 分维度读取环境，含 Unicode 十进制、下划线、大整数、缺项、动态重绑及异常。
  两维正数时不查流也不检查 fallback。pipe、缺方法或流不可用时先完整取
  fallback；3.12.13 在尺寸为假时继续按下标补该维，3.9.25 保留原值。
  这不是生产按目标版本自动切换。
* 本机校验摘要：3.9.25 41544efddc37ad605829fe7cd0358ca2b5daaa4b7275c0f653c29c7773d49298，
  3.12.13 fdb2d228894565afb4edf2525c59420ac8d9844d24fc9a5cfc19f4c01be97a57。
  只适用于上述受控环境，不据此推断 macOS/Windows、其他 fd/异常协议、
  默认 Click 或 --help 已通过。
