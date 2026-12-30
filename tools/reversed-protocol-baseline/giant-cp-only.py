# CP-only: baseline native source is never written or invoked for this file.
n=9**9
r=reversed(range(n))
print("original-scale",next(r),next(r),iter(r) is r)
lo=-9223372036854775808
hi=9223372036854775807
for label,source in (("wide-positive",range(lo,hi)),("wide-negative",range(hi,lo,-1))):
    try:
        print(label,"len",len(source))
    except OverflowError:
        print(label,"len-overflow")
    r=reversed(source)
    print(label,"first-two",next(r),next(r),iter(r) is r)
