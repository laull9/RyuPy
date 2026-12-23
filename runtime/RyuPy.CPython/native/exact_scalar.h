/* 精确Unicode布局只读：UTF-16直接保留孤立代理项；不经UTF-8编码，也不执行用户转换钩子。 */
API int64_t rp_unicode_units(PyObject *value, uint16_t *output, int64_t capacity, int codepoints) {
    if (!PyUnicode_CheckExact(value)) { PyErr_SetString(PyExc_TypeError, "exact Unicode required"); return -1; }
    Py_ssize_t length = PyUnicode_GetLength(value);
    if (length < 0) return -1;
    int64_t units = 0;
    for (Py_ssize_t index = 0; index < length; index++) {
        Py_UCS4 scalar = PyUnicode_ReadChar(value, index);
        if (scalar == (Py_UCS4)-1 && PyErr_Occurred()) return -1;
        units += codepoints || scalar > 0xffff ? 2 : 1;
    }
    if (!output) return units;
    if (capacity < units) { PyErr_SetString(PyExc_ValueError, "Unicode output capacity too small"); return -1; }
    int64_t offset = 0;
    for (Py_ssize_t index = 0; index < length; index++) {
        Py_UCS4 scalar = PyUnicode_ReadChar(value, index);
        if (codepoints) { output[offset++] = (uint16_t)(scalar >> 16); output[offset++] = (uint16_t)scalar; }
        else if (scalar <= 0xffff) output[offset++] = (uint16_t)scalar;
        else { scalar -= 0x10000; output[offset++] = (uint16_t)(0xd800 + (scalar >> 10)); output[offset++] = (uint16_t)(0xdc00 + (scalar & 0x3ff)); }
    }
    return units;
}

/* 对齐 slot_tp_hash：仅接受真实整数及子类，超出平台宽度才调用内建整数槽。
   不能通过 PyObject_Hash 或转换协议再次执行用户代码。 */
API int rp_user_hash_result(PyObject *value, int64_t *out) {
    /* 不能将调用前已有的 OverflowError 当成本次溢出清除。 */
    if (PyErr_Occurred()) return -1;
    if (!PyLong_Check(value)) return 0;
    Py_hash_t hash = PyLong_AsSsize_t(value);
    if (hash == -1 && PyErr_Occurred()) {
        if (!PyErr_ExceptionMatches(PyExc_OverflowError)) return -1;
        PyErr_Clear();
        hash = PyLong_Type.tp_hash(value);
        if (PyErr_Occurred()) return -1;
    }
    *out = hash == -1 ? -2 : (int64_t)hash;
    return 1;
}
