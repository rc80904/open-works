# LocalVoiceWorker

从本地语音扩展独立整理的 .NET 9 Windows 工作进程，使用 sherpa-onnx 2.0.3。在此目录执行 `dotnet build -c Release`。不含 [OpenGameTTS](https://github.com/kazaxc/OpenGameTTS) 界面、语音模型或个人短语。

宿主先建立本机双向命名管道，再运行 `LocalVoiceWorker.exe <管道名> <模型.onnx>`。模型目录需包含 tokens.txt，Kokoro 还需要 voices.bin、espeak-ng-data 和中英词典，VITS 使用 lexicon.txt。文件名见源码。

协议使用 .NET BinaryReader / BinaryWriter。进程先返回 Int32 标识 0x4F475454、Int32 说话人数和 Boolean 是否为 Kokoro。每次请求写入 Int32 说话人序号及字符串，响应是 Int32 采样率、Int32 字节数及对应的 PCM16 数据。
