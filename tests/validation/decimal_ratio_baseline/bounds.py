from decimal import Decimal
for text in ("1E+1000000","-1E-1000000","0E+1000000000","-0E-1000000000"):
    try:
        print("B",text,"OK",Decimal(text).as_integer_ratio(),sep="|")
    except Exception as e:
        print("B",text,"ERR",type(e).__name__,str(e),sep="|")
