from . import keep as saved,pick as changed,old as still,new as fresh
def observed():
 return saved,changed,still,fresh
__all__=['observed','still']
