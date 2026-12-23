import sys
boot={}
exec("pass",boot)
try:
    import old_subject
except NotImplementedError:
    print("old persistent refused","old_subject" in sys.modules)
else:
    print("persistent",old_subject.result,old_subject.identity() is boot["__builtins__"]["exec"])
