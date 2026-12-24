# 普通链接类缓存字典边界

源文件必须保留其实际执行顺序。 `cached_dictionary_controls.py::graph(case)`
返回完整硬源码文件名与内容。将它们写入独立目录，以默认
`ryupy --native run entry.py`、`ryupy --native build entry.py --onefile -o out` 验证；
对实际生成的 OneFile 校验原 ILC 引用、删除源与构建目录，仅搬迁 launcher 后执行。
CP 差分用 3.9.25 与 3.12.13 的原输入。

- 正回归在 `tests/e2e/phase3/m3_13_ordinary_mi_cached_entry.py` 与
  `tests/cases/ordinary_mi_cached_dictionary/`：Entry/硬源码 DAG、逆序、
  独立同名缓存、普通父混合、标量重绑/删除/恢复原规范描述符。
- `parent_pollution`：CP/JIT 允许普通父后置 `__slots__=()`；NativeAOT 中现存实例、
  PIC 调用、保存的绑定方法、保存的描述符直接调用、新构造等实际八条消费及写入明确拒绝；
  删除该元数据后原对象和缓存仍恢复。不是 CP 字节等价。
- `late_protocol`：已签发缓存类自身结构元数据和新未签发缓存描述符的后置写拒绝，旧缓存不改变。
- `descriptor_hard_dag`、`empty_slots`、`fake_descriptor`：原静态 E0100，无 PE/ILC。
- `mixed_reflected`：独立缓存类与真实反射类均先成功构造并拥有实际字典；
  组合派生仍明确拒绝，不把两个布局凭据合并。
- `homonym_owner`：同名异源对象实际运行，但链接派生仍明确拒绝。
  `homonym_owner_postcapture` 进一步冻结已执行的槽重绑与实际 from 捕获前缀
  `rewritten True False`、`captured True ['decoy'] ['root']`；之后仅原链接身份错误，
  不能把 CP 成功的派生计入 NativeAOT 兼容性。

真实专项原始 CI：51556963387（旧诊断），51562134053（新核心及旧边界），
51564120397（混合布局通过、同名源检查器错误要求不存在的栈，保留原红记录），
51565126150（同名源实际槽替换与捕获精确补证）。不依赖包名，不声称任意描述符或用户 setter 支持。
