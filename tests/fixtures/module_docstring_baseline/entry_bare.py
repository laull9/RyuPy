import bare_doc
import bare_none
from bare_doc import __doc__ as saved
from bare_none import __doc__ as absent
print("bare-read", repr(bare_doc.read()), saved is bare_doc.read())
print("bare-none", repr(bare_none.read()), absent is bare_none.read())
print("finished bare")
