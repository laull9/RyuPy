import journal
try:
    import broken
except ValueError as error:
    print(str(error))
print(journal.events)
print(journal.callbacks[0]())
