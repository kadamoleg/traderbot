# Регистрирует задачу автозапуска бота при входе в систему.
# Запуск:  powershell -ExecutionPolicy Bypass -File install-task.ps1

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $python) { throw "Python не найден в PATH. Установите Python и повторите." }

$log = Join-Path $root "bot.log"
$wrapper = Join-Path $root "run-hidden.ps1"

$script = @"
Set-Location '$root'
& '$python' bot.py *>> '$log'
"@
Set-Content -Path $wrapper -Value $script -Encoding utf8

$action = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$wrapper`""
$trigger = New-ScheduledTaskTrigger -AtLogOn
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -StartWhenAvailable -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)

Register-ScheduledTask -TaskName "CryptoTraderBot" -Action $action -Trigger $trigger `
    -Settings $settings -Description "Крипто-бот: дневная сводка и сделка дня" -Force | Out-Null

Write-Host "Готово: задача CryptoTraderBot запускается при входе в систему."
Write-Host "Лог: $log"
Write-Host "Удалить автозапуск: schtasks /Delete /TN CryptoTraderBot /F"
