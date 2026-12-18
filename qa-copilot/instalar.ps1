# FTD automações QA Copilot: instala o agente neste computador e o deixa iniciar sozinho (Windows 10/11, sem administrador).
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$Site = if ($env:QA_SITE) { $env:QA_SITE } else { 'https://carlos-alexandre-leutz.github.io/ftd-automacoes/qa-copilot' }
$Dest = Join-Path $env:LOCALAPPDATA 'ftd-qa-copilot'
$App = Join-Path $Dest 'app'
Write-Host "-> Instalando em $Dest"
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" | Where-Object { $_.CommandLine -like '*ftd-qa-copilot*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
New-Item -ItemType Directory -Force $App | Out-Null

function Baixar-Zip($url, $destino) {
  $zip = Join-Path $env:TEMP ([IO.Path]::GetRandomFileName() + '.zip')
  Invoke-WebRequest $url -OutFile $zip
  Expand-Archive $zip -DestinationPath $destino -Force
  Remove-Item $zip
}

Write-Host '-> Baixando o agente'
$tmp = Join-Path $env:TEMP 'ftd-qa-copilot-app'; Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
Baixar-Zip "$Site/ftd-qa-copilot-app.zip" $tmp
Copy-Item "$tmp\ftd-qa-copilot\*" $App -Recurse -Force

# Python (versão embutida, só para o agente)
$Py = Join-Path $Dest 'python'
if (-not (Test-Path "$Py\pythonw.exe")) {
  Write-Host '-> Baixando Python (só para o agente)'
  Baixar-Zip 'https://www.python.org/ftp/python/3.12.8/python-3.12.8-embed-amd64.zip' $Py
}
# Node 20 (só para o agente)
$NodeDir = Join-Path $Dest 'node'
if (-not (Test-Path "$NodeDir\node.exe")) {
  Write-Host '-> Baixando Node (só para o agente)'
  Baixar-Zip 'https://nodejs.org/dist/v20.18.1/node-v20.18.1-win-x64.zip' $Dest
  Remove-Item $NodeDir -Recurse -Force -ErrorAction SilentlyContinue
  Rename-Item (Join-Path $Dest 'node-v20.18.1-win-x64') 'node'
}
$env:PATH = "$NodeDir;$env:PATH"
$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $Dest 'browsers'
Write-Host '-> Instalando navegador de teste e Copilot CLI (pode levar alguns minutos)'
Push-Location $App
& "$NodeDir\npm.cmd" install --no-audit --no-fund --loglevel=error
if ($LASTEXITCODE) { throw 'npm install falhou' }
& "$NodeDir\node.exe" .\node_modules\playwright\cli.js install chromium
if ($LASTEXITCODE) { throw 'instalação do navegador falhou' }
Pop-Location

[Environment]::SetEnvironmentVariable('QA_NODE', "$NodeDir\node.exe", 'User')
[Environment]::SetEnvironmentVariable('PLAYWRIGHT_BROWSERS_PATH', $env:PLAYWRIGHT_BROWSERS_PATH, 'User')
$env:QA_NODE = "$NodeDir\node.exe"

# Inicia sozinho ao entrar no Windows e já agora
$acao = New-ScheduledTaskAction -Execute "$Py\pythonw.exe" -Argument "`"$App\server.py`"" -WorkingDirectory $App
$gatilho = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$cfg = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero)
Register-ScheduledTask -TaskName 'FTD automacoes QA Copilot' -Action $acao -Trigger $gatilho -Settings $cfg -Force | Out-Null
Stop-ScheduledTask -TaskName 'FTD automacoes QA Copilot' -ErrorAction SilentlyContinue
Start-ScheduledTask -TaskName 'FTD automacoes QA Copilot'
Start-Sleep 3
try { Invoke-RestMethod http://127.0.0.1:8791/api/versao | Out-Null; Write-Host 'Pronto! Agente rodando. Volte ao site e atualize a pagina.' -ForegroundColor Green }
catch { Write-Host 'O agente nao respondeu. Reinicie o Windows ou abra o Agendador de Tarefas e rode "FTD automacoes QA Copilot".' -ForegroundColor Red }
