import subject
first=subject.dictionary()
second=subject.dictionary()
first["value"]=31
print("own",first is second,subject.read(),subject.value)
