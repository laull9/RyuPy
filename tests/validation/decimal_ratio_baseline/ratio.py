from decimal import Decimal
import math
def probe(text, d, op):
    try:
        if op == "ratio":
            r = d.as_integer_ratio()
        elif op == "extra":
            r = d.as_integer_ratio(1)
        else:
            r = d.as_integer_ratio(other=1)
        print("R",text,op,"OK",type(r).__name__,repr(r),type(r[0]).__name__,type(r[1]).__name__,r[1]>0,math.gcd(r[0],r[1]),sep="|")
    except Exception as e:
        print("R",text,op,"ERR",type(e).__name__,str(e),sep="|")
for text in ("0","-0.00","1","-1","1.20","-1.20",".125","-.04","0.000000001","-0.000000001","1234E+128","-1234E+128","1E-128","-1E-128","123456789012345678901234567890.123456789","-123456789012345678901234567890.123456789","9223372036854775808","0.0000000000000000000000000000000000025","2500.000","-0E-1000000000"):
    d=Decimal(text)
    probe(text,d,"ratio")
probe("arity",Decimal("1.20"),"extra")
probe("arity",Decimal("1.20"),"kw")
for text in ("-1.25","0.00","-0.01","12345678901234567890.25"):
    d=Decimal(text)
    print("C",text,int(d),math.floor(d),math.ceil(d),math.trunc(d),hash(d),str(d),sep="|")
print("C","primitive",(42).as_integer_ratio(),(0.125).as_integer_ratio(),(-0.0).as_integer_ratio(),sep="|")
print("C","identity",Decimal("1.0")==1,hash(Decimal("1.0"))==hash(1),sep="|")
