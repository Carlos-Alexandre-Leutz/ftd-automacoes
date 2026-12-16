Unregister-ScheduledTask -TaskName 'FTD automacoes QA' -Confirm:$false -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" | Where-Object { $_.CommandLine -like '*ftd-qa*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Remove-Item (Join-Path $env:LOCALAPPDATA 'ftd-qa') -Recurse -Force -ErrorAction SilentlyContinue
Write-Host 'Removido. Seus tokens ficam em %APPDATA%\ftd-qa (apague a pasta para remove-los).'
