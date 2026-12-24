# 原生 warnings.filterwarnings 有限合同（独立候选，2026-12-24）

源级候选：`94ec41bd9144b4470a580f7ca6b2046d8ad16812`（实际父 `8594af279030a76dbfd9000509df6734b2f4427f` 的独立后继）。本记录只说明实物以及范围，不把它当作整个 warnings、Markdown CLI、主分支或固定项目集的验收。

- 保留唯一实际过滤规则列表、原 simplefilter/default 精确模块过滤、真实 caller/环境去重和 catch_warnings。新非空消息以原生 re.I 规则从头匹配，模块正则按实际默认 flags 从头匹配；规则求值依消息、模块、类别、行顺序。
- 直接复用真实登记的 re.compile 及实际 Pattern，检查实际 native 登记/缓存对象、函数签名与默认值。重复规则按实际模式及 flags 去重、插入/append 后使原 registry 失效。两个模式皆空不导入 re。无额外正则实现或公开快照。
- 只支持既有普通载体、原生规则和正则资源限额；未知/替换 re.compile、变更所需 re.I 或实际私有后端、异域直接参数、未知复合 action、字符串派生/超范围 lineno 明确拒绝。逐参数按原验证顺序，append 的外来载体在合法正则准备之后、求真之前拒绝；旧 simplefilter 不改。未支持公开 filters 列表/任意自定义匹配器、showwarning 替换、logging.captureWarnings 或其它未证 warning 接口。
- 实物对照：旧 v31 run `51604698642`，JIT/源码移除后搬迁 Linux x64 standalone 均仅 4/15 双 CP。候选 run `51608809912`（job `159515619697`）：CPython 3.9.25/3.12.13 的 15 个相同原始场景彼此严格一致；JIT 和真实搬迁独立可执行文件分别 12/15 严格相同，其中 8 个新增匹配范围，2 个改绑边界明确拒，1 个旧 public filters 缺失边界保持。真 PE/ILC 与加载审计未使用 CPython/CoreCLR 应用执行；573/1 历史跳过/0 邻组 managed，包括 5 个新实际守卫，外部载体仅使用本地惰性测试哨兵、零协议调用，不安装 provider。完整 `make check` 和固定项目集须另验。

永久原测试输入位于 `tests/fixtures/native_warning_filter/`，与两次对照的确切 Git blobs 相同，未提交输出或生成 golden。以指定 CPython 即时生成输出并比较：
- 正例 `old-default old-order old-registry old-re patterns module-case line order purge invalid message-object empty-rebound`。
- 保留拒绝 `rebound rebound-flag public-filters`（最后一项旧 AttributeError）；不在此将这些负控计入 CP 兼容。

实物复验使用同一个原测试入口，传相应 mode 参数，源删除和搬迁前先验证实际原生产物/程序集及输入身份。不修改测试以绕过旧未支持项。
