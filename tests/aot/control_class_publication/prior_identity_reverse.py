previous={"token":1}
Saved=previous
def fail():
    print("during old identity",Saved is previous)
    raise ValueError("body")
try:
    class Saved:
        marker=fail()
except ValueError as error:
    print("failed",str(error))
print("old identity",Saved is previous,type(Saved).__name__)
if Saved is previous:
    print("old value",Saved["token"])
