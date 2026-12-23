# 双 CP 执行表达式；旧 CLI 能发布，旧 ELF 实际在 compile 点拒绝。
source="quote * multiplier + adjustment"
g={"__builtins__":{},"quote":11,"multiplier":5,"adjustment":3}
try:
    code=compile("quote * multiplier + adjustment","pricing-rule.py","eval")
except NotImplementedError:
    print("old refused")
else:
    print("formula",eval(code,g),sorted(g))
