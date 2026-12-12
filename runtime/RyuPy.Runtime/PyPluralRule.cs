// 固定 CPython 3.12.13 的 gettext.c2py 整数子域。仅私有表达式树；不执行目录中的代码，
// 语义参考 https://github.com/python/cpython/blob/v3.12.13/Lib/gettext.py ，许可见 third_party/python。
// 不注册 gettext，不代替目录选择、元数据提取、非整数警告或缺翻译回退。
using System;
using System.Collections.Generic;
using System.Globalization;
using System.Numerics;
using System.Runtime.CompilerServices;

namespace RyuPy.Runtime;

internal sealed class PyPluralRule
{
    private readonly Node root;
    private PyPluralRule(Node root) => this.root = root;

    internal static PyPluralRule Parse(string source)
    {
        // 一个 Unicode 码点不一定等于一个 UTF-16 码元。先限制长度，再分配词法缓冲区。
        if (source.Length > 2000 || (source.Length > 1000 && ExcessLength(source)))
            throw new PyValueError("plural form expression is too long");
        var grammar = new Grammar(source);
        grammar.Read(-1);
        if (grammar.Current.Length != 0) throw Unexpected(grammar.Current);
        grammar.CheckDepth();
        var parser = new Parser(grammar.Tokens);
        Node tree = parser.Parse(0);
        if (!parser.Finished) throw new PySyntaxError("invalid syntax");
        return new PyPluralRule(tree);
    }

    private static bool ExcessLength(string text)
    {
        int count = 0;
        foreach (var _ in text.EnumerateRunes()) if (++count > 1000) return true;
        return false;
    }

    // 上限与运行时的整数移位保护一致。超预算是私有子域边界，不能伪装成 Python 算术异常。
    private static BigInteger Bounded(BigInteger value)
    {
        if (value.GetBitLength() > PyInt.MaxBitShift)
            throw new NotSupportedException("plural expression integer budget exceeded");
        return value;
    }

    // 只接收内建整数。非整数须由更高层处理 _as_int、警告与算术协议，不能先截断。
    internal BigInteger Apply(BigInteger n) => root.Evaluate(Bounded(n));

    private static PyValueError Unexpected(string token) => new(token.Length == 0
        ? "unexpected end of plural form" : "unexpected token in plural form: " + token);
    private static PyValueError TooComplex() => new("plural form expression is too complex");

    private static int Priority(string op) => op switch
    {
        "||" => 1, "&&" => 2, "==" or "!=" => 3, "<" or ">" or "<=" or ">=" => 4,
        "+" or "-" => 5, "*" or "/" or "%" => 6, _ => 0,
    };

    // 第一遍按 gettext 的 C 子语法分组。只传递封闭词表，不生成或执行 Python 源码。
    // 比较链、嵌套三目会添加括号，故仅统计输入的括号层数不正确。
    private sealed class Grammar
    {
        private readonly string source;
        private int offset;
        internal readonly List<string> Tokens = [];
        internal string Current { get; private set; }

        internal Grammar(string source)
        {
            this.source = source;
            Current = Next();
        }

        private string Next()
        {
            while (offset < source.Length && source[offset] is ' ' or '\t') offset++;
            if (offset == source.Length) return "";
            int start = offset;
            char ch = source[offset++];
            if (char.IsAsciiDigit(ch))
            {
                while (offset < source.Length && char.IsAsciiDigit(source[offset])) offset++;
            }
            if (char.IsAsciiDigit(ch) || ch == 'n')
            {
                if (offset == source.Length || !Word(offset)) return source[start..offset];
            }
            else if (offset < source.Length && source[start..(offset + 1)] is "!=" or "==" or "<=" or ">=" or "&&" or "||")
            {
                offset++;
                return source[start..offset];
            }
            else if ("()+-*/%<>!?:".Contains(ch)) return ch.ToString();

            if (char.IsSurrogatePair(source, start)) offset++;
            if (Word(start))
                while (offset < source.Length && Word(offset)) offset += char.IsSurrogatePair(source, offset) ? 2 : 1;
            throw new PyValueError("invalid token in plural form: " + source[start..offset]);
        }

        private bool Word(int at) => source[at] == '_' || PyTextAlnum.Contains(
            char.IsSurrogatePair(source, at) ? char.ConvertToUtf32(source, at) : source[at]);

        private void Take()
        {
            Tokens.Add(Current);
            Current = Next();
        }

        private void Group(int start)
        {
            Tokens.Insert(start, "(");
            Tokens.Add(")");
        }

        internal void Read(int priority)
        {
            if (!RuntimeHelpers.TryEnsureSufficientExecutionStack()) throw TooComplex();
            int start = Tokens.Count;
            while (Current == "!") Take();
            if (Current == "(")
            {
                Take();
                Read(-1);
                if (Current != ")") throw new PyValueError("unbalanced parenthesis in plural form");
            }
            else if (Current != "n" && (Current.Length == 0 || !char.IsAsciiDigit(Current[0])))
                throw Unexpected(Current);
            Take();

            int previous = 0;
            while (true)
            {
                int rank = Priority(Current);
                if (rank == 0 || rank < priority) break;
                if (rank is 3 or 4 && previous is 3 or 4) Group(start);
                Take();
                Read(rank + 1);
                previous = rank;
            }
            if (previous == 4 && priority == 4) Group(start);
            if (Current != "?" || priority > 0) return;
            Take();
            Read(0);
            if (Current != ":") throw Unexpected(Current);
            Take();
            Read(-1);
            if (priority == 0) Group(start);
        }

        internal void CheckDepth()
        {
            int depth = 0;
            foreach (string token in Tokens)
            {
                if (token == "(" && ++depth > 20) throw TooComplex();
                if (token == ")") depth--;
            }
        }
    }

    // 第二遍按改写后的优先级建立 AST。! 实际对应 Python not，比比较低、比 && 高：
    // !n+2 表示 !(n+2)，n+!n 是 SyntaxError，而 n==!n<1 因自动分组而合法。
    private sealed class Parser(List<string> tokens)
    {
        private int at;
        internal bool Finished => at == tokens.Count;
        private string Peek => Finished ? "" : tokens[at];

        internal Node Parse(int priority)
        {
            if (!RuntimeHelpers.TryEnsureSufficientExecutionStack()) throw TooComplex();
            string op = tokens[at++];
            Node left;
            if (op == "!")
            {
                if (priority > 3) throw new PySyntaxError("invalid syntax");
                int count = 1;
                while (Peek == "!") { at++; count++; }
                left = new Node(count % 2 == 1 ? "!" : "!!", Parse(3));
            }
            else if (op == "(")
            {
                left = Parse(0);
                if (Peek != ")") throw new PySyntaxError("invalid syntax");
                at++;
            }
            else left = op == "n" ? new Node("n")
                : new Node("constant", Value: BigInteger.Parse(op, NumberStyles.None, CultureInfo.InvariantCulture));

            while (true)
            {
                int rank = Priority(Peek);
                if (rank == 0 || rank < priority) break;
                string binary = tokens[at++];
                left = new Node(binary, left, Parse(rank + 1));
            }
            if (Peek != "?" || priority != 0) return left;
            at++;
            Node yes = Parse(0);
            if (Peek != ":") throw new PySyntaxError("invalid syntax");
            at++;
            return new Node("?", left, yes, Parse(0));
        }
    }

    private sealed record Node(string Op, Node? Left = null, Node? Right = null,
        Node? Else = null, BigInteger Value = default)
    {
        internal BigInteger Evaluate(BigInteger n)
        {
            if (!RuntimeHelpers.TryEnsureSufficientExecutionStack()) throw TooComplex();
            if (Op == "n") return n;
            if (Op == "constant") return Value;
            BigInteger a = Left!.Evaluate(n);
            // &&、|| 返回被选中的操作数而非 0/1。死分支中的除零不得提前报错。
            if (Op == "?") return (a.IsZero ? Else : Right)!.Evaluate(n);
            if (Op == "&&") return a.IsZero ? a : Right!.Evaluate(n);
            if (Op == "||") return !a.IsZero ? a : Right!.Evaluate(n);
            if (Op == "!") return a.IsZero ? 1 : 0;
            if (Op == "!!") return a.IsZero ? 0 : 1;
            BigInteger b = Right!.Evaluate(n);
            if (Op is "/" or "%")
            {
                if (b.IsZero) throw new PyZeroDivisionError(Op == "/" ?
                    "integer division or modulo by zero" : "integer modulo by zero");
                var (quotient, remainder) = PyInt.FloorDivRem(a, b);
                return Op == "/" ? quotient : remainder;
            }
            return Op switch
            {
                "+" => Bounded(a + b), "-" => Bounded(a - b), "*" => Bounded(a * b),
                "==" => a == b ? 1 : 0, "!=" => a != b ? 1 : 0,
                "<" => a < b ? 1 : 0, ">" => a > b ? 1 : 0,
                "<=" => a <= b ? 1 : 0, ">=" => a >= b ? 1 : 0,
                _ => throw new InvalidOperationException("unexpected plural operator"),
            };
        }
    }
}
