# Class body real traceback diagnosis only
Exact accepted v13 911f8f17b78be8995175f1986f2deb3cc48a56e2, tree a02af1e5ad801628cd842db3bb2ddf635b3e9445. build_class.rs
f74d9a3aa55018ec68ef6a94a72b86de34c279db and build_lexical_class.rs
fa9f8caf220a743485dcd2a1ac97657dffeb7f22, PyTraceback / Activations /
NativeTraceback / CallerSource and ADR0215 have the same source blobs as 54b.
The preceding physical frame diagnosis 51457090824 proved CP class-body
activation missing from both ordinary module and lexical local class generated
PE, and the independent native dataclass parent diagnostic 51457735988 proved
a synthetic stdlib activation missing in actual public traceback.
Here no sys._getframe is used. Freeze actual ordinary class-body direct
error, user callback error and prior binding, local class retry/code identity,
base and decorator outside-body failure, caught-in-caller control, and real
with-exit traceback/suppression/publication. Preserve CP3.9.25/3.12.13 exact
trace/output separately; old genuine JIT, managed physical PE and source-deleted
relocated OneFile where compilation succeeds, existing compile failures labeled
separately. This is not a class-body frame implementation or a compatibility
claim. Preserve existing namespace/descriptor/publication/exception guards.

First diagnostic 51459218731 retained the actual direct class body missing
Python frame and premature public binding. It also froze the original duplicate
class definition as real E0102 (duplicate name), which the first harness did
not classify. This sibling preserves every original source blob and records
E0102 as an actual compile refusal, not a runtime pass; adds unique callback
failure/prior ordinary value binding and direct/public name visibility fixtures.
No production changes.
