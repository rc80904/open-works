# Nitrous · 0.20.0-cn.5

[上游 Nitrous](https://github.com/jeremyaliparo/nitrous) 作者 Jeremy Aliparo。补丁包含简体中文界面、对话框及离线运行改动，保留 MIT 许可。仅包含 app 目录差异。

在此目录用 Git 和 .NET SDK 10.0.4xx 执行以下命令。请先核对上游的机型兼容说明。本次只验证编译，未做硬件写入测试。

```powershell
git clone https://github.com/jeremyaliparo/nitrous.git upstream
git -C upstream checkout --detach a3e99479c0dc232f05f50c3bf33b4ce69b7007fd
git -C upstream apply --check ../offline-zh.patch
git -C upstream apply ../offline-zh.patch
cd upstream
dotnet build app/Nitrous.csproj -c Release
```
