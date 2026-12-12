"""只对私有副本插入时钟和计数；源锚点漂移应中止，绝不修改发布源码。"""
from pathlib import Path


def instrument(root):
    def edit(name, edits, extra=''):
        path = root / name
        source = path.read_text()
        for anchor, before, after in edits:
            if anchor == '__before_close__':
                end = '                }\n            }\n            if (!OperatingSystem.IsWindows()) File.SetUnixFileMode('
                assert source.count(end) == 1
                source = source.replace(end, end.replace('\n            }', f'\n                {before}\n            }}'))
                continue
            matches = [line for line in source.splitlines() if line.strip().startswith(anchor)]
            assert len(matches) == 1, (name, anchor)
            line, = matches
            prefix = line[:len(line) - len(line.lstrip())]
            source = source.replace(line + '\n', ''.join(prefix + x + '\n' for x in
                                    [before, line.strip(), after] if x))
        path.write_text(source + extra)

    edit('Program.cs', [
        ('string? root', 'Probe.Enter = Probe.Now();', 'if (Probe.Enabled) Environment.SetEnvironmentVariable("RYUPY_STAGE_TRACE", null);'),
        ('root = PrivateDirectory', '', 'Probe.Ready = Probe.Now();'),
        ('string executable = Payload.Extract', 'Probe.Opened = Probe.Now();', 'Probe.Extracted = Probe.Now();'),
        ('child = Process.Start', 'Probe.Spawn = Probe.Now();', 'Probe.Started = Probe.Now();'),
        ('return child.ExitCode', 'Probe.Exited = Probe.Now();', ''),
        ('catch (Exception error) { Console.Error.WriteLine($"RyuPy onefile 清理失败', '', 'Probe.Finish();'),
    ])
    edit('DecodedPayloadStream.cs', [
        ('var status = decoder.Decompress', 'long t = Probe.Now();',
         'if (Probe.Enabled) { Probe.Decode += Probe.Now() - t; Probe.Calls++; Probe.Raw += written; }'),
        ('int read = input.Read', 't = Probe.Now();',
         'if (Probe.Enabled) { Probe.Input += Probe.Now() - t; Probe.Compressed += read; }'),
    ], Path(__file__).with_name('StageProbe.cs').read_text())
    edit('Payload.cs', [
        ('string path = Path.Combine', '', 'long t = Probe.Now(); if (Probe.Enabled) Probe.Nodes++;'),
        ('Directory.CreateDirectory(path);', '', 'if (Probe.Enabled) Probe.DirectoryIo += Probe.Now() - t;'),
        ('Directory.CreateDirectory(Path.', '', 'if (Probe.Enabled) { Probe.DirectoryIo += Probe.Now() - t; t = Probe.Now(); }'),
        ('ulong remaining = size;', 'if (Probe.Enabled) { Probe.FileIo += Probe.Now() - t; Probe.Files++; }', ''),
        ('output.Write(buffer,', 't = Probe.Now();', 'if (Probe.Enabled) { Probe.Write += Probe.Now() - t; Probe.FileBytes += n; }'),
        ('__before_close__', 't = Probe.Now();', ''),
        ('if (!OperatingSystem.IsWindows()) File.SetUnixFileMode(path,',
         'if (Probe.Enabled) { Probe.FileIo += Probe.Now() - t; t = Probe.Now(); }',
         'if (Probe.Enabled) Probe.Permissions += Probe.Now() - t;'),
        ('// 目录最后赋权', 'long tail = Probe.Now();', ''),
        ('return Path.Combine(root, entry', 'if (Probe.Enabled) Probe.Permissions += Probe.Now() - tail;', ''),
    ])
