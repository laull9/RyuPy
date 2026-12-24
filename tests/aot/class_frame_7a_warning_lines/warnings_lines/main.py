import warnings
def note():
    warnings.warn("from helper",stacklevel=2)
with warnings.catch_warnings(record=True) as records:
    warnings.simplefilter("default")
    if True:
        class Noticed:
            warnings.warn("same")
            warnings.warn("same")
            warnings.warn("outer",stacklevel=2)
            warnings.warn("outer",stacklevel=2)
            note()
    print("published",Noticed.__name__)
print("count",len(records))
for record in records:
    print(str(record.message),record.filename.endswith("main.py"),record.lineno)
