# 终端对象层：独立的私有候选

依赖同级 terminal_size/TerminalProbe.cs。唯一安装位置是 RUNNER_TEMP/B
中的 f4cfa74 归档；限定 Linux x86-64 glibc。overlay 修改前后都校验整个
RyuPy.Runtime 的 Git 树。不能将这里的测试 DLL 或 CLI 发布到默认路径。

- 真 PyTuple 派生实例、独立原生类型、不可写字段、构造、切片、哈希、repr、
  __reduce__、类/实例身份与 tuple 祖先；3.12 对照含 __match_args__。
  不宣称完整 CP structseq 描述符反射、子类化、序列化或递归 repr。
- 只有真实绑定 Console.OpenStandardOutput() 的原始 sys.__stdout__ 实例
  允许本次私有 fileno；虚构同名包装不接受。测试用高层函数直接注入 Linux
  查询委托而非公开 os.get_terminal_size，不承诺重绑底层函数；防止对照臂
  变成公开平台支持。在有真实查询的分支，非标准 fd 明确拒绝。
  未支持 Windows、Darwin、任意 fd、二进制缓冲区或 TextIOWrapper 构造。
- 独立 CLR 由 Program.cs 比较额外错误类别和实例协议。hosted.py 单独运行
  真实 CPython 3.12.13、--native run 和搬迁后 OneFile：stdin 固定为
  81×19 的另一 PTY；stdout 为真实 PTY 或管道，stderr 作为观测通道。
  单文件只复制公开入口，删除输入和构建树再运行，空 PATH、独立 cwd/缓存。
- 本实验不是 Click --help 通过证明，也不是默认 API。CP3.9 及全部回退
  对照另见 terminal_size/verify.py，两个版本零维语义不得混同。

补充基线：A 保留相同冻结归档的未注入 runtime。最小入口经 CP 正常，
A 的 JIT 与搬迁 OneFile 均须精准复现第 3 行缺少 get_terminal_size，
不能把其它报错当作负控。B 的十组原始输入与检查独立保留。结果仅指私有实验。

本地 CP3.12.13 与私有 CLR 另测双 PTY 和管道重定向，未覆盖真实 CLI：
只更换 stdout 不影响查询；给 __stdout__ 绑定普通用户对象且 fileno()
返回 0 或 2，均能读取对应的 81×19 或 99×58（管道则用 fallback）。
两个明确差异：删除 __stdout__ 时 CP 成功并回退，本运行时现有模块删除
限制抛 NotImplementedError；将原生 stderr 本身赋给 __stdout__ 且 fd 2
是终端时，CP 返回 fd 2 尺寸，本实验因该对象没有 fileno 而静默回退。
后者不是显式拒绝，不计为兼容。
