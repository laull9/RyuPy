#if NATIVE_ASYNC_GENERATORS
// CPython 3.12 的原生异步生成器协议：业务 yield 与委托 await 的挂起严格分流。
using System;
namespace RyuPy.Runtime;

public static partial class PyOps
{
    /// <summary>仅编译器可构造的产出封套，None 是正常产出。</summary>
    public static object AsyncGeneratorItem(object? value) => new PyAsyncItem(value);

    /// <summary>包装显式状态机。调用工厂不运行函数体。</summary>
    public static object AsyncGeneratorCreate(object state) => state is PyGenerator generator
        ? new PyAsyncGenerator(generator) : throw new PyRuntimeError("invalid async generator state machine");
}

internal sealed class PyAsyncItem(object? value)
{
    internal object? Value { get; } = value;
}

internal sealed class PyAsyncGenerator : PyNativeObject
{
    internal enum Mode { Send, Throw, Close }
    private readonly PyGenerator _generator;
    private Operation? _active;
    private bool _started;

    internal PyAsyncGenerator(PyGenerator generator)
    {
        _generator = generator;
        generator.IsAsyncGenerator = true;
    }
    public override string TypeName => "async_generator";
    internal Operation Next() => new(this, Mode.Send, PyNone.Instance);
    public override object? GetAttr(string name) => name switch
    {
        "ag_running" => _active is not null,
        "__aiter__" => PyNativeFunctions.Create(name, [], [], 0, _ => this),
        "__anext__" => PyNativeFunctions.Create(name, [], [], 0, _ => Next()),
        "asend" => PyNativeFunctions.Create(name, ["value"], [null], 1,
            args => new Operation(this, Mode.Send, args[0]), ["posonly"]),
        "athrow" => PyNativeFunctions.Create(name, ["exception"], [null], 1,
            args => new Operation(this, Mode.Throw, args[0]), ["posonly"]),
        "aclose" => PyNativeFunctions.Create(name, [], [], 0, _ => new Operation(this, Mode.Close, null)),
        _ => throw Missing(name),
    };

    // 每次 anext/asend/athrow/aclose 各自拥有一次性 awaitable；占用跨过内部 await。
    internal sealed class Operation(PyAsyncGenerator owner, Mode mode, object? argument) : PyNativeObject, IPyIterator
    {
        private bool _entered;
        private bool _finished;
        private bool _advancing;
        private object? _current;
        public override string TypeName => mode == Mode.Send ? "async_generator_asend" : "async_generator_athrow";

        private void Release()
        {
            if (ReferenceEquals(owner._active, this)) owner._active = null;
            _finished = true;
        }

        private object? Advance(object? incoming, bool inject)
        {
            if (_finished)
                throw new PyRuntimeError(mode == Mode.Send
                    ? "cannot reuse already awaited __anext__()/asend()"
                    : "cannot reuse already awaited aclose()/athrow()");
            if (_advancing) throw new PyValueError("async generator already executing");
            bool first = !_entered;
            if (first)
            {
                if (owner._active is not null)
                {
                    _finished = true;
                    string action = mode switch { Mode.Close => "aclose", Mode.Throw => "athrow", _ => "anext" };
                    throw new PyRuntimeError($"{action}(): asynchronous generator is already running");
                }
                if (!inject && mode != Mode.Send && incoming is not (null or PyNone))
                    throw new PyRuntimeError("can't send non-None value to a just-started coroutine");
                owner._active = this;
                _entered = true;
            }
            if (owner._generator.IsClosed)
            {
                Release();
                if (mode == Mode.Send) throw new PyStopAsyncIteration();
                throw new PyStopIteration();
            }

            object? value;
            _advancing = true;
            try
            {
                if (inject) value = owner._generator.Throw(incoming);
                else if (first && mode == Mode.Close)
                {
                    // 不能用同步 Close：GeneratorExit 中的 finally 也可以再次 await。
                    value = owner._generator.Throw(new PyGeneratorExit());
                }
                else if (first && mode == Mode.Throw) value = owner._generator.Throw(argument);
                else
                {
                    object? sent = first && incoming is null or PyNone ? argument : incoming;
                    if (!owner._started && sent is not (null or PyNone))
                        throw new PyTypeError("can't send non-None value to a just-started async generator");
                    owner._started = true;
                    value = owner._generator.Send(sent);
                }
            }
            catch (PyStopIteration)
            {
                Release();
                if (mode == Mode.Close) throw new PyStopIteration();
                throw new PyStopAsyncIteration();
            }
            catch (PyGeneratorExit) when (mode == Mode.Close)
            {
                Release();
                throw new PyStopIteration();
            }
            catch
            {
                Release();
                throw;
            }
            finally { _advancing = false; }
            if (value is not PyAsyncItem item) return value;
            Release();
            if (mode == Mode.Close) throw new PyRuntimeError("async generator ignored GeneratorExit");
            throw new PyStopIteration(item.Value);
        }

        internal object? Next(object? fallback = null, bool hasDefault = false)
        {
            try { return Advance(PyNone.Instance, false); }
            catch (PyStopIteration) when (hasDefault) { return fallback; }
        }
        public bool MoveNext()
        {
            try { _current = Next(); return true; }
            catch (PyStopIteration) { _current = null; return false; }
        }
        public object? Current() => _current;
        private object Close()
        {
            // 钉住 3.12：关的是 awaitable，不等同于生成器 aclose；3.13 变更另验。
            _finished = true;
            return PyNone.Instance;
        }
        public override object? GetAttr(string name) => name switch
        {
            "__iter__" or "__await__" => PyNativeFunctions.Create(name, [], [], 0, _ => this),
            "__next__" => PyNativeFunctions.Create(name, [], [], 0, _ => Next()),
            "send" => PyNativeFunctions.Create(name, ["value"], [null], 1, a => Advance(a[0], false), ["posonly"]),
            "throw" => PyNativeFunctions.Create(name, ["exception"], [null], 1, a => Advance(a[0], true), ["posonly"]),
            "close" => PyNativeFunctions.Create(name, [], [], 0, _ => Close()),
            _ => throw Missing(name),
        };
    }
}
#endif
