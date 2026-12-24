from relay import acquire
first=acquire(True,"orders")
print("cells",len(first.__closure__),first.__closure__ is first.__closure__)
print("descriptor",first.__get__(0).__func__ is first)
