$ErrorActionPreference = "Stop"

$launcherDirectory = Split-Path -Parent $MyInvocation.MyCommand.Path
$projectDirectory = (Resolve-Path (Join-Path $launcherDirectory "..\..")).Path
$sourcePath = Join-Path $launcherDirectory "CommanderDeckInsightLauncher.cs"
$outputPath = Join-Path $projectDirectory "CommanderDeckInsight.exe"

if (Test-Path -LiteralPath $outputPath) {
    throw "输出文件已经存在：$outputPath。请先移动旧文件，再重新构建。"
}

$compilerPath = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if (-not (Test-Path -LiteralPath $compilerPath)) {
    throw "未找到 Windows C# 编译器：$compilerPath"
}

& $compilerPath /nologo /target:exe /optimize+ "/out:$outputPath" $sourcePath
if ($LASTEXITCODE -ne 0) {
    throw "启动器编译失败，退出码：$LASTEXITCODE"
}
Write-Output "已生成：$outputPath"
