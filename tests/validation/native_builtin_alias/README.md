真实普通模块直属绝对 builtins 导入只为源码候选登记，不替换实际模块槽/属性求值。运行时仍由已有 canonical getter 读取共享 builtin，独立 exec/compile 站点以精确对象身份选择已发射正文；重绑对象只收到原始参数。eval 对象只有最终闭图同时含真实 compile 成功登记时才开放。未发现的运行期文本、隐式 frame、provider、class/非普通实例和局部条件导入没有新增权限。

同名真实源码 builtins 与显式导入候选同时出现时，旧 native 模块图尚无 CPython builtin-first 全域证明，当前必须拒绝该产物；不以字典公开 __name__ 判断真实来源。直接模块 setter 不新增权力，回调替换使用已有原生共享 builtin 字典或普通合法模块槽。
