# 共同 Runtime 资产的独立未计时资格

原 51476348212 严格因为实际 ILC Runtime DLL SHA 不同失败，不重跑、不重计分。51479223512
真实重现两 DLL SHA，确认同 runtime source tree、方法签名/IL 却有不同版本、MVID、embedded PDB 文档路径与 SourceLink。
本候选只隔离编译器生成代码，使用现有 `RYUPY_RUNTIME_DIR` 明确开发覆盖；不改变任一原产品或默认 Runtime，实际
release CLI 仍分别按默认配置构建。以旧产品真实嵌入的完整九文件组为内容寻址资产，记录每文件 SHA、原 product commit、
实际相同 runtime subtree、SDK、两臂默认内嵌组与 CLI SHA。资产只读，实际编译后逐项复核未变。

原自然 calls.py/identity 仍双固定 CP 与真实默认 JIT、实际覆盖 JIT；原 repeats 1/2/3 实际外部 argv 与双 CP。
两臂三产物各真实 ILC rsp/PE 引用同 asset Runtime SHA（并检查引用的已知公共资产文件），真实删源码/构建目录搬迁
OneFile，隔离 cwd、环境，无 RYUPY_RUNTIME_DIR 的实际运行、两个 loader，无 Python/托管宿主；保护实际 hot CIL
直接叶调用/新guard/无数组或装箱指令。这里没有计时、GC分配测量或默认性能结论，只建立新的独立实验资格。
