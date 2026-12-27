using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Windows.Forms;
[assembly: AssemblyTitle("SubMintAI")]
[assembly: AssemblyDescription("SubMintAI 字幕助手")]
[assembly: AssemblyVersion("1.0.0.0")]
internal static class Launcher
{
    private static string Quote(string value)
    {
        return "\"" + System.Text.RegularExpressions.Regex.Replace(value,
            "(\\\\*)\"", "$1$1\\\"").TrimEnd('\0') +
            new string('\\', value.Length - value.TrimEnd('\\').Length) + "\"";
    }
    [STAThread]
    private static int Main(string[] args)
    {
        string root = AppDomain.CurrentDomain.BaseDirectory;
        string python = Path.Combine(root, ".submint", "Scripts", "pythonw.exe");
        string script = Path.Combine(root, "app", "subtitle_gui.py");
        try
        {
            if (!File.Exists(python) || !File.Exists(script))
                throw new FileNotFoundException("未找到字幕程序或 Python 环境，请按 README 配置。");
            var start = new ProcessStartInfo(python);
            start.Arguments = Quote(script);
            foreach (string arg in args) start.Arguments += " " + Quote(arg);
            start.WorkingDirectory = root;
            start.UseShellExecute = false;
            start.CreateNoWindow = true;
            start.WindowStyle = ProcessWindowStyle.Hidden;
            start.EnvironmentVariables["PYTHONUTF8"] = "1";
            start.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
            using (Process process = Process.Start(start))
            {
                if (process.WaitForExit(1500) && process.ExitCode != 0)
                    throw new Exception("程序启动失败，退出码：" + process.ExitCode);
            }
            return 0;
        }
        catch (Exception e)
        {
            MessageBox.Show(e.Message, "SubMintAI", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }
}
