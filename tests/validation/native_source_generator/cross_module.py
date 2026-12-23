# native-only：非入口普通模块无证canonical拒绝，但真实生成器及替换compile均按原执行。
import foreign_builder

def replacement(source, filename, mode):
    return (source, filename, mode)

try:
    foreign_builder.issue(compile)
except NotImplementedError:
    assert foreign_builder.events == ["project"]
    print("cross module refused", foreign_builder.events)
else:
    raise AssertionError("ordinary import source received entry authority")
source, filename, mode = foreign_builder.issue(replacement)
assert source.startswith("def project") and filename == "foreign.generated.py" and mode == "exec"
assert foreign_builder.events == ["project","project"]
print("cross module replacement", filename, mode, foreign_builder.events)
