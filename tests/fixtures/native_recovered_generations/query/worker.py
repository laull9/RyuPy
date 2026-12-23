import sys
import keeper
label="old" if keeper.attempt==0 else "new"
if keeper.attempt==0:
    keeper.old=sys.modules[__name__]
keeper.finish()
