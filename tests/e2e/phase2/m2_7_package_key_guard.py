# 导入重试分别经历未绑定、部分发布、删除和回退；成功依赖保留，失败包没有旧槽。
try:
    import fixtures.key_guard
except ValueError as error:
    print(str(error))
import fixtures.key_guard as package
print('ready', package.first, package.second, package.third is package.fallback, package.attempts)
