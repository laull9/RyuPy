# 跨普通函数参数的有限源码证明（测试-only，尚无产品实现）

父产品 26ce4538d2ea9278aa7c5ffe794acd6b42e815a4 已经通过实际有限生成器直传compile。
billing/telemetry 原两个独立非包域把真实源 generator 结果经真正普通函数参数传入，
一个返回code再由调用者执行，另一个在桥内compile+eval真实code/独立globals/locals。
保留既有直接编译阳性、实际编译替换/桥替换、生成/桥前缀和异常、真实code对象与namespace。
固定两可执行源码，不能凭等值文本当授权，更不能预运行业务结果。

limits.py 是native-only明确负控：实际stdin相同byte串、公开值slot、动态wrapper/参数、
动态alias改绑及恢复、真实替代compile/wrapper；均保实际效果与参数。
只有经过真实编译器证明的直接调用边及实际wrapper身份/私有source来源才可能签发独立受证核心。
不限于任何第三方包，不扩大现有公开PyFunction签名或默认路径，不提供任意动态文本解释。
