# Native frame diagnosis only (no product change)

Exact parent 54b112074d0f90b6c465c3f5cf3be64a5bb0807a, tree 434f35d64797478f6266ee82d53bff1deb27227d; its standard check and set relation real artifacts are accepted separately.
The untouched locked Markdown 3.5.2 public entry reading E828 TODO.md (156623 bytes,
SHA256 ef123af76721e3d1b9abf744238c9ad3f714be7705f8854d66063cf67859daee) passed
CPython 3.9.25 and 3.12.13 at 174257 output bytes SHA256
1a83188912a49590e7b28a151023ad265fbec33007a9f1d3d4413826bf55e03b.
On this parent, relocated source-deleted JIT and directory NativeAOT actually both
exit 1, stdout empty, stderr 512 bytes SHA256
537dffd9539f490b67b44c8357cf20cf503a0706e62f499035032da959180eea, first failure
`util.py:171 _get_stack_depth`, reached from `util.py:181 nearing_recursion_limit`
and `blockprocessors.py:290 test`: module sys has no attribute _getframe.
Run 51447724530/job 158981030064 retains the original raw receipt. No repeat of
that locked package, and no assertion of package compatibility.

The native code blobs for the frame boundary are identical on this parent,
accepted v12 2d67bc542cb35a9cf7d9e5c416b93636a91711ff and candidate v13
911f8f17b78be8995175f1986f2deb3cc48a56e2:
- PyNativeTraceback.cs: 5c85a3bcdc9824c924518c78ba7758b6af452e01
- PyTracebackActivations.cs: 9a44122da975aa00928754733caaf2fcd710a4d5
- PyTraceback.cs: ebaa8cb0507a66dec85b6b137be522838dfe4678
- PyTracebackOrigin.cs: bd2b5d85fced71dbdd0878bc419c74f5e01c9b7f
- PySystem.cs: 93fed089893be499708b77d32f6812a3894433ce
- PyGenerator.cs: 4f8eec3e8c67a6cd08e9fca0b1a55f37e6f71ab8
- PyExceptionTraceback.cs: caa80d9281799a500451837bdd317798bb593b70
- PyCallerSource.cs: 1f263a68a2bcc0c68010b150da7cfacf74c3b1f8
- ADR-0215: 0ca2777c305617da4480ff98f65420b9f7d94abc

This is a fixed oracle and native-old diagnostic, not authorization to provide
frames from CLR frames, reconstruct parents from the text traceback snapshot,
write new global frame permissions, claim an audit API, or widen the existing
traceback source guards. Ordinary frame identity, arguments/index conversion,
generator suspension/completion/exception/close, real traceback identity and
existing forbidden fields, and CPython audit ordering are recorded independently.
CPython output is retained per version, rather than requiring cross-version
equality where generator lifecycle or error details differ. ADR-0215 zero ordinary
Push/Line/Pop allocation and 192B/224B shallow exception gate remain mandatory.
