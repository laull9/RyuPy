# Native POSIX Path.is_relative_to: narrow lexical contract

The existing sealed native `pathlib.Path` / `PosixPath` exposes a one-positional-argument `is_relative_to` operation on POSIX only. It accepts an exact native string or the existing sealed native Path value. No user path conversion callback, foreign receiver/key, pure-path class registration, or Windows support is added. Other argument values are explicitly unsupported.

The comparison is ordinal equality of the existing lexical anchor followed by a component-prefix comparison. The existing Path constructor removes redundant separators and dot components, while preserving parent components and POSIX double-leading-slash anchors. The operation neither consults the filesystem nor resolves links or parent segments. In particular, a lexical affirmative result for `Path("a/../b").is_relative_to("a")` says nothing about the location of an actual file. **This is not a filesystem containment, traversal prevention, or security check.**

No claim is made for `resolve`, `relative_to`, `parents`, pure path classes, multiple arguments, arbitrary path-like objects, byte paths, or a complete application. The current scope does not change any of those existing behaviors.
