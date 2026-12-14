import base64
import json
import subprocess
from functools import lru_cache

# Text is read on stdin and is passed to Speak as plain text.
SCRIPT = """
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Speech
$data = [Console]::In.ReadToEnd() | ConvertFrom-Json
$speaker = [System.Speech.Synthesis.SpeechSynthesizer]::new()
$stream = [System.IO.MemoryStream]::new()
try {
  $voice = $speaker.GetInstalledVoices() | Where-Object {
    $_.Enabled -and $_.VoiceInfo.Culture.Name -eq $data.locale
  } | Select-Object -First 1
  if (-not $voice) { exit 3 }
  $speaker.SelectVoice($voice.VoiceInfo.Name)
  $speaker.Rate = [int]$data.rate
  $speaker.SetOutputToWaveStream($stream)
  $speaker.Speak([string]$data.text)
  [Console]::Write([Convert]::ToBase64String($stream.ToArray()))
} finally {
  $speaker.Dispose()
  $stream.Dispose()
}
"""


@lru_cache(maxsize=200)
def pronounce(text,locale,rate):
    payload=json.dumps({"text":text,"locale":locale,"rate":rate},ensure_ascii=False).encode("utf-8")
    result=subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",SCRIPT],
                          input=payload,capture_output=True,timeout=8,creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode or not result.stdout:
        raise ValueError("未找到所选地区的 Windows 英语语音")
    audio=base64.b64decode(result.stdout)
    if not audio.startswith(b"RIFF"):
        raise ValueError("语音输出格式无效")
    return audio

