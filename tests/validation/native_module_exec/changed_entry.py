import history
try:
    import changed
except NotImplementedError:
    print("refused","prefix" in history.d,"selected" in history.d)
else:
    print("selected",changed.prefix,changed.selected is len,changed.selected==99)
