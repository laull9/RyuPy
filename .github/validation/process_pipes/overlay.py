"""仅在已核对的独立临时 worktree 应用。按原文件摘要和半开行区间定位，校验全部结果。"""
from hashlib import sha256
from pathlib import Path
import os,subprocess,sys

HERE = Path(__file__).resolve().parent
ROOT = Path.cwd().resolve()
DRIVER = 'crates/ryupy-driver/src/lib.rs'
# 变更只存在于临时副本；不发布 CLI 参数、Runtime ABI 或 build.rs。
SOURCE = {
    'crates/ryupy-codegen-cil/Cargo.toml': (
        '0a7675179ad2ae68b09d00ad391ec65363276ce1c1442f87cc42ca1d96462e97',
        'd81c15c27c47958416b73a88e16aa135895378d04eb0be9f14b7623b2b345f58', [
            (9, 9, "# 独立宿主的双管道与同版本异常 ABI；默认不启用。\nprocess-pipes-cp31213-v1 = [\"ryupy-mir/process-pipes-cp31213-v1\"]\n"),
        ]),
    'crates/ryupy-codegen-cil/src/assembly.rs': (
        '0862e48fd027ad7f7b8d85125f69602c7086f0498e997004cfaba26a7eb25a8c',
        '797ed57ddb6a07481e2cf0abf46c2b8cf79d118cdf7cd99b7e3b99828bde4fbf', [
            (21, 22, "use crate::{EmitOptions, entry_mode::EmissionMode};\n"),
            (31, 33, "    build_resolution_with_bindings(program, opts, &[])\n"),
            (37, 37, "    mode: EmissionMode,\n"),
            (38, 39, "    let (res, module, report, _) = build_resolution_core(program, opts, mode, &[], None);\n"),
            (47, 48, "    let (res, module, _, _) = build_resolution_core(program, opts, EmissionMode::Plain, bindings, None);\n"),
            (61, 62, "        build_resolution_core(program, opts, EmissionMode::Report, bindings, Some(deployment));\n"),
            (68, 69, "    mode: EmissionMode,\n"),
            (82, 82, "    let report_requested = mode.prepare(&mut res, &runtime_refs.system);\n"),
        ]),
    'crates/ryupy-codegen-cil/src/lib.rs': (
        '22df4eadc8927ce70d0c344234f0c3e7db1bbff3a64347a4fbd327c6e564075e',
        'a06b5871aaf001aa2e9b338527f71acd19b4447bea318715b289a48ab6fa9236', [
            (20, 20, "mod entry_mode;\n#[cfg(feature = \"process-pipes-cp31213-v1\")]\npub use entry_mode::emit_process_pipes_cp31213_v1;\n"),
            (97, 97, "    emit_with_report(program, opts, entry_mode::EmissionMode::Report)\n}\n\nfn emit_with_report(\n    program: &LinkedProgram,\n    opts: &EmitOptions,\n    mode: entry_mode::EmissionMode,\n) -> Result<EmissionArtifact, CodegenError> {\n"),
            (99, 100, "    let (res, _, report) = assembly::build_resolution_with_report(program, opts, mode);\n"),
        ]),
    'crates/ryupy-hir/Cargo.toml': (
        '0f3faf6444322e18cf06b5d0c1ac3fe219df3ce5af9350fee901c0dda9c57e93',
        '3dc48b187f1c4205d3c2e7ff13ee85f57693f5819248f5579a82c15e814d7cd4', [
            (9, 9, "# 独立宿主的双管道与同版本异常 ABI；默认不启用。\nprocess-pipes-cp31213-v1 = []\n"),
        ]),
    'crates/ryupy-hir/src/scope.rs': (
        '08ab09c7fe45e3a651d36bef4a3e1200ead7debca8a80feb6a24d172cbb02db9',
        '0a2343ac3afd25e3b6e24ff89260a0002b6052c982bd6564bf508eac2f52e77b', [
            (355, 355, "        #[cfg(feature = \"process-pipes-cp31213-v1\")]\n        \"ConnectionError\",\n        #[cfg(feature = \"process-pipes-cp31213-v1\")]\n        \"BrokenPipeError\",\n"),
        ]),
    'crates/ryupy-mir/Cargo.toml': (
        '8ab81f9fd4d55e87d120c1a6d983397ffe3c57dc48788e8ad05e9069de760d49',
        '23e933b44bb5496971b00e319a143c9dd0a97b08ce96b66d2d658b532d725029', [
            (9, 9, "# 独立宿主的双管道与同版本异常 ABI；默认不启用。\nprocess-pipes-cp31213-v1 = [\"ryupy-hir/process-pipes-cp31213-v1\"]\n"),
        ]),
    'crates/ryupy-mir/src/runtime_fn.rs': (
        '99758b22c4b935a4d0cda968c796719cd77f09ca75253671c6379282380178a3',
        'c3989cdced3ee60f309e6a4a0f9849e43fafd627f96bb80f7cd10b9f97d539b7', [
            (73, 73, "    #[cfg(feature = \"process-pipes-cp31213-v1\")]\n    \"ConnectionError\",\n    #[cfg(feature = \"process-pipes-cp31213-v1\")]\n    \"BrokenPipeError\",\n"),
        ]),
    'runtime/RyuPy.Runtime/Builtins.cs': (
        '2c35bca3251d918e645b0bf083ae5ade9a493e838ede5905fc0627972ae8ba72',
        '02b7c97d1d7e9f89fdcca4eaf2abb2e598547ea4f48eddcfdc6b2d80bf25bcff', [
            (45, 45, "#if NATIVE_PROCESS_PIPES_V1\n        if (PyProcessPipes.Active is { } pipes)\n        {\n            if (!pipes.Output.PipeClosed) pipes.Output.Flush();\n            return;\n        }\n#endif\n"),
        ]),
    'runtime/RyuPy.Runtime/PyCompiledStartup.cs': (
        '9afc4b09d50fbf345d18cb285a518531bfd58b91c0a7fac54807488e11753ada',
        '40602aa88dd7c1d6896bc471b0efddb330096c784a0c5be88f1f791b243606a7', [
            (8, 8, "#if NATIVE_PROCESS_PIPES_V1\n        if (PyProcessPipes.Reserved) throw new System.InvalidOperationException(\"process pipes V1 is reserved\");\n#endif\n"),
        ]),
    'runtime/RyuPy.Runtime/PyExceptionFactories.cs': (
        '4e947beb9a72dbf6b4496da09092f4860bceadbc679a9453946e27a34aacce99',
        'ed894f206223b8583396e1197bc3acd528fea11447accb27931cbb8527b28384', [
            (61, 61, "#if NATIVE_PROCESS_PIPES_V1\n        [\"ConnectionError\"] = m => new PyConnectionError(m),\n        [\"BrokenPipeError\"] = m => new PyBrokenPipeError(m),\n#endif\n"),
        ]),
    'runtime/RyuPy.Runtime/PyExceptionHierarchy.cs': (
        'd53fb450799b64534a0d8377b30b4519d57df68940080ae2b94efcb33d2ddacf',
        'c6afe711db3ea33b9df3d4b64e1f26272ad3b597eebde9abf78b6abd8a98b11e', [
            (83, 83, "#if NATIVE_PROCESS_PIPES_V1\n        [\"ConnectionError\"] = \"OSError\",\n        [\"BrokenPipeError\"] = \"ConnectionError\",\n#endif\n"),
        ]),
    'runtime/RyuPy.Runtime/PyExceptionMatch.Native.cs': (
        'ac6d3d58f768e0e3d0d72801f06045b94c901e114f1917fbf5ba57737df9e314',
        '1a1ba6c8f60938771e478433243644078ab5162004ce3c0b550ad30159a715c2', [
            (78, 78, "#if NATIVE_PROCESS_PIPES_V1\n        [PyType.Get(\"ConnectionError\")] = new(\"ConnectionError\", static error => error is PyConnectionError),\n        [PyType.Get(\"BrokenPipeError\")] = new(\"BrokenPipeError\", static error => error is PyBrokenPipeError),\n#endif\n"),
        ]),
    'runtime/RyuPy.Runtime/PyForeignClassBridge.cs': (
        '60f0ad4de97d585ad995d5d2019232ecafc146e1d24336eca3e4a778f0616312',
        '8807b60d1bc92d8a4995bb5c511a8339e275e3a234c6f6e871cc292c108636a2', [
            (80, 80, "#if NATIVE_PROCESS_PIPES_V1\n        if (PyProcessPipes.Reserved) throw new InvalidOperationException(\"process pipes V1 is reserved\");\n#endif\n"),
        ]),
    'runtime/RyuPy.Runtime/PyForeignObject.cs': (
        '090ab4841a9119434f1a0487f13887be486e86e49843096ed0ad82393f911926',
        '70fdf42c9823c334ec2be89b3d1c078cde1dffb191dfcc936cd0c3dd008a36d2', [
            (74, 74, "#if NATIVE_PROCESS_PIPES_V1\n        if (PyProcessPipes.Reserved) throw new InvalidOperationException(\"process pipes V1 is reserved\");\n#endif\n"),
        ]),
    'runtime/RyuPy.Runtime/PyModuleBuiltins.cs': (
        '7a755eedde2d5c9055fc49d2330cbc0f4a6ecd073b18cfd825aff185a7b4a6c8',
        '9fe75308c275dd20b9b2aeb8252f597b1072792c1463dc3d1696b5b3785251f6', [
            (10, 10, "#if NATIVE_PROCESS_PIPES_V1\n        \"BlockingIOError\" or \"ChildProcessError\" or \"ConnectionAbortedError\" or\n        \"ConnectionRefusedError\" or \"ConnectionResetError\" or \"EncodingWarning\" or\n#else\n"),
            (12, 12, "#endif\n"),
            (78, 78, "#if NATIVE_PROCESS_PIPES_V1\n        values.Set(\"ConnectionError\", PyOps.TypeObject(\"ConnectionError\"));\n        values.Set(\"BrokenPipeError\", PyOps.TypeObject(\"BrokenPipeError\"));\n#endif\n"),
        ]),
    'runtime/RyuPy.Runtime/PyObjectExceptions.cs': (
        'aa30ed1474f5ac2c92af96c43c1b641a6dd1307b183c4902ec3542354a0b830a',
        '451e8756923f73ab918f7ed1791a170f99f3c8e3f7cc4ccd6592cd9ff436ed73', [
            (100, 100, "#if NATIVE_PROCESS_PIPES_V1\n            \"errno\" when exception is PyBrokenPipeError { IsWriteError: true } => 32L,\n            \"strerror\" when exception is PyBrokenPipeError { IsWriteError: true } => \"Broken pipe\",\n#endif\n"),
        ]),
    'runtime/RyuPy.Runtime/PyPreparedMethods.cs': (
        '6a2ca1343258da10168f8718f9ee60f356e15b64f8ce0cd65e8ef589719d1af3',
        'd615a8d3501391895f1718b2f40633d055e72872dd10ea473f9afd1db153b608', [
            (87, 87, "#if NATIVE_PROCESS_PIPES_V1\n        // 进程输出管道沿用精确接收者与原生参数检查，方法取出后也保留 __self__。\n        if (_receiver is PyProcessBuffer) return _call(_receiver, _name, args, names, values);\n#endif\n"),
        ]),
    'runtime/RyuPy.Runtime/PyStandardStream.cs': (
        'ff19614e5fe6daa775af35b0be3036105df90c5e0438bd5f744d2e0596953f48',
        'dbb68e76808fc2486355298dd9550e8c3aa8be16025ae8ed0bd384b46fdf299d', [
            (42, 42, "#if NATIVE_PROCESS_PIPES_V1\n    internal bool PipeClosed => _writer is PipeTextWriter { Buffer.Closed: true };\n\n    private void CheckOpen() { if (_closed || PipeClosed) throw new PyValueError(\"I/O operation on closed file.\"); }\n#else\n"),
            (43, 43, "#endif\n"),
            (115, 115, "#if NATIVE_PROCESS_PIPES_V1\n        \"errors\" => \"strict\", \"closed\" => _closed || PipeClosed,\n        \"buffer\" when _writer is PipeTextWriter pipe => pipe.Buffer,\n        \"line_buffering\" when _writer is PipeTextWriter pipe => pipe.LineBuffered,\n#else\n"),
            (116, 116, "#endif\n"),
            (121, 121, "#if NATIVE_PROCESS_PIPES_V1\n        { CloseStream(); return PyNone.Instance; }),\n#else\n"),
            (122, 122, "#endif\n"),
            (129, 129, "#if NATIVE_PROCESS_PIPES_V1\n            _ => { CloseStream(); return false; }),\n#else\n"),
            (130, 130, "#endif\n"),
            (134, 134, "#if NATIVE_PROCESS_PIPES_V1\n\n    private void CloseStream()\n    {\n        if (_closed) return;\n        if (_writer is PipeTextWriter pipe)\n            PyIO.Guard(() => { pipe.CloseText(); return PyNone.Instance; });\n        else _writer?.Flush();\n        _closed = true;\n    }\n\n    /// <inheritdoc />\n    public override void SetAttr(string name, object? value)\n    {\n        if (_writer is PipeTextWriter && name == \"buffer\") throw new PyAttributeError(\"readonly attribute\");\n        base.SetAttr(name, value);\n    }\n\n    /// <inheritdoc />\n    public override void DelAttr(string name)\n    {\n        if (_writer is PipeTextWriter && name == \"buffer\") throw new PyAttributeError(\"readonly attribute\");\n        base.DelAttr(name);\n    }\n#endif\n"),
        ]),
    'runtime/RyuPy.Runtime/PySystem.cs': (
        '657339c9102bbf011b66e6f7877f1aa249684a2770e28abc0af822fd51f9ea22',
        '19919cd696cda16b07ca37e2c1f437ba96d15d1f482d089a8672df57b862c9ea', [
            (25, 25, "#if NATIVE_PROCESS_PIPES_V1\n    private static readonly PyStandardStream OriginalOutput = new(\"<stdout>\", null, Builtins.DefaultOutput);\n    private static readonly PyStandardStream OriginalError = new(\"<stderr>\", null, Console.Error);\n    private static PyStandardStream DefaultOutput => PyProcessPipes.Active?.Output ?? OriginalOutput;\n    private static PyStandardStream DefaultError => PyProcessPipes.Active?.Error ?? OriginalError;\n#else\n"),
            (27, 27, "#endif\n"),
            (30, 30, "#if NATIVE_PROCESS_PIPES_V1\n        => !PyProcessPipes.Reserved && ReferenceEquals(Stdout, DefaultOutput) && ReferenceEquals(Stderr, DefaultError);\n#else\n"),
            (31, 31, "#endif\n"),
            (35, 35, "#if NATIVE_PROCESS_PIPES_V1\n        if (PyProcessPipes.Reserved) throw new InvalidOperationException(\"process pipes V1 is reserved\");\n#endif\n"),
            (117, 117, "#if NATIVE_PROCESS_PIPES_V1\n        foreach (object? target in new[] { PyProcessPipes.Active?.Error, Stdout, Stderr })\n#else\n"),
            (118, 118, "#endif\n"),
            (120, 120, "#if NATIVE_PROCESS_PIPES_V1\n            if (target is PyStandardStream { PipeClosed: true }) continue;\n#endif\n"),
        ]),
    'runtime/RyuPy.Runtime/RyuPy.Runtime.csproj': (
        '886c5afb7490c9d422a105c13165747f01a9253260064d7b9b490bd379430b18',
        'a5964c5c57efd3f297f96c17e44d311a3d0f481eea9c914020d02a631dbc8e72', [
            (5, 5, "    <DefineConstants Condition=\"'$(ProcessPipes31213V1)' == 'true'\">$(DefineConstants);NATIVE_PROCESS_PIPES_V1</DefineConstants>\n"),
        ]),
    'crates/ryupy-driver/src/lib.rs': (
        'e04a7f25c399b15aed7de8550a5c4093389a372a9b9850e06edc7f13b0a7e8f5',
        'e04a7f25c399b15aed7de8550a5c4093389a372a9b9850e06edc7f13b0a7e8f5', [

        ]),
}
EXTRA = [
    'crates/ryupy-codegen-cil/src/entry_mode.rs',
    'runtime/RyuPy.Runtime/LinuxPipeEndpoint.cs',
    'runtime/RyuPy.Runtime/PyBrokenPipeError.cs',
    'runtime/RyuPy.Runtime/PyProcessBuffer.cs',
    'runtime/RyuPy.Runtime/PyProcessPipeHostV1.cs',
    'runtime/RyuPy.Runtime/PyProcessPipes.cs',
]

def git(*args):
    return subprocess.check_output(['git', *args])

def apply():
    if not __debug__ or ROOT != Path(os.environ['RUNNER_TEMP']).resolve() / 'trial':
        raise RuntimeError('仅可在隔离 trial worktree 中运行；禁止禁用断言')
    assert (ROOT/'.git').is_file() and not git('status','--porcelain')
    assert ROOT != HERE and not HERE.is_relative_to(ROOT)
    assert git('rev-parse','HEAD').decode().strip()==os.environ['GITHUB_SHA']
    changes = {}
    for path,(before,after,hunks) in SOURCE.items():
        file=Path(path)
        assert file.resolve()==ROOT/file and file.is_file() and not file.is_symlink()
        data=file.read_bytes()
        assert sha256(data).hexdigest()==before, path
        lines=data.decode('utf-8').splitlines(keepends=True)
        for start,end,body in reversed(hunks):
            lines[start:end]=[body]
        trial=''.join(lines).encode()
        assert sha256(trial).hexdigest()==after, path
        if path==DRIVER:
            trial+=b'\n#[cfg(test)]\n'+(HERE/'emit.rs').read_bytes()
        changes[file]=trial
    for path in EXTRA:
        file=Path(path)
        assert not file.exists() and not file.is_symlink() and file.resolve()==ROOT/file
        changes[file]=(HERE/'trial'/file.name).read_bytes()
    for file,trial in changes.items():
        file.write_bytes(trial)
        assert file.read_bytes()==trial
        print(sha256(trial).hexdigest(),file)
    git('diff','--check')
    seen=set(git('diff','--name-only').decode().splitlines())
    seen.update(git('ls-files','--others','--exclude-standard').decode().splitlines())
    assert seen==set(SOURCE)|set(EXTRA), seen

if __name__=='__main__':
    apply()
