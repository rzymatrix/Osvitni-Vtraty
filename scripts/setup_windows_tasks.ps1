# Creates (or replaces) the two scheduled tasks that keep the alert data up to date.
# Both run without a window, log to instance\logs, and catch up after a missed start.
# Run from the project folder:
#   powershell -ExecutionPolicy Bypass -File scripts\setup_windows_tasks.ps1

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$pythonw = Join-Path $root ".venv\Scripts\pythonw.exe"
$job = Join-Path $root "scripts\run_job.pyw"
if (-not (Test-Path $pythonw)) { throw "Not found: $pythonw (create .venv first, see README)" }

function Register-Job($Name, $Command, $Trigger) {
    $action = New-ScheduledTaskAction -Execute $pythonw -Argument "`"$job`" $Command" -WorkingDirectory $root
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew
    Register-ScheduledTask -TaskName $Name -Action $action -Trigger $Trigger -Settings $settings -Force | Out-Null
    "{0}: next run {1}" -f $Name, (Get-ScheduledTaskInfo -TaskName $Name).NextRunTime
}

# alerts.in.ua keeps only about a month: every 3 hours (02:53, 05:53, ... 17:53, 20:53, 23:53).
$every3h = New-ScheduledTaskTrigger -Once -At (Get-Date).Date.AddMinutes(173) -RepetitionInterval (New-TimeSpan -Hours 3)
Register-Job "osvitni collect-alerts" "collect-alerts" $every3h

# The archives are published once a day at 00:00 UTC: import in the afternoon, when the PC is on.
Register-Job "osvitni import-archive" "import-archive" (New-ScheduledTaskTrigger -Daily -At "15:30")
