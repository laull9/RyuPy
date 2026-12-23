真实原生 ascii 内建独立切面，永久端到端入口 tests/e2e/phase3/stdlib_ascii_builtin.py。
与既有模板 !a 共用真实一次 repr 和完整码点转义；保 ASCII-only 原字符串子类、非ASCII 精确转义，
异常/类型/参数绑定、真实 builtin 载体及遮蔽恢复。原 codec registry 综合入口保持完全不改；
本机制不绕过任何动态文本解释或错误、普通repr调用路径不变。
