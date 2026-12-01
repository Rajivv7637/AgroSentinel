[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
$backendPath = Join-Path $projectRoot 'backend'
$frontendPath = Join-Path $projectRoot 'frontend'
$backendPython = Join-Path $backendPath '.venv/Scripts/python.exe'

if (-not (Test-Path -LiteralPath $backendPython)) {
    throw "Backend virtual environment was not found at '$backendPython'. Follow the backend setup steps in AGENTS.md first."
}

$npmCommand = Get-Command 'npm.cmd' -ErrorAction Stop
$lanAddress = $null
$defaultRoute = Get-NetRoute -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue |
    Sort-Object RouteMetric, InterfaceMetric |
    Select-Object -First 1

if ($defaultRoute) {
    $lanAddress = Get-NetIPAddress -AddressFamily IPv4 -InterfaceIndex $defaultRoute.InterfaceIndex -AddressState Preferred -ErrorAction SilentlyContinue |
        Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' } |
        Select-Object -ExpandProperty IPAddress -First 1
}

if (-not $lanAddress) {
    $lanAddress = [System.Net.Dns]::GetHostAddresses([System.Net.Dns]::GetHostName()) |
        Where-Object { $_.AddressFamily -eq [System.Net.Sockets.AddressFamily]::InterNetwork -and -not [System.Net.IPAddress]::IsLoopback($_) -and $_.ToString() -notlike '169.254.*' } |
        Select-Object -ExpandProperty IPAddressToString -First 1
}

if (-not $lanAddress) {
    throw 'Could not determine a LAN IPv4 address. Connect this computer to Wi-Fi or Ethernet and retry.'
}

$occupiedPorts = @(8000, 5173) | Where-Object {
    Get-NetTCPConnection -State Listen -LocalPort $_ -ErrorAction SilentlyContinue
}
if ($occupiedPorts.Count -gt 0) {
    throw "Port(s) $($occupiedPorts -join ', ') are already in use. Stop the existing development servers, then rerun this script."
}

$logDirectory = Join-Path $env:TEMP 'AgroSentinel-dev-logs'
New-Item -ItemType Directory -Path $logDirectory -Force | Out-Null
$backendStdout = Join-Path $logDirectory 'uvicorn.log'
$backendStderr = Join-Path $logDirectory 'uvicorn-error.log'
$frontendStdout = Join-Path $logDirectory 'vite.log'
$frontendStderr = Join-Path $logDirectory 'vite-error.log'

$originalAllowedOrigins = $env:ALLOWED_ORIGINS
$legacyCorsOrigins = $env:AGROSENTINEL_CORS_ORIGINS
$corsOrigins = @('http://localhost:5173', 'http://127.0.0.1:5173', "http://${lanAddress}:5173")
foreach ($configuredOrigins in @($originalAllowedOrigins, $legacyCorsOrigins)) {
    if (-not [string]::IsNullOrWhiteSpace($configuredOrigins)) {
        $corsOrigins += $configuredOrigins -split ',' | ForEach-Object { $_.Trim() } | Where-Object { $_ }
    }
}
$env:ALLOWED_ORIGINS = ($corsOrigins | Select-Object -Unique) -join ','
try {
    $backendProcess = Start-Process -FilePath $backendPython `
        -ArgumentList @('-m', 'uvicorn', 'app.main:app', '--host', '0.0.0.0', '--port', '8000', '--reload') `
        -WorkingDirectory $backendPath `
        -WindowStyle Hidden `
        -RedirectStandardOutput $backendStdout `
        -RedirectStandardError $backendStderr `
        -PassThru
}
finally {
    if ($null -eq $originalAllowedOrigins) {
        Remove-Item Env:ALLOWED_ORIGINS -ErrorAction SilentlyContinue
    }
    else {
        $env:ALLOWED_ORIGINS = $originalAllowedOrigins
    }
}

$originalApiBaseUrl = $env:VITE_API_BASE_URL
$apiBaseUrl = $originalApiBaseUrl
if ([string]::IsNullOrWhiteSpace($apiBaseUrl)) {
    $frontendEnvPath = Join-Path $frontendPath '.env'
    if (Test-Path -LiteralPath $frontendEnvPath) {
        $apiBaseSetting = Get-Content -LiteralPath $frontendEnvPath |
            Where-Object { $_ -match '^\s*VITE_API_BASE_URL\s*=' } |
            Select-Object -First 1
        if ($apiBaseSetting -match '^\s*VITE_API_BASE_URL\s*=\s*["'']?([^"'']+)["'']?\s*$') {
            $apiBaseUrl = $Matches[1].Trim()
        }
    }
    if ([string]::IsNullOrWhiteSpace($apiBaseUrl)) {
        $apiBaseUrl = "http://${lanAddress}:8000"
    }
}
$env:VITE_API_BASE_URL = $apiBaseUrl

try {
    $frontendProcess = Start-Process -FilePath $npmCommand.Source `
        -ArgumentList @('run', 'dev', '--', '--host', '0.0.0.0', '--port', '5173') `
        -WorkingDirectory $frontendPath `
        -WindowStyle Hidden `
        -RedirectStandardOutput $frontendStdout `
        -RedirectStandardError $frontendStderr `
        -PassThru
}
finally {
    if ($null -eq $originalApiBaseUrl) {
        Remove-Item Env:VITE_API_BASE_URL -ErrorAction SilentlyContinue
    }
    else {
        $env:VITE_API_BASE_URL = $originalApiBaseUrl
    }
}

Write-Host 'AgroSentinel development servers started.'
Write-Host "Dashboard (this computer): http://127.0.0.1:5173/"
Write-Host "Dashboard (local network): http://${lanAddress}:5173/"
Write-Host "Backend API (local network): http://${lanAddress}:8000/"
Write-Host "ESP32 API_BASE_URL: http://${lanAddress}:8000"
Write-Host "Frontend API base: $apiBaseUrl"
Write-Host "Backend PID: $($backendProcess.Id) | Vite launcher PID: $($frontendProcess.Id)"
Write-Host "Logs: $logDirectory"
