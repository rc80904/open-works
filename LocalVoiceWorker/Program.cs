if (args.Length != 2)
{
    System.Console.Error.WriteLine("Usage: LocalVoiceWorker <pipe-name> <model.onnx>");
    return 2;
}
return OpenGameTTS.Desktop.LocalVoiceWorker.Run(args[0], args[1]);
