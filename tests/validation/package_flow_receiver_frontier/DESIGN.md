# 普通 Legacy 包仅作为已认证 flow 叶子的接收方（设计，尚未实施）

## 实物先决证据与边界

- 独立 flow/alias 线 aa0328c07a8218249bd24e8e2cc05d8e98d3fd32 /
  tree ee79b6fa7e5e1fa1fc3c1bf7eca177e360034a1d；其直属 lint 等价后继
  d239befa873bc67e9f9042f37caf6f7de31abb0f/tree c20836abc00cdfefe1c91111fc249323392c243d
  的完整门仍在 51489403793。先前普通文件中的动态别名实物门 51484618006、
  51485994672、51487635698 只证明 ModuleFile/Entry，不证明包。
- 独立稳定集成 v17 a2d8d1582d8b7b70895221c136cab08f2a0d49ec/tree
  df47e4c178cf658847b89c4adac596459f5cbf41，含实际硬源包家族 Kind2 与真实相对导入；
  尚未合入该 flow 线。
- 原样双旧矩阵 51489130054（实际 job159120289030 aa0328、159120288470 v17）
  的 14 图在 CPython3.9.25/3.12.13 均逐字等价。两端的三个期望普通包接收冲突
  plain_receiver / nested_receiver / old_flow_receiver 都是真 E0100，未产出 PE/ILC。
  九个有意负边也同样静拒（非运行期拒绝、非 CP 等价）。
- aa0328 **无冲突** no_overlap_control 已真实 native JIT、删除源/build 后 Linux x64
  OneFile 等价，ELF78fbcea55e46…；实际 p init ImportAnnotationFlowStar，
  p.leaf init OpenAnnotationFlowStar/RecordFlowStar；JIT Kind1，AOT Kind0。
  同一旧产品 metadata_plain JIT 等价，但实际 Kind0 OneFile
  f8a9774d89be… 报 AttributeError(NoneType.submodule_search_locations)。
- v17 的同一 metadata_plain 真双 CP/JIT/移动 OneFile 等价，ELF8694b69ba086…，
  p/child 实物 Kind1 JIT、Kind2 ILC，entry Kind0，无 .py/.pyc 物理载荷；
  但 v17 无冲突 flow 也 E0100。因此不能把两独立结果当作已经组合。
- CP 负图的事实：metadata_redirect 真读 other.leaf（19 other False True）；
  path_removed 真缺 p.leaf，失败的 p 缓存清掉、p.initial 保留；cache_alias 真取替代模块
  （19 True False）；child_attach_active 真先让子观察未完成父的原值，随后真实子模块
  挂接和星号公开值替换，模块缓存和同名包属性并非同一事实。保这些原始语义和未证边界。

## 最小可闭合的第一层合同（不扩大既有来源）

1. **先组合后证明。** 以联合后的实际稳定 commit/tree 重新跑上述两旧正控制与三个冲突。
   原 source flow mode/hidden/annotation、旧静态及 facade、Instance/provider 等保持原规则。
   唯一新增角色是某个真实普通 `SourceKind::Package` 的 **接收方**，不是新星号来源。
   任何其名字被任何星号语句请求为来源、旧 facade、Instance/外来/可选/catalog/固定绑定、
   静态 class/类型/异常/descriptor 消费均不选。
2. **真实包图与物理身份。** 复用 v17 已有
   `hard_package_locations::candidates` 的单一真实根、完整硬源、逐级唯一文件及文本、
   非 Registry 冲突、真实 package/ModuleFile 证明；不另以字符串/名称向包授予 authority。
   JIT 使用同一次实际 selected set（当前在 hard_named 分析附近），AOT 只从真正
   `hard_active` 的同一 Kind2 resource plan 中取得 owner/leaf。沿 `plans` 证明全部实际
   Legacy，保 `has_auto_owner`、已显式 resource、旧目录/Instance 验证隔离。
   owner 的实际 `__init__.py` 与 leaf 及所有祖先都必须是真实同一物理图；
   symlink/hardlink、namespace、竞争文件/loader/cache 等不认证。
   第一层可先仅直接相对普通叶子（包深度不限，实际活动父无需另一个未知父初始化），
   跨兄弟/任意层的后续验证应复用真实父链机制，而非仅松绑点分形状或层数。
3. **站点，而非模块白名单。** 每个普通直属 star 站点的实际 raw/level、owner/leaf、模式、
   源文件身份、声明键顺序及真实动态 alias slot 需分别核销，复用
   `FlowAliasSlot` 的实物 import range/shared slot/static consumer/CIL Object 导出证据。
   仅真实唯一直接导入可覆盖；不移除静态身份，不允许旧 explicit/static/facade 混入同槽。
   原无冲突普通包的既有 ImportAnnotationFlowStar 等仍可按原合同执行，包括未获 Kind2
   新权的旧 Kind0；不经过本新增 receiver 收据或借其证明。
4. **运行期实际 authority 与元数据。** 复用 v17
   `PyHardRelativeFromList.ResolvedHardName(get, raw, level)` 的真实 caller getter 与
   警告/异常优先级，匹配这一个已证 star 站点应选的实际 target；不可用静态包字符串
   跳过 `__package__`/`__spec__.parent`/回退。直接明显路径/loader/name/cache 动态修改
   等第一层保守拒绝；外部活写由实际 runtime guard 处理，不假称 CP 等价。
   复用 `PyModuleMetadata.ResourceUnchanged`/`SearchPathUnchanged` 及实际
   `ResourceLocations`/`DefaultSourceAuthority`、`RequireSourceImportPath`/finder
   guards。新收据只绑定实际已注册的 owner 与这个已证明 leaf/祖先及实际 init/get/set，
   不使用 `SealHardNamedSource` 扩权给具名 fromlist，也不替代已有 flow source 收据。
   验证选中当前注册引用/Kind1 或 Kind2 实际位置及缓存真实身份；源不是 package。
   仅实际 active owner(State1) 中执行；未证循环/重入/重复注册/冒名缓存拒绝。
   真冷路径选择和子初始化/挂接需沿已有 `RequireSourceImportPath` 与
   `InitializeRegisteredModule` 交易（或以新的站点限定收据复用
   `ImportHardRelativeTarget` 的实际选中登记、父链、缓存逻辑），不能仅因名称存在
   直接叶缓存返回或调用未知初始化器。最后再次核 target 同一活缓存/注册、source 已
   完整初始化且 `MatchesFlowSource` 与原 flow mode/ledger 相符，公开键前保守地拒
   未证协议突变；随后原 `PublishFlow` 全部活键值核验并按序写真实 setter。
   子模块成功挂接与星号公开值替换均真实，Python 失败前缀和既有失败代际/未知
   callable 保护不放松；正常路径不建立新包发布 ledger 或授予包重新被星号导入权。

## 组合与后继门（尚未运行）

- **组合基线**：精确 combined SHA/tree；重用此目录的 14 原样输入，两旧控制的实际输出
  与生成登记清晰区分。任何意外旧行为改变须先纠正，不从独立结果推断组合。
- **独立候选**：至少 plain/nested/普通 Flow 三个真实 direct-child 接收图、独立没有
  活跃父暴露的 child-attach 实际同名公开键替换图/source failure/cache retry；
  按范围补 actual dynamic caller/path/loader/cache/注册替换等 Runtime 负控制与
  静态 physical/namespace/source/facade/static consumer 负。未证 child_attach_active
  普通重入图仍保守，不把其旧 E0100 当成 runtime 测试。
- **物证**：同一字节两 CP 版本、真实 native JIT、实际 ILC PE 中新站点与 owner/leaf
  绑定、Kind1/Kind2 真 location、raw/level/caller getter、alias Object 同 getter/setter、
  源的旧 mode Open/Record、所有实际导入/挂接/写回顺序。Linux x64 OneFile 删原源码和
  build，仅二进制移动、净 loader/PATH/PYTHON/DOTNET；无 libpython/CPython bridge。
  真实错误前缀、cache 清除与失败/重试、旧无冲突旧 ABI 不受影响。若源边界拒绝只记
  负，不冒 CP 通过。
- **全门**：固定原项目锁与当前稳定保护数；Python 应用或第三方业务不交给 CPython。
  旧 pyparsing 原样包还有真正 static NamedTuple / 布局消费等未证重叠，绝不因这个
  接收方方案开放这些权利。只有未经修改的固定原项目入口完整通过两个模式才计分。
  不改变 default/main/dev；先独立产品验收，由主代理协调后继合并。
