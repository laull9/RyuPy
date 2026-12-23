import birch.reader as r
try:
    print(r.read())
except (ImportError,NotImplementedError) as e:
    print(type(e).__name__)
