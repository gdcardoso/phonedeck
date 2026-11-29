# Instala o PhoneDeck no Windows: dependências + início automático no login (Agendador de Tarefas).
#   powershell -ExecutionPolicy Bypass -File scripts\install.ps1              instala/atualiza e abre a configuração
#   powershell -ExecutionPolicy Bypass -File scripts\install.ps1 -Uninstall   remove o início automático
param([switch]$Uninstall)

$ErrorActionPreference = 'Stop'
$Dir = Split-Path -Parent $PSScriptRoot
$TaskName = 'PhoneDeck'

function Stop-Agent {
  Get-CimInstance Win32_Process -Filter "Name = 'pythonw.exe' OR Name = 'python.exe'" |
    Where-Object { $_.CommandLine -like '*-m phonedeck*' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
}

if ($Uninstall) {
  $PyU = Join-Path $Dir '.venv\Scripts\python.exe'
  if (Test-Path $PyU) { & $PyU -m phonedeck.statusline --disable-all }  # devolve a status line original do Claude
  Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
  Stop-Agent
  Write-Host "`n  PhoneDeck removido do inicio automatico. Configuracoes continuam em $env:APPDATA\PhoneDeck.`n"
  exit 0
}

# 1) uv: baixa o Python certo e as dependencias
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
  $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
}
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
  Write-Host "`n  O PhoneDeck usa o uv (https://docs.astral.sh/uv) para instalar o Python e as dependencias."
  $ans = Read-Host "  Instalar o uv agora? [S/n]"
  if ($ans -and $ans -notmatch '^[SsYy]') { Write-Host "  Instalacao cancelada."; exit 1 }
  powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
  $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
}

Write-Host "`n  Instalando dependencias..."
Push-Location $Dir
try { uv sync --quiet } finally { Pop-Location }

$Py  = Join-Path $Dir '.venv\Scripts\python.exe'
$Pyw = Join-Path $Dir '.venv\Scripts\pythonw.exe'
if (-not (Test-Path $Pyw)) { $Pyw = $Py }
$Port = & $Py -c "from phonedeck.config import load_config; print(load_config()['port'])"

# 2) Inicio automatico no login, sem janela
Stop-Agent
$action    = New-ScheduledTaskAction -Execute $Pyw -Argument '-m phonedeck' -WorkingDirectory $Dir
$trigger   = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
$settings  = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
               -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Principal $principal `
  -Settings $settings -Description 'PhoneDeck: painel no celular' -Force | Out-Null
Start-ScheduledTask -TaskName $TaskName

# 3) Firewall: libera o celular na rede privada (precisa de administrador)
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if ($isAdmin) {
  Get-NetFirewallRule -DisplayName 'PhoneDeck' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
  New-NetFirewallRule -DisplayName 'PhoneDeck' -Direction Inbound -Action Allow -Protocol TCP -LocalPort $Port -Profile Private | Out-Null
  Write-Host "  Firewall liberado na porta $Port (redes privadas)."
} else {
  Write-Host "`n  Se o Windows perguntar sobre o firewall, permita o acesso em 'Redes privadas'."
  Write-Host "  Sua rede Wi-Fi precisa estar marcada como 'Privada' (Configuracoes > Rede e Internet)."
}

# 4) Espera subir e abre a configuracao
$Url = "http://127.0.0.1:$Port/setup"
for ($i = 0; $i -lt 30; $i++) {
  try { Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2 | Out-Null; break } catch { Start-Sleep -Seconds 1 }
}
Write-Host "`n  PhoneDeck instalado e rodando."
Write-Host "  Configuracao e pareamento: $Url"
Write-Host "  Logs: $env:APPDATA\PhoneDeck\phonedeck.log`n"
Start-Process $Url
