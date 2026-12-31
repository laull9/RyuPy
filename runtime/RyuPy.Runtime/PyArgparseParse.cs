// 逐项解析保留转换/帮助/错误发生次序；默认字符串只对未显式指定的参数转换。
using System;
using System.Collections.Generic;
using System.Linq;
namespace RyuPy.Runtime;
public sealed partial class PyArgparseParser
{
    private object Parse(object? arguments, object? target)
    {
        var result = target is null or PyNone ? new PyArgparseNamespace() : target as PyArgparseNamespace
            ?? throw new PyTypeError("namespace must be argparse.Namespace");
        var tokens = new List<string>();
        object? source = arguments;
        bool useArgv = source is null or PyNone;
        if (useArgv) source = PyModules.Import("sys").GetAttr("argv");
        if (UsesCardinality && (source is null || source.GetType() != typeof(PyList) && source.GetType() != typeof(PyTuple)))
            throw new PyNotImplementedError("argparse positional cardinality requires native list or tuple argv");
        var iterator = PyIter.Create(source); int index = 0;
        while (iterator.MoveNext())
        {
            if (useArgv && index++ == 0) continue;
            tokens.Add(iterator.Current() as string ?? throw new PyTypeError("argument must be str"));
        }
        if (UsesCardinality) return ParseCardinality(tokens, result);
        foreach (var action in _actions)
            if (action.Kind != "help" && !result.Contains(action.Dest)) result.SetAttr(action.Dest, action.Default);
        var seen = new HashSet<PyArgparseAction>();
        var positional = _actions.Where(a => a.Positional).ToArray(); int position = 0;
        var extras = new List<string>(); bool options = true;
        for (int i = 0; i < tokens.Count; i++)
        {
            string token = tokens[i];
            if (options && token == "--") { options = false; continue; }
            PyArgparseAction? action;
            string? inline = null;
            if (options && LooksOptional(token))
            {
                string key = token;
                int equals = token.IndexOf('=');
                if (equals >= 0) { key = token[..equals]; inline = token[(equals + 1)..]; }
                action = _actions.FirstOrDefault(a => a.Flags.Contains(key));
                if (action is null && key.Length > 2 && key[1] != '-')
                {
                    action = _actions.FirstOrDefault(a => a.Flags.Contains(key[..2]));
                    if (action is not null)
                    {
                        if (action.Kind == "store") inline = token[2..];
                        else tokens.Insert(i + 1, "-" + token[2..]);
                    }
                }
                if (action is null && _abbreviate && key.StartsWith("--", StringComparison.Ordinal))
                {
                    var matches = _actions.SelectMany(a => a.Flags.Select(f => (Action: a, Flag: f)))
                        .Where(p => p.Flag.StartsWith(key, StringComparison.Ordinal)).ToArray();
                    if (matches.Length > 1) Error("ambiguous option: " + key + " could match " + string.Join(", ", matches.Select(p => p.Flag)));
                    if (matches.Length == 1) action = matches[0].Action;
                }
                if (action is null)
                {
                    extras.Add(token); continue;
                }
                if (action.Kind != "store" && inline is not null) Error("argument " + Label(action) + ": ignored explicit argument " + PyRepr.Repr(inline));
                if (action.Kind == "help") { PySystem.Write(PySystem.Stdout, Help()); throw new PySystemExit(0L); }
                if (action.Kind == "store")
                {
                    if (inline is null)
                    {
                        if (i + 1 >= tokens.Count || LooksOptional(tokens[i + 1]) || tokens[i + 1] == "--")
                            Error("argument " + Label(action) + ": expected one argument");
                        inline = tokens[++i];
                    }
                    result.SetAttr(action.Dest, Convert(action, inline));
                }
                else result.SetAttr(action.Dest, action.Kind == "store_true");
            }
            else
            {
                if (position >= positional.Length) { extras.Add(token); continue; }
                action = positional[position++]; result.SetAttr(action.Dest, Convert(action, token));
            }
            seen.Add(action);
        }
        string[] missing = _actions.Where(a => a.Required && !seen.Contains(a)).Select(Label).ToArray();
        if (missing.Length != 0) Error("the following arguments are required: " + string.Join(", ", missing));
        foreach (var action in _actions)
            if (!seen.Contains(action) && action.Default is string text && ReferenceEquals(result.GetAttr(action.Dest), action.Default))
                result.SetAttr(action.Dest, Convert(action, text, false));
        if (extras.Count != 0) Error("unrecognized arguments: " + string.Join(" ", extras));
        return result;
    }
    private bool UsesCardinality => _actions.Any(a => a.Cardinality is not null);
    private void ValidateCardinalityDomain()
    {
        foreach (var action in _actions) RequireCardinalityDomain(action);
    }

    // The existing scalar parser keeps its current callable and choice semantics.
    // This new action allocation phase is limited to known builtins and primitive values;
    // an arbitrary converter/choice object must not gain a new invocation path.
    private static bool Primitive(object? value) =>
        value is null or PyNone or string or bool or int or long or System.Numerics.BigInteger or double;
    private static bool PrimitiveSequence(object? value)
    {
        if (value is null || value.GetType() != typeof(PyList) && value.GetType() != typeof(PyTuple)) return false;
        var iterator = PyIter.Create(value);
        while (iterator.MoveNext()) if (!Primitive(iterator.Current())) return false;
        return true;
    }
    private static void RequireCardinalityDomain(PyArgparseAction action)
    {
        if (action.Convert is not (null or PyNone)
            && !ReferenceEquals(action.Convert, PyType.Get("int"))
            && !ReferenceEquals(action.Convert, PyType.Get("str")))
            throw new PyNotImplementedError("argparse positional cardinality requires native int or str conversion");
        if (!Primitive(action.Default) && !PrimitiveSequence(action.Default))
            throw new PyNotImplementedError("argparse positional cardinality requires primitive defaults");
        if (action.Choices is not (null or PyNone) && !PrimitiveSequence(action.Choices))
            throw new PyNotImplementedError("argparse positional cardinality requires primitive list or tuple choices");
    }

    // Null marks an ordinary positional token. An empty candidate list is an
    // unknown optional. Classification is pure, independent of action conversion.
    private sealed record OptionCandidate(PyArgparseAction Action, string Flag, string? Inline, bool Equal);
    private List<OptionCandidate>? ClassifyCardinalityOption(string token)
    {
        if (token.Length < 2 || token[0] != '-') return null;
        foreach (var action in _actions)
            if (action.Flags.Contains(token)) return [new(action, token, null, false)];
        int equals = token.IndexOf('=');
        string key = equals < 0 ? token : token[..equals];
        string? attached = equals < 0 ? null : token[(equals + 1)..];
        if (equals >= 0)
            foreach (var action in _actions)
                if (action.Flags.Contains(key)) return [new(action, key, attached, true)];
        var candidates = new List<OptionCandidate>();
        bool longOption = token[1] == '-';
        foreach (var action in _actions)
            foreach (string flag in action.Flags)
            {
                if (!longOption && flag == token[..2])
                    candidates.Add(new(action, flag, token[2..], false));
                else if (_abbreviate && flag.StartsWith(key, StringComparison.Ordinal))
                    candidates.Add(new(action, flag, attached, equals >= 0));
            }
        if (candidates.Count != 0) return candidates;
        if (NegativeNumber(token) && !_actions.Any(a => a.Flags.Any(NegativeNumber))) return null;
        if (token.Contains(' ')) return null;
        return candidates;
    }

    private object ParseCardinality(List<string> tokens, PyArgparseNamespace result)
    {
        ValidateCardinalityDomain();
        foreach (var action in _actions)
            if (action.Kind != "help" && !result.Contains(action.Dest)) result.SetAttr(action.Dest, action.Default);

        var classified = new List<OptionCandidate>?[tokens.Count];
        int separator = -1;
        for (int i = 0; i < tokens.Count; i++)
        {
            if (tokens[i] == "--") { separator = i; break; }
            classified[i] = ClassifyCardinalityOption(tokens[i]);
        }
        var seen = new HashSet<PyArgparseAction>();
        var positional = _actions.Where(a => a.Positional).ToArray();
        int position = 0, cursor = 0;
        var extras = new List<string>();
        while (cursor < tokens.Count)
        {
            if (classified[cursor] is { } choices)
            {
                cursor = ConsumeCardinalityOption(tokens, classified, separator, cursor, choices, result, seen, extras);
                continue;
            }
            int end = cursor;
            while (end < tokens.Count && classified[end] is null) end++;
            cursor = ConsumePositionals(tokens, cursor, end, separator, positional, ref position, result, seen, extras);
        }
        ConsumePositionals(tokens, tokens.Count, tokens.Count, separator, positional, ref position, result, seen, extras);
        string[] missing = _actions.Where(a => a.Required && !seen.Contains(a)).Select(CardinalityLabel).ToArray();
        if (missing.Length != 0) Error("the following arguments are required: " + string.Join(", ", missing));
        foreach (var action in _actions)
            if (!seen.Contains(action) && action.Default is string text && ReferenceEquals(result.GetAttr(action.Dest), action.Default))
                result.SetAttr(action.Dest, CardinalityConvert(action, text));
        if (extras.Count != 0) Error("unrecognized arguments: " + string.Join(" ", extras));
        return result;
    }

    private int ConsumeCardinalityOption(List<string> tokens, List<OptionCandidate>?[] classified, int separator,
        int start, List<OptionCandidate> choices, PyArgparseNamespace result, HashSet<PyArgparseAction> seen, List<string> extras)
    {
        if (choices.Count == 0) { extras.Add(tokens[start]); return start + 1; }
        if (choices.Count > 1) Error("ambiguous option: " + tokens[start] + " could match " + string.Join(", ", choices.Select(c => c.Flag)));
        OptionCandidate current = choices[0];
        var actions = new List<(PyArgparseAction Action, string? Value)>();
        int stop = start + 1;
        // Validate/allocate a complete short cluster before executing any of its actions.
        while (true)
        {
            var action = current.Action;
            string? inline = current.Inline;
            if (inline is null)
            {
                if (action.Kind == "store")
                {
                    if (stop >= tokens.Count || stop == separator || classified[stop] is not null)
                        Error("argument " + CardinalityLabel(action) + ": expected one argument");
                    inline = tokens[stop++];
                }
                actions.Add((action, inline)); break;
            }
            if (action.Kind == "store") { actions.Add((action, inline)); break; }
            if (current.Flag.Length < 2 || current.Flag[1] == '-' || inline.Length == 0 || current.Equal || inline[0] == '-')
                Error("argument " + CardinalityLabel(action) + ": ignored explicit argument " + PyRepr.Repr(inline));
            actions.Add((action, null));
            string nextFlag = "-" + inline[0];
            var next = _actions.FirstOrDefault(a => a.Flags.Contains(nextFlag));
            if (next is null) { extras.Add("-" + inline); break; }
            string tail = inline[1..];
            bool equal = tail.StartsWith('=');
            current = new(next, nextFlag, tail.Length == 0 ? null : equal ? tail[1..] : tail, equal);
        }
        foreach (var (action, value) in actions)
        {
            if (action.Kind == "help") { PySystem.Write(PySystem.Stdout, Help()); throw new PySystemExit(0L); }
            result.SetAttr(action.Dest, action.Kind == "store" ? CardinalityScalar(action, value!) : action.Kind == "store_true");
            seen.Add(action);
        }
        return stop;
    }

    private static string CardinalityLabel(PyArgparseAction action) =>
        action.Positional ? action.Metavar ?? action.Dest : string.Join('/', action.Flags);
    private object? CardinalityConvert(PyArgparseAction action, string text)
    {
        object? converter = action.Convert;
        if (converter is null or PyNone) return text;
        // Validators admit only exact native int/str. All choice checks are later
        // than conversions of the complete argument list.
        var type = (PyType)converter;
        try { return PyOps.CallValue(type, [text], [], []); }
        catch (PyException error) when (error is PyValueError or PyTypeError)
        {
            Error("argument " + CardinalityLabel(action) + ": invalid " + type.Name
                + " value: " + PyRepr.Repr(text));
            return null;
        }
    }

    private static int Minimum(PyArgparseAction action) => action.Cardinality is "?" or "*" ? 0 : 1;
    private static int Maximum(PyArgparseAction action, int available) =>
        action.Cardinality is "*" or "+" ? available : Math.Min(available, 1);

    // Consume a contiguous positional run. Match the longest feasible prefix of
    // remaining positional actions, greedily reserving minimum counts for its suffix.
    // Ordinary ?, *, +, scalar have interval cardinalities, so this needs O(actions+tokens)
    // rather than constructing regex/backtracking. Options delimit runs (not intermixed parsing).
    private int ConsumePositionals(List<string> tokens, int start, int end, int separator,
        PyArgparseAction[] actions, ref int position, PyArgparseNamespace result,
        HashSet<PyArgparseAction> seen, List<string> extras)
    {
        int count = end - start - (separator >= start && separator < end ? 1 : 0);
        int prefix = position, minimum = 0;
        while (prefix < actions.Length)
        {
            int next = Minimum(actions[prefix]);
            if (next > count - minimum) break;
            minimum += next; prefix++;
        }
        var allocations = new int[prefix - position];
        int available = count;
        for (int j = 0; j < allocations.Length; j++)
        {
            var action = actions[position + j];
            minimum -= Minimum(action);
            int take = Maximum(action, available - minimum);
            allocations[j] = take; available -= take;
        }
        // CPython 3.12 leaves zero-length suffix actions available for the next
        // positional run if an option follows. CPython 3.9 consumes them here.
        int used = allocations.Length;
        if (end < tokens.Count)
            while (used > 0 && allocations[used - 1] == 0) used--;

        int cursor = start;
        for (int j = 0; j < used; j++)
        {
            var action = actions[position++];
            var words = new List<string>(allocations[j]);
            for (int k = 0; k < allocations[j]; k++)
            {
                if (cursor == separator) cursor++;
                words.Add(tokens[cursor++]);
            }
            // The marker is not an argument value, even when captured at a
            // boundary by a zero-token positional. Later literal "--" remains a value.
            if (cursor == separator) cursor++;
            result.SetAttr(action.Dest, CardinalityValue(action, words));
            seen.Add(action);
        }
        for (; cursor < end; cursor++) extras.Add(tokens[cursor]);
        return end;
    }

    private object? CardinalityValue(PyArgparseAction action, List<string> words)
    {
        if (action.Cardinality is "*" or "+")
        {
            if (words.Count == 0)
            {
                if (action.Default is null or PyNone) return new PyList();
                CardinalityChoice(action, action.Default);
                return action.Default;
            }
            // Convert all supplied values before checking individual choices.
            var values = new List<object?>(words.Count);
            foreach (string word in words) values.Add(CardinalityConvert(action, word));
            foreach (object? value in values) CardinalityChoice(action, value);
            return new PyList(values);
        }
        if (words.Count != 0) return CardinalityScalar(action, words[0]);
        return action.Default is string text ? CardinalityScalar(action, text) : action.Default;
    }
    private object? CardinalityScalar(PyArgparseAction action, string text)
    {
        object? result = CardinalityConvert(action, text);
        CardinalityChoice(action, result);
        return result;
    }
    private void CardinalityChoice(PyArgparseAction action, object? value)
    {
        if (action.Choices is null or PyNone || PyOps.Contains(action.Choices, value)) return;
        var descriptions = new List<string>();
        var iterator = PyIter.Create(action.Choices);
        while (iterator.MoveNext()) descriptions.Add(PyRepr.Str(iterator.Current()));
        Error("argument " + CardinalityLabel(action) + ": invalid choice: " + PyRepr.Repr(PyRepr.Str(value))
            + " (choose from " + string.Join(", ", descriptions) + ")");
    }

    private bool LooksOptional(string value)
    {
        if (value.Length < 2 || value[0] != '-') return false;
        if (NegativeNumber(value) &&
            !_actions.Any(a => a.Flags.Any(f => NegativeNumber(f)))) return false;
        return true;
    }
    private static bool NegativeNumber(string text) =>
        System.Text.RegularExpressions.Regex.IsMatch(text, @"^-([0-9]+|[0-9]*\.[0-9]+)$", System.Text.RegularExpressions.RegexOptions.CultureInvariant);
    private object? Convert(PyArgparseAction action, string text, bool checkChoices = true)
    {
        object? value = text;
        if (action.Convert is not (null or PyNone))
        {
            try { value = PyOps.CallValue(action.Convert, [text], [], []); }
            catch (PyException exception) when (exception is PyValueError or PyTypeError)
            {
                string type;
                try { type = PyCast.ToStr(PyObject.GetAttr(action.Convert, "__name__")); }
                catch (PyAttributeError) { type = PyRepr.Repr(action.Convert); }
                Error("argument " + Label(action) + ": invalid " + type + " value: " + PyRepr.Repr(text));
            }
        }
        if (checkChoices && action.Choices is not (null or PyNone))
        {
            bool found = PyOps.Contains(action.Choices, value);
            if (!found) Error("argument " + Label(action) + ": invalid choice: " + PyRepr.Repr(value) + " (choose from " + ChoiceNames(action, true) + ")");
        }
        return value;
    }
    private static string Label(PyArgparseAction action) => action.Positional ? action.Dest : string.Join('/', action.Flags);
    private void Error(string message)
    {
        PySystem.Write(PySystem.Stderr, Usage());
        PySystem.Write(PySystem.Stderr, _prog + ": error: " + message + "\n");
        throw new PySystemExit(2L);
    }
}
