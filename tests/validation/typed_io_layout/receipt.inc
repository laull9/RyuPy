        // 临时诊断构建，未更改入站 PE。逐次记下 CLR 调用栈中实际执行的外部方法。
        if (Environment.GetEnvironmentVariable("CIL_RECEIPT_PATH") is string sink)
        {
            foreach (var frame in new System.Diagnostics.StackTrace().GetFrames())
            {
                var m = frame.GetMethod();
                if (m?.DeclaringType is null) continue;
                var a = m.Module.Assembly.GetName().Name;
                if (a is null || a.StartsWith("RyuPy.", StringComparison.Ordinal) ||
                    a.StartsWith("System.", StringComparison.Ordinal)) continue;
                byte[]? body = m.GetMethodBody()?.GetILAsByteArray();
                if (body is null) continue;
                string digest = Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(body));
                System.IO.File.AppendAllText(sink, $"{file}\t{function}\t{a}\t{m.Module.ModuleVersionId}\t{m.MetadataToken:x8}\t{m.Name}\t{frame.GetILOffset()}\t{digest}\n");
                break;
            }
        }
