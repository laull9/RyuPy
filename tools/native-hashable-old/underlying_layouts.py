from dataclasses import dataclass
class L(list):pass
class L2(L):pass
class D(dict):pass
class D2(D):pass
class S(str):pass
class S2(S):pass
@dataclass
class Record:
    x:int
@dataclass(frozen=True)
class FrozenRecord:
    x:int
for label,value in [('list',L()),('listchild',L2()),('dict',D()),('dictchild',D2()),('str',S()),('strchild',S2()),('dc',Record(1)),('frozen',FrozenRecord(1))]:
    try:
        hash(value)
        result='ok'
    except TypeError:
        result='typeerror'
    print(label,result)
