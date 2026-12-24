from collections.abc import Iterable, Iterator, Generator, Sized, Container, Collection, Sequence, MutableSequence, Mapping, MutableMapping, Set, MutableSet, Callable, Reversible, MappingView, KeysView, ItemsView, ValuesView
for root in (Iterable,Iterator,Generator,Sized,Container,Collection,Sequence,MutableSequence,Mapping,MutableMapping,Set,MutableSet,Callable,Reversible,MappingView,KeysView,ItemsView,ValuesView):
    meta=type(root)
    print(root.__name__,meta.__name__,root.__class__ is meta,meta is type, isinstance(root,type),issubclass(meta,type),meta is type(Iterable))
print("class not instance",issubclass(Iterable,type(Iterable)),isinstance(Iterable,type(Iterable)))
