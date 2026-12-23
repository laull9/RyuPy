import sys
import ledger
try:
    import subject
except ValueError as e:
    print("failed",str(e),"subject" in sys.modules,len(ledger.held))
ledger.fail=False
import subject
old,old_fn,old_stamp=ledger.held[0]
now,new_fn,new_stamp=ledger.held[1]
print("module",subject.namespace() is subject.__dict__, now is subject.__dict__, old is now)
print("exports",old["initial"],subject.initial,old_fn(),new_fn(),old_fn.__globals__ is old,new_fn.__globals__ is now)
now["key"]=73
print("generation",old_fn(),new_fn(),old_stamp() is new_stamp(),old_fn.__code__ is new_fn.__code__)
print("replacement",ledger.events,"should_not_run" in now,subject.after,subject.last,subject.was_original)
