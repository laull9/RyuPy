try:
    import wrapper
except ValueError:
    print("unexpected")
import wrapper
import ledger
print("typed",wrapper.typed.hot_counter(41),ledger.count)
