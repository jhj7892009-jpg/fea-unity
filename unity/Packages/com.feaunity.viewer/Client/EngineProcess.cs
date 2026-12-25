// 계산 엔진(feaengine)을 별도 프로그램으로 켜고 끈다.
// 엔진과 Unity는 서로 다른 프로그램이며 127.0.0.1 통신으로만 대화한다.
// SPDX-License-Identifier: GPL-3.0-or-later (Unity 예외는 LICENSE.md)
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Threading.Tasks;

namespace FeaUnity.Client
{
    public sealed class FeaException : Exception
    {
        public FeaException(string message) : base(message) { }
    }

    public sealed class EngineProcess : IDisposable
    {
        readonly Process process;
        public EngineClient Client { get; private set; }

        EngineProcess(Process p) { process = p; }

        public bool Running
        {
            get { try { return !process.HasExited; } catch (InvalidOperationException) { return false; } }
        }

        /// <summary>후보 폴더 중 엔진이 들어 있는 첫 폴더를 찾는다.</summary>
        public static string FindFolder(IEnumerable<string> candidates)
        {
            foreach (var c in candidates)
                if (!string.IsNullOrEmpty(c) && File.Exists(Path.Combine(c, "feaengine", "__init__.py")))
                    return Path.GetFullPath(c);
            return null;
        }

        /// <summary>setup_engine이 만든 전용 Python을 찾는다.</summary>
        public static string FindPython(string folder)
        {
            foreach (var p in new[] { Path.Combine(folder, ".venv", "Scripts", "python.exe"), Path.Combine(folder, ".venv", "bin", "python") })
                if (File.Exists(p)) return p;
            return null;
        }

        public static async Task<EngineProcess> StartAsync(string folder, string python = null, int timeoutMs = 60000)
        {
            if (string.IsNullOrEmpty(python)) python = FindPython(folder);
            if (python == null)
                throw new FeaException("엔진이 아직 설치되지 않았습니다. engine 폴더의 setup_engine.bat을 먼저 실행하세요.");
            var info = new ProcessStartInfo(python, "-u -m feaengine serve --watch-stdin")
            {
                WorkingDirectory = folder,
                UseShellExecute = false,
                CreateNoWindow = true,
                RedirectStandardInput = true,           // Unity가 꺼지면 이 연결이 닫히고 엔진도 스스로 꺼진다
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                StandardOutputEncoding = Encoding.UTF8,
                StandardErrorEncoding = Encoding.UTF8,
            };
            info.EnvironmentVariables["PYTHONUTF8"] = "1";
            info.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
            var p = new Process { StartInfo = info };
            var errors = new StringBuilder();
            p.ErrorDataReceived += (s, e) => { if (e.Data != null) lock (errors) errors.AppendLine(e.Data); };
            try { p.Start(); }
            catch (Exception e) { throw new FeaException("엔진을 켜지 못했습니다: " + e.Message); }
            p.BeginErrorReadLine();
            var engine = new EngineProcess(p);

            var line = Task.Run(() => p.StandardOutput.ReadLine());
            var first = await Task.WhenAny(line, Task.Delay(timeoutMs)).ConfigureAwait(false);
            string[] w = first == line ? (line.Result ?? "").Split(' ') : Array.Empty<string>();
            if (w.Length != 3 || w[0] != "FEA_READY")
            {
                engine.Dispose();
                lock (errors) throw new FeaException("엔진이 시작되지 않았습니다. " + Tail(errors.ToString(), 400));
            }
            engine.Client = new EngineClient(int.Parse(w[1]), w[2]);
            return engine;
        }

        static string Tail(string s, int n) => s.Length <= n ? s : s.Substring(s.Length - n);

        public void Dispose()
        {
            Client?.Dispose();
            try
            {
                if (!process.HasExited)
                {
                    process.StandardInput.Close();
                    if (!process.WaitForExit(2000)) process.Kill();
                }
            }
            catch (Exception) { /* 이미 꺼진 경우 */ }
            process.Dispose();
        }
    }
}
