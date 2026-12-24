import grove.reader as r
import ledger,sys,warnings
def known_but_cold():
    import marsh.side
r.run('marsh')
print(ledger.calls,'marsh.side' in sys.modules)
r.run('marsh')
print(ledger.calls,'marsh.side' in sys.modules)
with warnings.catch_warnings():
    warnings.simplefilter('error')
    try:
        r.run('marsh')
    except Warning as w:
        print('category',type(w).__name__,str(w))
print(ledger.calls)
