# 不靠全局拼写推断类型：仅这次 stable from-import 与已发布根对象共同为证。
from envelope import Envelope as Parent, body


class Receipt(Parent):
    kind = body()
    reference: int
