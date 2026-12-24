from abc import ABCMeta
made=ABCMeta("Made",(object,),{})
print("created",type(made) is ABCMeta,type(made()) is made)
