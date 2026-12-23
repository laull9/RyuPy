# Mapping 原生定义：隔离的来源和布局探针

不进入产品编译器、运行时项目或项目分数。没有开放任何 ABC、MI、动态 class 或 provider。上游源码仅在临时目录中使用。

从干净的 Linux x64 检出运行，使用 CPython 3.12.13、.NET 10 SDK 和 tests/projects/lock.tsv 的 NetworkX 3.3 sdist：

    "$PYTHON" -IBS tests/projects/probes/nx_mapping/run.py "$PWD" "$SDIST"

1. coreviews_ab.py 通过既有 audit_sources 验证全部文件，核对原包导入位置。原包与独立的原文 coreviews.py 都用真实方法；含嵌套、覆盖、过滤闭包和活动集合变化。可单独向此脚本两个位置参数追加两份 Release CLI 做原生前后差分，先测 JIT 双 PIC，再测删除输入的 OneFile 搬迁。前一份可以失败，最后一份必须通过；此模块不等于项目入口。
2. freeze.py 在固定文件之外单测不同命名和拒绝形态；只有字节认证的源文件走代码生成。规划仅处理一次绝对直接导入、模块直接类、确定单基与三态 slots，排除类体动态求值和自定义 new；按 UTF-8 字节区间与原定义顺序绑定直接父序号，不按同名代替祖先。
3. run.py 在临时副本的 Runtime.Tests 项目中加入两个测试文件并生成静态 C# 调用。MappingLayout 检查实际 CompiledCodeSource、每次执行的 ModuleExecutionSource、精确私有 Mapping 根或同次已完成的父引用，核对 descriptor、顺序和单次终结。全部 11 个布局刻意保持抽象，未生成或替换上游方法。仅另一组独立合成方法测试真实 get、覆盖和实例槽读写。此处为 Roslyn 编译的布局 ABI，不是 RyuPy 生成的项目，更不能证明 NativeAOT。
4. 加 --rust 仅在另一个临时副本插入 cfg(test) 模块；需预装可信 Rust 和仓库依赖。用真实普通流水线链接未改动 coreviews.py，检查入口块的全局来源、单父关系、slots、终结及发布，拒绝替换父引用和丢失/重复终结。然后请求 source CIL 发射；另要求当前 AOT 仍由普通 C3 E0100 拒绝。不分析其他 CFG 和所有全局写入，不能据此改变准入。若优化后形式不符，应保留失败，不降级为未优化形状。

产品合同须由导入图证实 canonical collections.abc 后由 HIR 赋予 ClassId 非伪造位置身份，沿原 MIR 基表达式、真实方法体和 finalizer 传递；所有控制流均在成功终结后才发布，运行时复核本次执行的根与父身份。测试数据不应作为生产输入。替换型 dataclass 和真正的多基仍为独立限制。
