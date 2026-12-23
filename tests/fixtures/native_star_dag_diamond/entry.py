import sys
import panel
print(panel.namespace() is panel.__dict__,panel.west_value,panel.East().pair(),panel.West().read(),panel.Seal().read())
print(panel.Seal is panel.common.Seal, panel.west.Seal is panel.east.Seal, panel.west is sys.modules['panel.west'])
