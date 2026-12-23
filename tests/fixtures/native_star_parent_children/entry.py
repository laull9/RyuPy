import plaza
import sys
print(plaza.sample())
print(plaza.early is sys.modules['plaza.first'],plaza.later is sys.modules['plaza.second'])
print(plaza.stable is None,'plaza.stable' in sys.modules,plaza.early is not plaza.later)
