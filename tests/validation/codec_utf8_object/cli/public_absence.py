# A 的阴性控制。只验证固定原生 A 尚未注册这些 API。
import codecs

print(hasattr(codecs, "lookup"), hasattr(codecs, "CodecInfo"), hasattr(codecs, "register"))
