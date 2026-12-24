# 静态原生注册根独立试点

- 状态：实验待实际门，不改默认，不删除发布资产，不是真单体。
- 固定完全验收基线 v17 a2d8d1582d8b7b70895221c136cab08f2a0d49ec / tree df47e4c178cf658847b89c4adac596459f5cbf41。
- 真实 v16 Sorted 原始业务 link 审计 51487085932/job159113488592：实际 ILC 181refs，真实 object 62,419,562B；实际配对最终ELF/.dbg匹配条目 sqlite_runtime210 / SQLitePCL906 / resolver10、相关 relocation 394/1478/16。非函数执行次数或完整闭包证明。独立 SDK NuGet真实6包 contentHash/whole archive hash分别核；2.1.13同还原 SQLite 包只有 browser-wasm .a，目标Linux/macOS/Win对应动态库；无同RID官方静态ABI证明。保全部动态库/NOTICE，拒 strict single。

显式实验入口（实现与默认入口完全独立）：
`ryupy --native --mode standalone --experimental-closed-native-registration main.py`

首切只支持一个实际硬源Entry、无provider/候选/额外源码根/绑定/数据/其它执行实验。只有 Core 或 Core+Math，允许普通顶层无注解/无默认/无闭包函数、直调已证身份、数值/字符串/布尔/None、列表/tuple与下标、简单循环/条件；禁止多模块、模块反射/状态观察/自定义导入、属性与别名写入、动态调用未知值、外部IO、资源及SQLite等。显式普通 math 需实际唯一 resolver 无本地源码遮蔽，MIR真实唯一常量 ImportModule 后再核；未知而非假定无依赖。所有分支扫描，现有真实 HIR builtin 表保守排除 builtin/函数/Math 原对象作为普通值、绑定阴影；实际最终MIR runtime operations独立有限允许列表。只是编译入口根选择，非沙箱、非完整动态执行证明。拒绝的项目仍使用原正常模式。

生成新的 CIL private 静态 wrapper 逐个直接 MethodRef，原 Main try/EH/退出域完全保留；不使用运行期 bitmask 分派。新 Core sys路径不调用 SQLite resolver，独立 Core builtins/Math registrar；仅新Fresh入口单次、完成封口；重复/混合已有registry、provider/候选状态不得授予权威。原 Initialize/Register/InitializeCompiledBase 保原顺序和签名。真实 plan 进入现有 manifest 的显式 compiler.options 扩展，动态闭包/保留证明字段仍 false。普通 manifest SHA 空字段与 ADR-0182 不变。

预先固定两个现有独立算法程序 sieve.py（布尔列表）+bigint.py（大整数计算），不是复杂第三方项目；原 mandelbrot 注解元数据超限故本轮不准入。math 单源通用控制。真实原 v17/新显式新入口/普通default，双CP、真实PE根/EH、实际ILC object/最终配对ELF符号/reloc及真实目录搬迁相等，必须保原所有SDK资产/许可证。动态算名/别名/本地阴影/资源/文件/sizeof状态观察/SQLite/provider等真实负控。若实际图仍保SQLite根，明确未完成，不能通过删库伪造静态。仅该实验通过后研究一般多模块实际硬图与 native capability dependencies。无速度、RSS 或用户正式部署声称。

原实物门51491247765/job159127363752 已过 fmt/构建、11独立宿主、22负控及 stock sieve；新域拒绝实际 MakeFunction 的每参数 CLR Null 占位。根据 expr_builder/build_decorators 与 validate 参数合同，后续仅认可真实同 source owner FnId、逐槽无 HasDefault、全 Null 且无 env/instance_module 的函数工厂。续轮只候选三独立实物，未通过逐项保红并后续正式同条件 stock/default 比对尚待，不重复先前已验 stock。

## 实际残余与本轮结构分离

23abadbf…/51492754822 三候选真新PE/实际AOT/整树搬迁输出正确（sieve 7B、bigint41B、Math12B），24负控及11宿主通过。SQLitePCL/resolver/resource匹配均0，但SQLite implementation group剩2符号/4 relocation，原全0门仍红。原artifact17728739640经51493923199只读官方GitHub Actions来源与digest复核：三个实际 object/final的两条分别为 PySqlite___cctor (0xae B) 和其 _lsda0 异常表；原4 reloc均对应这两者。源 PyExceptionMatch.cctor 无条件遍历 PySqlite.Errors, 而该provider实现唯一静态字段即10项 DBAPI错误类别数组。将同一有序纯taxonomy移到已拥有对应父关系的 PyExceptionHierarchy，matcher和真实provider共同读；不改 PySqliteError、Factories、SQL/类型/父关系/动态catch逻辑。实际同条件stock/default/new三原入口/真实普通SQLite taxonomy与原DBAPI对照，core matcher对象disassembly/reloc和旧root重新核验。原全0要求不变，原全部SDK资产/NOTICE保留。

同条件九个原三输入实物 ac4a4fe…/51497294060 全部真 dualCP/stock/new/default 源删搬迁、PE、object/final paired，closed SQLite runtime/PCL/resolver/resources 0，旧默认208/906/10/23与stock210/906/10/23；纯异常CLR family保留，所有SDK资产、NOTICE完整一致。实际 managed matcher.cctor IL@3319 旧ldsfld PySqlite.Errors→新call PyExceptionHierarchy.get_DbApiExceptionNames。两普通SQLite全10分类/真实DB动作 stock/new另双CP555B通过；原DBAPI自身版本差异（51499893197）3.9 line46多语句抛未捕获sqlite3.Warning exit1/296B，3.12 exit0/364B。该原fixture只以项目3.12标准等值并明列3.9不等价。独立合成PE/GNU object dryrun51497781664确证wide reloc可能内联，故只用实际method nm精确地址范围的窄objdump -dr补一原sieve旧/new/default matcher、DBAPI真实原普通双臂；不重复九+二保真实原成果。保持原全0严格门。

## 有限多硬源扩展（独立实验；非完整包或真单体）
基于此前完整验收的 `92dbd593.../0ab580ab...`。同一显式试点参数、单用户源码根、flat acyclic hard graph（最多256模块）；只准无别名、无重复的顶层普通import、本地实际源码函数直接调用与既有Core/Math注册根。初切不准包、from、反射、动态import、文件/资源/外部provider/分发元数据、任意默认/装饰器/回调；未知拒显式试点，普通旧ABI不变。Schema2 source_graph记录真实source owner/逻辑路径、实际解析字节SHA、链接函数区间及import边；manifest不签发运行时权力，runtime_dependency_closure_proven与产物完整动态闭包仍false。完整SDK资产/SQLite原生库/NOTICE一律保留。

实际源码与链接证据：51500697269原锁Tomli/wcwidth，51506010843实际5/7硬源链接、51506578702其自有原实际MIR只读，51509026222精确guard上下文确认wcwidth的backports fallback是try ImportError，非语言版本。原colorsys整源码不按包名特化；原广泛API消费者的任意callback/alias/StarArg等未证拒绝，独立direct消费者不代表整包。

81a694f6开发门四个正例真拒：实际Legacy import槽编译器CLR Null前言未证。80988065仅module initializer entry连续一次Null占位、真实CodeSource→ModuleExecutionSourceWithCode→TracePushWithOrigin及每槽唯一后续发布；10真实linked mutation真拒，实际模块sieve生成后旧开发harness猜manifest文件名错，未搬迁。另test-only 51509653287真实三变异确证当时的stable槽自复制和重复MakeFunction公私不同对象均漏。8ecb85fb开发门严格FreshImport/FreshFunction区别稳定Module/Callable，实际同basic block前序origin及未覆盖Use、唯一真实def/public-private发布；15真实mutation（含三旧漏→拒、同块copy正及覆盖负），workspace release clippy -D warnings 与四实际目录build/删源搬迁dual CP等值：sieve12B、bigint75B、完整原colorsys源码独立direct六API消费者627B、三节点Math25B，schema2真实边/range/SHA；9负控。开发门scratch机械fmt，不是最终全量资格。原默认/全部旧首切、实际PE/ILC/两次独立loader运行、完整资产、失败保旧产品、原复杂包普通执行 vs strict拒、标准make check另行精确验收。无速度/RSS/true-single claim。
