import doc_rebind
from doc_rebind import __doc__ as saved
print("initial", repr(saved), saved is doc_rebind.__doc__, saved is doc_rebind.read())
marker = []
doc_rebind.set_doc(marker)
from doc_rebind import __doc__ as after_set
print("global-set", after_set is marker, doc_rebind.__doc__ is marker,
      doc_rebind.read() is marker, saved == 17)
doc_rebind.__doc__ = 23
print("external-set", doc_rebind.read(), doc_rebind.__doc__, after_set is marker)
doc_rebind.__doc__ = None
from doc_rebind import __doc__ as after_none
print("external-none", after_none is None, doc_rebind.read() is None,
      doc_rebind.__doc__ is None, saved == 17, after_set is marker)
print("finished rebind")
