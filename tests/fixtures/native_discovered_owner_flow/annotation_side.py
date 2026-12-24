import origin
def tag():
    origin.marker = "annotated"
    print("annotation-mutated")
    return int
token: tag()
print("annotation-state", __annotations__["token"] is int)
