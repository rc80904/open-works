param([switch]$Authorized)
$ErrorActionPreference = 'Stop'
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = [Security.Principal.WindowsPrincipal]$identity
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    $argsForShell = '-NoProfile -ExecutionPolicy Bypass -File "' + $PSCommandPath + '" -Authorized'
    Start-Process -FilePath powershell.exe -ArgumentList $argsForShell -Verb RunAs -Wait -WindowStyle Hidden
    $log = Join-Path $PSScriptRoot 'data\run\firewall.log'
    if (Test-Path -LiteralPath $log) { Get-Content -Encoding UTF8 -LiteralPath $log }
    return
}
$infoPath = Join-Path $PSScriptRoot 'data\run\phone.json'
if (-not (Test-Path -LiteralPath $infoPath)) { throw 'First start Start-iPhone.bat.' }
$info = Get-Content -Raw -Encoding UTF8 -LiteralPath $infoPath | ConvertFrom-Json
$localIP = [Net.IPAddress]::Parse([string]$info.address)
$c = Get-NetIPAddress -IPAddress $localIP.ToString() -AddressFamily IPv4 -ErrorAction Stop | Select-Object -First 1
if ($c.InterfaceAlias -ne $info.alias -or [int]$info.port -ne 19570) { throw 'Wi-Fi changed. Restart Start-iPhone.bat.' }
$rule = 'Lexora iPhone - personal Wi-Fi'
$gateway = Get-NetIPConfiguration -InterfaceIndex $c.InterfaceIndex
if (-not $gateway.IPv4DefaultGateway) { throw 'No IPv4 gateway on current adapter.' }
$octets = $localIP.GetAddressBytes()
$remaining = [int]$c.PrefixLength
for ($i=0;$i -lt 4;$i++) {
    $bits = [Math]::Min(8,[Math]::Max(0,$remaining))
    $octets[$i] = [byte]($octets[$i] -band ([int](256 - [Math]::Pow(2,8-$bits))))
    $remaining -= 8
}
$networkIP = [Net.IPAddress]::new($octets)
$range = "$($networkIP.ToString())/$($c.PrefixLength)"
$rulePath = Join-Path $PSScriptRoot 'data\run\firewall.log'
try {
    $existing = Get-NetFirewallRule -Name Lexora-iPhone-19570 -ErrorAction SilentlyContinue
    if ($existing) { Remove-NetFirewallRule -InputObject $existing }
    New-NetFirewallRule -Name Lexora-iPhone-19570 -DisplayName $rule -Direction Inbound -Action Allow -Enabled True -Profile Private,Public -Protocol TCP -LocalPort 19570 -LocalAddress $localIP.ToString() -RemoteAddress $range -InterfaceAlias $c.InterfaceAlias | Out-Null
    "Allowed $($localIP.ToString()):19570 for $range on $($c.InterfaceAlias)." | Set-Content -LiteralPath $rulePath -Encoding utf8
} catch {
    "Firewall setup failed: $($_.Exception.Message)" | Set-Content -LiteralPath $rulePath -Encoding utf8
    throw
}

