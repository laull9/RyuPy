"local-delete"
import sys
del __doc__
print("local-deleted", hasattr(sys.modules[__name__], "__doc__"), type(__doc__).__name__)
print("finished del_local")
