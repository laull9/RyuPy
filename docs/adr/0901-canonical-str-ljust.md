# ADR-0901: canonical str.ljust, with exact local text only

The unchanged Tomli 2.0.1 native corpus diagnostic reaches a missing ljust method. This change is a generic str API, not a Tomli adaptation or a claim that the original corpus passes.

* Only exact CLR string receivers, exact primitive bool/int/long/BigInteger widths fitting signed ssize, and exact single-codepoint string fills are admitted. Argument binding and width-before-fill ordering are retained even for a nonpositive pad. The exact source object is returned for no padding; a positive one-unit result from empty source is not borrowed from the fill.
* Existing root descriptor identity is exposed only on the canonical str type. The inherited descriptor predicate and generic string method table are unchanged; existing str subclasses have no newly inherited ljust. Explicit root calls with real subclass receivers/fills and foreign values remain rejected. This does not dispatch user index/conversion callbacks, register a new layout, or change the caller ABI.
* Use existing logical length, Repeat and Concat. Preflight final CLR UTF-16 capacity and, where existing split-pair metadata or adjoining lone surrogates need Points, its two-code-unit-per-point intermediate. The managed-capacity refusal is an explicit host boundary, not CPython OOM equivalence. Do not execute giant positive allocations to test that boundary.
* The frozen CPython 3.9.25 and 3.12.13 binding errors differ for direct float widths. The existing generic native integer error convention matches 3.12, not a claim of equal 3.9 wording. Other adjacent methods rjust and center remain separate.
* No changes to provider/ownership, layout, Unicode metadata, runtime source execution, or other string operations; no speed or whole-project claim.
