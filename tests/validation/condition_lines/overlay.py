"""只在固定提交的临时分离工作树试验；逐个锚点和输入、输出散列均须一致。"""
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys

BASE = '731d990b57d8eec8ef0c4e015f7c640bc172e4ed'
TREE = '476638cb705b120196673a339af8746ddd0a4e85'
HERE = Path(__file__).resolve().parent
HASHES = {
    Path('crates/ryupy-hir/src/hir.rs'): (
        '3890fcda6a3103616efe19c603c7e5866d6da3696473d69e2efe19086927a804',
        'e4e58dc5838167e3a8560282109ea715b6aeef06e094e4cf00f761b686a56be4'),
    Path('crates/ryupy-hir/src/control_flow.rs'): (
        'e5917e845a0e7ffb33e6e14a52688498feb81418382657a41505cec8f9ab1061',
        'ce773eddf8d2a53871430d4e7413941409f7e9e848e982ef6975203aa12e55ca'),
    Path('crates/ryupy-hir/src/source_lines.rs'): (
        '6e237dcf16b1b45bdef3acd73539bc11325bc6248b2170c62165009faf38363b',
        '250c65401242c15137f8b568d2bec7dfe2f042719325c6baaf411cee10c02863'),
    Path('crates/ryupy-mir/src/expr_builder.rs'): (
        '9d59358c2448473050c78f078022b2fec8bae04b2b140e32dc610e00ed837cf9',
        'c4bfca7948a50dcf12c47980fa9c96a0212f30e1970bd04785db76b541384195'),
    Path('crates/ryupy-mir/src/trace_lowering_tests.rs'): (
        'a8c7ba8f2d90fc28b6fd64ea6084bdd0069b309121fbb5a22813210f248c004c',
        '51cf7450ac0eb7823a2bfdadb282579c556661e1ce68b8c4bbe9541e69f20c59'),
}


def git(*args):
    return subprocess.check_output(['git', *args], text=True).strip()


def digest(data):
    return sha256(data).hexdigest()



def swap(source, anchor, replacement):
    if source.count(anchor) != 1:
        raise RuntimeError(('不唯一锚点', anchor))
    return source.replace(anchor, replacement)


def transform(path, old):
    if path.name == 'hir.rs':
        prefix = 'pub struct Body {\n'
        return swap(old, prefix, prefix + '''    /// 仅真实 if/elif 中跨到其他行的单行叶：求值行与成功后恢复的语句行。
    pub condition_lines: rustc_hash::FxHashMap<ExprId, (u32, u32)>,
''')
    if path.name == 'control_flow.rs':
        for node, anchor in [('if_stmt', '        let then_ = self.lower_suite(&if_stmt.body);'),
                             ('first', '                let then_ = self.lower_suite(&first.body);')]:
            indent = anchor[:anchor.index('let')]
            value = f'self.line_of({node}.range.start().to_usize())'
            old = swap(old, f'line: {value},', 'line,')
            old = swap(old, anchor, f'{indent}let line = {value};\n'
                       f'{indent}self.record_condition_lines(cond, line);\n' + anchor)
        return old
    if path.name == 'source_lines.rs':
        anchor = 'use crate::lower::StmtLowerCtx;'
        old = swap(old, anchor, 'use crate::hir::{ExprId, ExprKind, UnaryOp};\n' + anchor)
        return swap(old, '    }\n}\n', '    }\n' + '''
    /// 短路只沿布尔树登记求值位置，不把外层调用的位置套到跨行实参或合成语句上。
    pub(crate) fn record_condition_lines(&mut self, root: ExprId, header: u32) {
        let end = self.body.exprs[root].range.end().to_usize();
        if self.line_of(end.saturating_sub(1)) <= header {
            return;
        }
        let mut stack = vec![root];
        while let Some(id) = stack.pop() {
            let expr = &self.body.exprs[id];
            match expr.kind {
                ExprKind::BoolOp { lhs, rhs, .. } => stack.extend([rhs, lhs]),
                ExprKind::Unary {
                    op: UnaryOp::Not,
                    operand,
                } => stack.push(operand),
                ExprKind::Call { .. }
                | ExprKind::Binary { .. }
                | ExprKind::Compare { .. }
                | ExprKind::Attribute { .. }
                | ExprKind::Subscript { .. } => {
                    let start = expr.range.start().to_usize();
                    let end = expr.range.end().to_usize();
                    let line = self.line_of(start);
                    if start < end && line > header && self.line_of(end - 1) == line {
                        self.body.condition_lines.insert(id, (line, header));
                    }
                }
                _ => {}
            }
        }
    }
}
''')
    if path.name == 'expr_builder.rs':
        anchor = '        let result = self.build_expr_inner(expr_id);'
        old = swap(old, anchor, '''        // 标记随当前叶进入实际执行的块，绝不在分支前预写未求值的右侧位置。
        let function = &self.hir.functions[self.current_hir_fn];
        let position = if function.is_generator || function.is_comprehension {
            None
        } else {
            function.body.condition_lines.get(&expr_id).copied()
        };
        if let Some((line, _)) = position {
            self.push_stmt(Statement::Line(line));
        }
''' + anchor)
        tail = '        result\n    }\n'
        return swap(old, tail, '''        // 求值失败不会执行恢复；成功则在真值转换之前回到原语句，不污染后续传播。
        if let Some((_, header)) = position {
            self.push_stmt(Statement::Line(header));
        }
''' + tail)
    if path.name == 'trace_lowering_tests.rs':
        if old.count('fn explicit_raise_orders_binding_before_preparation_without_trace_admission()') != 1:
            raise RuntimeError('缺少原始 trace 拒绝测试')
        return old + '\n' + (HERE / 'condition_test.rs').read_text()
    raise ValueError(path)


def main():
    mode, = sys.argv[1:]
    temp = Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    root = Path.cwd()
    if mode not in ('prepare', 'audit') or root != temp / 'lines-B' or root in HERE.parents:
        raise RuntimeError('只能操作临时实验树')
    if git('rev-parse', 'HEAD', 'HEAD^{tree}').splitlines() != [BASE, TREE]:
        raise RuntimeError('提交或树身份不一致')
    if git('rev-parse', '--abbrev-ref', 'HEAD') != 'HEAD' or not (root / '.git').is_file():
        raise RuntimeError('必须是分离工作树')
    if mode == 'prepare':
        if git('status', '--porcelain', '--ignored'):
            raise RuntimeError('初始工作树不干净')
        planned = {}
        for path, (initial, final) in HASHES.items():
            data = path.read_bytes()
            if path.is_symlink() or digest(data) != initial:
                raise RuntimeError(('输入散列', path))
            new = transform(path, data.decode()).encode()
            if digest(new) != final:
                raise RuntimeError(('输出散列', path))
            planned[path] = new
        for path, new in planned.items():
            path.write_bytes(new)
    if set(git('diff', '--name-only', 'HEAD').splitlines()) != set(map(str, HASHES)):
        raise RuntimeError('出现预期之外的产品改动')
    git('diff', '--check', 'HEAD')
    if git('ls-files', '--others', '--exclude-standard'):
        raise RuntimeError('存在额外未跟踪输入')
    for path, (initial, final) in HASHES.items():
        if path.is_symlink() or digest(path.read_bytes()) != final:
            raise RuntimeError(('产物散列', path))
        print(path, initial, final)


if __name__ == '__main__':
    main()
