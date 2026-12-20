param([switch]$Launch)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

function Invoke-Checked {
    param([string]$Executable, [string[]]$ArgumentList)
    & $Executable @ArgumentList
    if ($LASTEXITCODE -ne 0) { throw "$Executable завершился с кодом $LASTEXITCODE" }
}

$atlasPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $atlasPython)) {
    Invoke-Checked 'py' @('-3.10','-m','venv','.venv')
}
Invoke-Checked $atlasPython @('-m','pip','install','-r','versions.txt')
Invoke-Checked $atlasPython @('-m','pip','check')

if (-not (Get-Command lms -ErrorAction SilentlyContinue)) {
    Write-Warning 'Для работы моделей установите LM Studio и подключите его CLI lms.'
} else {
    Write-Host 'Модели, уже установленные в LM Studio:'
    Invoke-Checked 'lms' @('ls')
}
Write-Host 'Подготовка Python завершена. Запустите ATLAS.cmd.'
if ($Launch) { & (Join-Path $PSScriptRoot 'ATLAS.cmd') }
