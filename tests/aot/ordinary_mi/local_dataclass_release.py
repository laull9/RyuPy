"""独立语言和标准库用例的原生单文件搬迁差分。"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TESTS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TESTS))
from run_projects_onefile import build, relocate


def check(cli, work, case, lines):
    inputs = work / "inputs"
    evidence = work / "evidence"
    inputs.mkdir(parents=True)
    evidence.mkdir()
    entry = inputs / (case + ".py")
    lane = "stdlib" if case == "functools_cached_property" or case.startswith("dataclasses_slots") else "phase3"
    if case == "type_creation_owner":
        lane = "phase2"
    shutil.copyfile(TESTS / "e2e" / lane / entry.name, entry)
    env = {key: val for key, val in os.environ.items()
           if not key.startswith(("RYUPY_", "PYTHON"))}
    env.update(NO_COLOR="1", LC_ALL="C.UTF-8")
    oracle_env = env
    oracle_flags = "-IBS"
    extras = {
        "m3_12_named_module": ("__init__.py", "named_state.py", "named_values.py"),
        "m3_12_class_rebinding": ("__init__.py", "rebound_class_slot.py"),
        "m3_12_class_global": ("__init__.py", "global_class_slot.py"),
        "type_creation_owner": ("__init__.py", "type_owner.py"),
    }
    if case in extras:
        fixture = TESTS / "e2e" / lane / "fixtures"
        (inputs / "fixtures").mkdir()
        for name in extras[case]:
            shutil.copyfile(fixture / name, inputs / "fixtures" / name)
        oracle_env = dict(env, PYTHONPATH=str(inputs))
        oracle_flags = "-BPS"
    cp_cwd = work
    if case == "io_text_identity":
        cp_cwd = work / "cp-cwd"
        cp_cwd.mkdir()
    cp = subprocess.run([sys.executable, oracle_flags, entry], cwd=cp_cwd,
                        stdin=subprocess.DEVNULL, capture_output=True, timeout=60, env=oracle_env)
    assert cp.returncode == 0 and not cp.stderr and len(cp.stdout.splitlines()) == lines, cp
    if case == "io_text_identity":
        assert not any(cp_cwd.iterdir())
    if case in ("m3_6_explicit_raise_order", "m3_6_condition_lines"):
        # 强制原生 JIT；不让中间产物进入后续 OneFile 的源码目录。
        with tempfile.TemporaryDirectory(dir=work) as location:
            script = Path(location) / entry.name
            shutil.copyfile(entry, script)
            jit = subprocess.run([cli, "--native", "run", script], cwd=location, env=env,
                                 stdin=subprocess.DEVNULL, capture_output=True, timeout=180)
            assert (jit.returncode, jit.stdout, jit.stderr) == (0, cp.stdout, cp.stderr), jit
    row, exe = build(cli, entry, [], inputs / "build", evidence, env)
    assert exe is not None, row
    result, streams = relocate(exe, inputs, evidence)
    assert result["exit"] == 0 and result["failure"] is None, result
    assert streams == (cp.stdout, cp.stderr), streams
    if case == "io_text_identity":
        assert not any((work / "runtime" / "cwd").iterdir())
        assert not any((work / "runtime" / "tmp").iterdir())
    print(case, "原生单文件搬迁后与 CPython 一致", flush=True)


if __name__ == "__main__":
    if (not __debug__ or sys.platform != "linux" or len(sys.argv) != 2
            or sys.implementation.name != "cpython"
            or ".".join(map(str, sys.version_info[:3])) != (TESTS / "pinned-python.txt").read_text().strip()):
        raise SystemExit("用启用断言的 Linux 固定 CPython 指定 Release CLI")
    with tempfile.TemporaryDirectory(prefix="ryupy-local-dataclass-") as temp:
        cli = Path(sys.argv[1]).resolve(strict=True)
        for case, lines in (("m3_11_local_dataclass", 11),
                            ("m3_11_generator_record", 10),
                            ("m3_11_generator_record_failure", 4),
                            ("m3_11_generator_delete", 9),
                            ("m3_11_generator_delete_recovery", 11),
                            ("operator_attrgetter", 31),
                            ("types_traceback_type", 17),
                            ("m3_6_explicit_raise_order", 6),
                            ("m3_6_condition_lines", 39),
                            ("m3_7_stat", 105),
                            ("functools_cached_property", 18),
                            ("m3_11_class_doc_copy", 7),
                            ("m3_11_class_doc_failure", 8),
                            ("weak_key_dictionary", 26),
                            ("m3_7_typing_alias_forward", 13),
                            ("m3_11_complex_numeric", 10),
                            ("m3_11_complex_ops", 12),
                            ("m3_11_complex_errors", 11),
                            ("m3_7_typing_io_subscription", 13),
                            ("m3_7_typing_type_alias", 10),
                            ("m3_11_generator_named_tuple", 10),
                            ("m3_11_generator_named_tuple_failure", 10),
                            ("m3_12_named_local", 20),
                            ("m3_owner_cell_nested", 4),
                            ("io_read1", 19),
                            ("m3_12_named_eager", 13),
                            ("m3_12_named_module", 15),
                            ("m3_12_named_genexpr", 15),
                            ("m3_12_class_rebinding", 13),
                            ("dataclasses_slots", 35),
                            ("dataclasses_slots_import", 10),
                            ("io_text_identity", 21),
                            ("m3_1_named_module", 6),
                            ("aot_hex_integer_protocol", 52),
                            ("m3_12_class_global", 11),
                            ("dataclasses_slots_child", 26),
                            ("m3_12_module_constructor", 28),
                            ("type_creation_owner", 8),
                            ("thread_local", 40),
                            ("os_pathsep", 4),
                            ("typing_context_manager_rebind", 6),
                            ("m3_7_integer_roots", 13),
                            ("c2_inspect_signature_values", 41),
                            ("m3_7_none_constructor", 9)):
            check(cli, Path(temp) / case, case, lines)
