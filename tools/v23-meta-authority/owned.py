import abc
print("stock",abc.ABCMeta.__module__,abc.ABCMeta.__name__,abc.ABC.__name__,hasattr(abc,"abstractmethod"),hasattr(abc,"get_cache_token"))
