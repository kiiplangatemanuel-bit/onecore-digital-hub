$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Dest = Join-Path $env:LOCALAPPDATA "OneCore\POSBridge"
$ConfigDir = Join-Path $env:APPDATA "OneCore\POSBridge"
$Config = Join-Path $ConfigDir "config.json"
$Python = (Get-Command python -ErrorAction Stop).Source
New-Item -ItemType Directory -Force -Path $Dest, $ConfigDir | Out-Null
Copy-Item (Join-Path $Root "bridge.py") $Dest -Force
Copy-Item (Join-Path $Root "requirements.txt") $Dest -Force
$VenvPython = Join-Path $Dest ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) { & $Python -m venv (Join-Path $Dest ".venv") }
& $VenvPython -m pip install --upgrade pip
& $VenvPython -m pip install -r (Join-Path $Dest "requirements.txt")
$CreatedConfig = $false
if (-not (Test-Path $Config)) {
    Copy-Item (Join-Path $Root "config.example.json") $Config
    $CreatedConfig = $true
    Write-Host "Config created at $Config."
}
$Identity = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
& icacls $Config /inheritance:r /grant:r "$($Identity):(R,W)" | Out-Null
if ($CreatedConfig) {
    Write-Host "Edit the config with the approved OneCore device token and printer profiles, then rerun this installer."
    exit 0
}
$ScriptPath = Join-Path $Dest "bridge.py"
$TaskArguments = '"' + $ScriptPath + '" --config "' + $Config + '"'
$Action = New-ScheduledTaskAction -Execute $VenvPython -Argument $TaskArguments -WorkingDirectory $Dest
$Trigger = New-ScheduledTaskTrigger -AtLogOn -User $Identity
$Principal = New-ScheduledTaskPrincipal -UserId $Identity -LogonType Interactive -RunLevel Limited
$Settings = New-ScheduledTaskSettingsSet -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1)
$Task = New-ScheduledTask -Action $Action -Trigger $Trigger -Principal $Principal -Settings $Settings
Register-ScheduledTask -TaskName "OneCore POS Hardware Bridge" -InputObject $Task -Force | Out-Null
Write-Host "Installed. Edit $Config, then start the scheduled task 'OneCore POS Hardware Bridge'."
