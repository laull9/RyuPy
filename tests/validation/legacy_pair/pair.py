from typing import Generic, AnyStr
class Resource:
    pass
a = Generic[AnyStr]
class Stream(Resource, Generic[AnyStr]):
    pass
print('mixed',type(Stream) is type, Stream.__base__ is Resource, Stream.__bases__ == (Resource,Generic),
      Stream.__mro__ == (Stream,Resource,Generic,object),
      Stream.__orig_bases__[0] is Resource, Stream.__orig_bases__[1] is a,
      Stream.__parameters__[0] is AnyStr, a.__mro_entries__(Stream.__orig_bases__) == (Generic,))
