import shipyard
import sys
print(shipyard.first is shipyard.dock,shipyard.second is shipyard.paint)
print(shipyard.first is sys.modules['shipyard.dock'],shipyard.second is sys.modules['shipyard.paint'])
print(shipyard.info(),shipyard.dock.describe())
