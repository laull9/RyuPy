import sys
import doc_leading
import doc_late
import doc_manual
import collide_def
import collide_class
print("optimize", sys.flags.optimize)
print("cp-docs", repr(doc_leading.__doc__), repr(doc_late.__doc__),
      repr(doc_leading.f.__doc__), repr(doc_leading.C.__doc__), repr(doc_manual.__doc__))
print("def-collision", type(collide_def.__doc__).__name__, collide_def.__doc__())
print("class-collision", type(collide_class.__doc__).__name__, collide_class.__doc__().value)
print("finished cp_only")
