import reservoir as ledger
import factory as this_turn
label=ledger.epoch
def read_label():
    return label
alias=read_label
if ledger.epoch < 2:
    ledger.saved=alias
    ledger.last=this_turn
    import witness
    ledger.epoch=ledger.epoch+1
    raise ValueError("retry")
