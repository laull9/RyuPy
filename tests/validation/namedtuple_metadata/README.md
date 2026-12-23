# 只读具名元组元数据试验（非产品）

此目录不直接参与构建。只允许在独立干净的 git worktree 运行
`python -IBS tests/validation/namedtuple_metadata/overlay.py apply`。
它先执行有源码哈希锁的原 display 层，再在临时副本添加有限规则与测试。
`overlay.py verify` 重查五个产品文件和两个测试文件，勿先 git add。
旧 display 层的源文件、旧独立拒绝门和默认 Runtime 都没变。
只在组合测试副本中把旧只读属性负例换成带 setter 的拒绝，
只读正例、同名非属性、伪描述符、字段和协议反例单独验证。

仅 typed NamedTuple 类体在发布时接收确切 `__version__` 或 `__author__`，
且值须为 sealed PyProperty + sealed PyFunction getter、无 super、无 setter/deleter。
不是通用 dunder 规则；既有普通成员、字段、方法、保留键、类修改和派生守卫不变。
不读取属性、不缓存值、不丢弃描述符身份，实例显式读取仍按原绑定执行。
passive.py 只说明两个 CP 版本中抽查的协议不触发 getter，不是所有 Python 行为保证。
CP 派生类和自定义 property 可回调；本实验仍拒绝这些布局，不以错误的绑定替代。
display 原有 writer 等差异不在这里修复或计为通过。

## 复验

- `check.py --python ABS_31213 --older ABS_3925 --archive ABS_SDIST --evidence ABS_NEW_DIR`
  只做 CP。归档及相邻已解压树沿用 namedtuple_prefix 的布局；
  也可省略 archive 走原锁下载。CP 侧完整原包、原入口与五段字节前缀分开。
  额外对五段记录真实函数代码、全局对象和 receiver 身份，未改动任何前缀或入口。
- WIP 专用只读工作流先构建未改 stock CLI，`--arm stock --tools ABS_TOOLS` 要求原
  105 匹配、原 115 确切 line 99 拒绝。再在独立副本运行 overlay、xUnit、分别构建无探针
  trial 与 CilEntryProbe=true 的 probe CLI，分开 target 与空运行缓存，核对内嵌 DLL 字节。
- `--arm candidate --tools ABS_TOOLS` 要求两个 JIT 独立见证、五段三流匹配；
  probe 还要求模块、文件、函数、首行与 CP 顺序一致。trial 编译原 128 单文件，
  核对 ILC 引用和静态入口，检查目录未附 Python/DLL/解释器文件和两个 ELF 无整段明文，
  删除构建、入口和前缀，清空路径、中文空格下执行两次。该检查不证明内存或压缩件无源。
  不从 JIT 推断 ELF 入口次数，不宣称整包通过、当前版本首阻断或性能改善。
