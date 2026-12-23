import paddle,ledger
ledger.calls+=1
paddle.token='patch'+str(ledger.calls)
if ledger.calls==1:
 raise ValueError('before bind')
