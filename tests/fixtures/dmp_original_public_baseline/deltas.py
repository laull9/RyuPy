"""Exercise original public delta encoding and decoding independently."""
import sys
from diff_match_patch import diff_match_patch

def round_trip(dmp, diffs, old, new):
    text1 = dmp.diff_text1(diffs)
    text2 = dmp.diff_text2(diffs)
    print("source", repr(text1))
    print("target", repr(text2))
    if text1 != old or text2 != new:
        raise RuntimeError("input reconstruction failed")
    delta = dmp.diff_toDelta(diffs)
    print("delta", repr(delta))
    recovered = dmp.diff_fromDelta(text1, delta)
    print("recovered", repr(recovered))
    if recovered != diffs:
        raise RuntimeError("delta recovery differs")
    if dmp.diff_text1(recovered) != old or dmp.diff_text2(recovered) != new:
        raise RuntimeError("delta reconstruction differs")

def main(mode):
    dmp = diff_match_patch()
    if mode == "ascii":
        diffs = [(dmp.DIFF_EQUAL, "jump"), (dmp.DIFF_DELETE, "s"),
                 (dmp.DIFF_INSERT, "ed"), (dmp.DIFF_EQUAL, " over "),
                 (dmp.DIFF_DELETE, "the"), (dmp.DIFF_INSERT, "a"),
                 (dmp.DIFF_EQUAL, " lazy"), (dmp.DIFF_INSERT, "old dog")]
        round_trip(dmp, diffs, "jumps over the lazy", "jumped over a lazyold dog")
    elif mode == "unicode":
        diffs = [(dmp.DIFF_EQUAL, "开头😀"), (dmp.DIFF_DELETE, "旧🌑"),
                 (dmp.DIFF_INSERT, "新🌕"), (dmp.DIFF_EQUAL, "尾\n café")]
        round_trip(dmp, diffs, "开头😀旧🌑尾\n café", "开头😀新🌕尾\n café")
    elif mode == "invalid":
        try:
            dmp.diff_fromDelta("abc", "?4")
        except ValueError as exc:
            print("invalid-delta", type(exc).__name__, str(exc))
        else:
            raise RuntimeError("malformed delta accepted")
    else:
        raise RuntimeError("unknown mode")
    print("finished deltas-" + mode)

main(sys.argv[1])
