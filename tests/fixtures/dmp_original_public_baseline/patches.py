"""Exercise the unchanged release through its documented public patch API."""
import sys
from diff_match_patch import diff_match_patch

def round_trip(dmp, old, new):
    patches = dmp.patch_make(old, new)
    encoded = dmp.patch_toText(patches)
    print("patch-count", len(patches))
    print("patch-text", repr(encoded))
    parsed = dmp.patch_fromText(encoded)
    if dmp.patch_toText(parsed) != encoded:
        raise RuntimeError("patch serialization differs after parsing")
    result, flags = dmp.patch_apply(parsed, old)
    print("result", repr(result), flags)
    if result != new or not flags or not all(flags):
        raise RuntimeError("patch round trip failed")
    return parsed

def main(mode):
    dmp = diff_match_patch()
    if mode == "ascii":
        round_trip(dmp, "The quick brown fox jumps.", "The quick red fox jumps again.")
    elif mode == "unicode":
        round_trip(dmp, "开头：你好😀\n中间：世界。\n末尾 café\n",
                   "开头：你好🌈\n中间：世界安好。\n末尾 café!\n")
    elif mode == "fuzzy":
        old = "The quick brown fox jumps over the lazy dog."
        new = "That quick brown fox jumped over a lazy dog."
        parsed = round_trip(dmp, old, new)
        result = dmp.patch_apply(parsed, "The quick red rabbit jumps over the tired tiger.")
        print("perturbed", repr(result))
        if result != ("That quick red rabbit jumped over a tired tiger.", [True, True]):
            raise RuntimeError("partial match failed")
        result = dmp.patch_apply(parsed, "I am the very model of a modern major general.")
        print("unrelated", repr(result))
        if result != ("I am the very model of a modern major general.", [False, False]):
            raise RuntimeError("unrelated match should fail")
    elif mode == "large":
        old = "x1234567890123456789012345678901234567890123456789012345678901234567890y"
        parsed = round_trip(dmp, old, "xabcy")
        result = dmp.patch_apply(
            parsed,
            "x123456789012345678901234567890-----++++++++++-----123456789012345678901234567890y")
        print("perturbed-split", repr(result))
        if result != ("xabcy", [True, True]):
            raise RuntimeError("large deletion fuzzy match failed")
    elif mode == "invalid":
        try:
            dmp.patch_fromText("not a patch")
        except ValueError as exc:
            print("invalid-patch", type(exc).__name__, str(exc))
        else:
            raise RuntimeError("malformed patch accepted")
    else:
        raise RuntimeError("unknown mode")
    print("finished patches-" + mode)

main(sys.argv[1])
