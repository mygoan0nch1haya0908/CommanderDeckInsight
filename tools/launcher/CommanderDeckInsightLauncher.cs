using System;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Text;
using System.Threading;

internal static class CommanderDeckInsightLauncher
{
    private const string AnalyzerUrl = "http://127.0.0.1:5000/";

    public static int Main()
    {
        Console.OutputEncoding = Encoding.UTF8;
        string projectRoot = AppContext.BaseDirectory.TrimEnd(Path.DirectorySeparatorChar);
        string pythonPath = Path.Combine(projectRoot, ".venv", "Scripts", "python.exe");
        string runPath = Path.Combine(projectRoot, "run.py");

        if (IsAnalyzerReady())
        {
            OpenBrowser();
            return 0;
        }

        if (!File.Exists(pythonPath))
            return Fail("未找到项目虚拟环境：" + pythonPath + "\n请先按照 README 创建 .venv。");
        if (!File.Exists(runPath))
            return Fail("未找到项目入口文件：" + runPath);

        Console.WriteLine("正在启动 Commander Deck Insight，请稍候……");
        Process server;
        try
        {
            server = Process.Start(new ProcessStartInfo
            {
                FileName = pythonPath,
                Arguments = "-m flask --app run:app run --host 127.0.0.1 --port 5000 --no-debugger --no-reload",
                WorkingDirectory = projectRoot,
                UseShellExecute = false,
            });
        }
        catch (Exception error)
        {
            return Fail("无法启动分析器：" + error.Message);
        }

        for (int attempt = 0; attempt < 120; attempt++)
        {
            if (IsAnalyzerReady())
            {
                Console.WriteLine("分析器已启动：" + AnalyzerUrl);
                OpenBrowser();
                return 0;
            }
            if (server == null || server.HasExited)
                return Fail("Flask 服务提前退出，请查看上方错误信息。");
            Thread.Sleep(250);
        }

        return Fail("等待分析器启动超时。请检查端口 5000 是否被其他程序占用。");
    }

    private static bool IsAnalyzerReady()
    {
        try
        {
            HttpWebRequest request = (HttpWebRequest)WebRequest.Create(AnalyzerUrl);
            request.Timeout = 1000;
            request.ReadWriteTimeout = 1000;
            using (HttpWebResponse response = (HttpWebResponse)request.GetResponse())
            using (StreamReader reader = new StreamReader(response.GetResponseStream()))
                return response.StatusCode == HttpStatusCode.OK && reader.ReadToEnd().Contains("Commander Deck Insight");
        }
        catch
        {
            return false;
        }
    }

    private static void OpenBrowser()
    {
        Process.Start(new ProcessStartInfo(AnalyzerUrl) { UseShellExecute = true });
    }

    private static int Fail(string message)
    {
        Console.Error.WriteLine(message);
        Console.Error.WriteLine("按 Enter 键退出。");
        Console.ReadLine();
        return 1;
    }
}
