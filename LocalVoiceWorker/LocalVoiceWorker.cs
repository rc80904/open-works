using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Pipes;
using System.Linq;
using SherpaOnnx;

namespace OpenGameTTS.Desktop;

internal static class LocalVoiceWorker
{
    public static int Run(string pipeName, string model)
    {
        try
        {
            using var pipe = new NamedPipeClientStream(".", pipeName, PipeDirection.InOut);
            pipe.Connect(5000);
            using var reader = new BinaryReader(pipe);
            using var writer = new BinaryWriter(pipe);
            var config = new OfflineTtsConfig();
            var folder = Path.GetDirectoryName(model)!;
            var voices = Path.Combine(folder, "voices.bin");
            var tokens = Path.Combine(folder, "tokens.txt");
            var kokoro = File.Exists(voices) && !File.Exists(Path.Combine(folder, "lexicon.txt"));
            if (kokoro)
            {
                config.Model.Kokoro.Model = model;
                config.Model.Kokoro.Voices = voices;
                config.Model.Kokoro.Tokens = tokens;
                config.Model.Kokoro.DataDir = Path.Combine(folder, "espeak-ng-data");
                config.Model.Kokoro.Lexicon = string.Join(",", Path.Combine(folder, "lexicon-us-en.txt"),
                    Path.Combine(folder, "lexicon-zh.txt"));
            }
            else
            {
                config.Model.Vits.Model = model;
                config.Model.Vits.Tokens = tokens;
                config.Model.Vits.Lexicon = Path.Combine(folder, "lexicon.txt");
            }
            config.Model.NumThreads = Math.Min(2, Environment.ProcessorCount);
            config.Model.Provider = "cpu";
            config.RuleFsts = string.Join(",", new[] { "date.fst", "number.fst", "phone.fst", "new_heteronym.fst" }
                .Select(name => Path.Combine(folder, name)).Where(File.Exists));
            using var tts = new OfflineTts(config);
            var numSpeakers = Math.Max(1, tts.NumSpeakers);
            var defaultSpeaker = kokoro && numSpeakers > 58 ? 58 : 0;
            var shortClips = new Dictionary<(int Speaker, string Text), (int Rate, short[] Pcm)>();

            // Warm up inference and verify the model can produce Chinese speech before accepting it.
            var probe = tts.Generate(kokoro ? "你好, hello." : "你好。", 1.0f, defaultSpeaker);
            if (probe.SampleRate <= 0 || probe.Samples.Length == 0) return 1;
            writer.Write(0x4F475454);
            writer.Write(numSpeakers);
            writer.Write(kokoro);
            writer.Flush();

            while (pipe.IsConnected)
            {
                var requestedSpeaker = reader.ReadInt32();
                var speaker = requestedSpeaker >= 0 && requestedSpeaker < numSpeakers ? requestedSpeaker : defaultSpeaker;
                var text = reader.ReadString();
                var trimmed = text.Trim();
                var singleHan = trimmed.Length > 0 && IsHan(trimmed[0]) &&
                    (trimmed.Length == 1 ||
                     (trimmed.Length == 2 && trimmed[1] is '，' or ',' or '。' or '！' or '？' or '.' or '!' or '?'));
                if (singleHan && trimmed.Length == 1) trimmed += kokoro ? "，" : "。";
                var cacheKey = (speaker, trimmed);
                if (!singleHan || !shortClips.TryGetValue(cacheKey, out var clip))
                {
                    clip = GenerateClip(tts, singleHan ? trimmed : text, speaker);
                    if (singleHan)
                    {
                        // Some models occasionally produce silence for a lone
                        // interjection. Try another ending before playback.
                        foreach (var ending in new[] { '。', '！', '，' })
                        {
                            if (HasSpeech(clip.Pcm)) break;
                            if (trimmed[1] == ending) continue;
                            clip = GenerateClip(tts, string.Concat(trimmed[0], ending), speaker);
                        }
                        if (HasSpeech(clip.Pcm))
                        {
                            clip = (clip.Rate, PrepareSingleCharacter(clip.Pcm, clip.Rate));
                            if (shortClips.Count == 64) shortClips.Clear();
                            shortClips[cacheKey] = clip;
                        }
                    }
                }

                var (rate, pcmClip) = clip;
                writer.Write(rate);
                writer.Write(pcmClip.Length * sizeof(short));
                writer.Write(System.Runtime.InteropServices.MemoryMarshal.AsBytes(pcmClip.AsSpan()));
                writer.Flush();
            }
            return 0;
        }
        catch (EndOfStreamException) { return 0; }
        catch (Exception) { return 1; }
    }

    private static bool IsHan(char ch) => ch is >= '\u3400' and <= '\u4DBF' or >= '\u4E00' and <= '\u9FFF';

    private static bool HasSpeech(short[] pcm) => Array.Exists(pcm, sample => Math.Abs((int)sample) >= 220);

    private static (int Rate, short[] Pcm) GenerateClip(OfflineTts tts, string text, int speaker)
    {
        var audio = tts.Generate(text, 1.0f, speaker);
        var samples = audio.Samples;
        var pcm = new short[samples.Length];
        for (var i = 0; i < samples.Length; i++)
            pcm[i] = (short)(Math.Clamp(samples[i], -1f, 1f) * short.MaxValue);
        return (audio.SampleRate, CleanLeadingArtifacts(pcm, audio.SampleRate));
    }

    private static short[] CleanLeadingArtifacts(short[] pcm, int rate)
    {
        if (pcm.Length == 0 || rate <= 0) return pcm;

        var clipPeak = 0;
        foreach (var sample in pcm) clipPeak = Math.Max(clipPeak, Math.Abs((int)sample));
        if (clipPeak < 400)
        {
            ApplyEdgeFade(pcm, rate);
            return pcm;
        }

        var frameLen = Math.Max(1, rate * 20 / 1000);
        var maxScanSamples = Math.Min(pcm.Length, frameLen * 12);
        var silenceRmsLimit = Math.Min(210.0, clipPeak * 0.03);
        var silencePeakLimit = Math.Min(700, clipPeak * 0.10);
        var noiseRmsLimit = Math.Min(260.0, clipPeak * 0.04);
        var noisePeakLimit = Math.Min(950, clipPeak * 0.12);

        var trimStart = 0;
        for (var offset = 0; offset + frameLen <= maxScanSamples; offset += frameLen)
        {
            var end = offset + frameLen;
            var framePeak = 0;
            var sumSq = 0.0;
            var zcr = 0;
            for (var i = offset; i < end; i++)
            {
                var v = (int)pcm[i];
                var av = Math.Abs(v);
                if (av > framePeak) framePeak = av;
                sumSq += (double)v * v;
                if (i > offset && (pcm[i] >= 0) != (pcm[i - 1] >= 0)) zcr++;
            }

            var frameRms = Math.Sqrt(sumSq / frameLen);
            var zcrRate = (double)zcr / frameLen;
            var isSilenceOrDc = frameRms < silenceRmsLimit && framePeak < silencePeakLimit;
            var isHighFreqNoise = zcrRate >= 0.28 && frameRms < noiseRmsLimit && framePeak < noisePeakLimit;
            if (isSilenceOrDc || isHighFreqNoise)
                trimStart = end;
            else
                break;
        }

        var result = trimStart > 0 && trimStart < pcm.Length
            ? pcm.AsSpan(trimStart).ToArray()
            : pcm;
        ApplyEdgeFade(result, rate);
        return result;
    }

    private static void ApplyEdgeFade(short[] pcm, int rate)
    {
        if (pcm.Length == 0 || rate <= 0) return;

        var fadeIn = Math.Min(pcm.Length, rate * 8 / 1000);
        for (var i = 0; i < fadeIn; i++)
            pcm[i] = (short)(pcm[i] * i / fadeIn);

        var fadeOut = Math.Min(pcm.Length, rate * 6 / 1000);
        var tailStart = pcm.Length - fadeOut;
        for (var i = 0; i < fadeOut; i++)
            pcm[tailStart + i] = (short)(pcm[tailStart + i] * (fadeOut - 1 - i) / fadeOut);
    }

    private static short[] PrepareSingleCharacter(short[] pcm, int rate)
    {
        var peak = 0;
        foreach (var sample in pcm) peak = Math.Max(peak, Math.Abs((int)sample));
        if (peak < 220 || rate <= 0) return pcm;

        var threshold = Math.Max(220, peak / 60);
        var first = Array.FindIndex(pcm, sample => Math.Abs((int)sample) >= threshold);
        var last = Array.FindLastIndex(pcm, sample => Math.Abs((int)sample) >= threshold);
        if (first < 0) return pcm;

        // Preserve the consonant onset and leave a short tail for the virtual
        // microphone to finish delivering the word to voice chat.
        var start = Math.Max(0, first - rate * 45 / 1000);
        var length = Math.Max(pcm.Length - start, last - start + 1 + rate * 150 / 1000);
        if (start == 0 && length == pcm.Length) return pcm;

        var result = new short[length];
        pcm.AsSpan(start).CopyTo(result);
        ApplyEdgeFade(result, rate);
        return result;
    }
}
