from shapes import Root,Join
x=Join()
old=x.value
saved=Root.value
Root.value=99
print("scalar",x.value is old,Join().value)
del Root.value
try:
    Join().value
except AttributeError:
    print("deleted")
Root.value=saved
print("restored",x.value is old,Join().value,Root.value is saved)
def replacement(self):
    return "new"
Root.replacement=replacement
print("ordinary",x.replacement())
