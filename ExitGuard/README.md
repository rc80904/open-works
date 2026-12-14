# ExitGuard · 1.0.0

针对 Windows x64 上的 0dcloud 2.0.32+2082。确认结束会话后请求客户端正常退出。不会强制结束客户端，实际关机效果待验证。本项目不含客户端或网络配置。

在本目录用系统 .NET Framework 编译器构建。自检使用模拟流程。

```powershell
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /platform:x64 /optimize+ /r:System.Windows.Forms.dll /out:ExitGuard.exe ExitGuard.cs
(Start-Process ./ExitGuard.exe -ArgumentList '--self-test' -Wait -PassThru).ExitCode
```

启动前通过 CLOUD_CLIENT_DIR 指定包含 0dcloud.exe 的目录，默认 C:\0dcloud。直接运行 ExitGuard.exe 即可。
