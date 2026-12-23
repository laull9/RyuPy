"""自动回调未建立前不得因流子类声明 __del__ 就获得假成功；拒绝前后类绑定与效果。"""
import io
events = []
class Prior: pass
Published = Prior
try:
    class Published(io.TextIOWrapper):
        def __del__(self): events.append("finalized")
    print("published",Published is Prior)
except NotImplementedError as error:
    print("refused",Published is Prior,str(error))
print("events",events)
