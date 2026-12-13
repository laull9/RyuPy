
    [Fact]
    public void RealMethodPicAndSavedValueUseSameLocalReceiver()
    {
        foreach (var error in new PyBaseException[] { new("BaseException", "root"), new PyValueError("local") })
        {
            var tail = Seed(new PyValueError("seed"), "source", 19);
            var saved = Method(error);
            Assert.Same(error, Call(saved, tail));
            Assert.Same(error, PyOps.CallMethod(error, "with_traceback", [PyNone.Instance], [], []));
            Assert.Same(PyNone.Instance, PyErrors.ExceptionTraceback(error));
            Assert.Same(error, PyPic.CallMethod1(1, error, "with_traceback", tail));
            Assert.Same(tail, PyErrors.ExceptionTraceback(error));
            Assert.Same(error, PyPic.CallCapturedMethod1(1, false, error, "with_traceback", PyNone.Instance));
            Assert.Throws<PyTypeError>(() => PyOps.CallMethod(error, "with_traceback", [1L], [], []));
            Assert.Throws<PyAttributeError>(() => PyOps.CallMethod(error, "unrelated", [], [], []));
            error.ForeignObject = new PyForeignModuleStateTests.ForeignModule();
            Assert.Throws<PyAttributeError>(() => PyOps.CallMethod(error, "with_traceback", [tail], [], []));
            Assert.Null(error.NativeTraceback!.Head);
        }
    }

    [Fact]
    public void MutableReceiverAndClassOverridesStayAuthoritative()
    {
        var target = new PyGetoptError("msg", "");
        var saved = Method(target);
        var shadow = PyNativeFunctions.CreateUnary("shadow", static arg => arg);
        PyObject.SetAttr(target, "with_traceback", shadow);
        Assert.Same(shadow, Method(target));
        Assert.Equal(123L, PyPic.CallMethod1(3, target, "with_traceback", 123L));
        Assert.Same(target, Call(saved, PyNone.Instance));
        PyObject.SetAttr(target, "with_traceback", PyNone.Instance);
        Assert.Throws<PyTypeError>(() => PyPic.CallMethod1(3, target, "with_traceback", 123L));
        PyObject.DelAttr(target, "with_traceback");
        Assert.Same(target, PyPic.CallMethod1(3, target, "with_traceback", PyNone.Instance));

        var derived = new PyValueError("derived");
        var cls = new PyClass("Child");
        derived.BindPythonClass(cls);
        PyObject.SetAttr(cls, "with_traceback", new PyStaticMethod(shadow));
        Assert.Equal(17L, PyPic.CallMethod1(3, derived, "with_traceback", 17L));
        PyObject.SetAttr(derived, "with_traceback", saved);
        Assert.Same(target, PyPic.CallMethod1(3, derived, "with_traceback", PyNone.Instance));
        var getter = PyNativeFunctions.CreateUnary("getter", self => ReferenceEquals(self, derived) ? shadow : null);
        PyObject.SetAttr(cls, "with_traceback", new PyProperty(getter));
        Assert.Equal(29L, PyPic.CallMethod1(3, derived, "with_traceback", 29L));
    }
