# CP3.12 备注追加自身失败时保留实际原异常为 context；CP3.9 无 notes API。
marker=ValueError("hook")
marker.__notes__=5
Previous="kept"
class Broken:
    def __set_name__(self,owner,name):
        raise marker
try:
    class Previous:
        item=Broken()
except Exception as err:
    print(type(err).__name__,err is marker,err.__cause__ is marker,err.__context__ is marker,str(err))
print("old",Previous=="kept",marker.__notes__)
