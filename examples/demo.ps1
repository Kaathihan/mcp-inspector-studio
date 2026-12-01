param(
    [string]$DbPath = "$env:TEMP\mcp-studio-demo.db",
    [int]$Port = 8090
)

$ErrorActionPreference = "Stop"
if (Test-Path $DbPath) { Remove-Item $DbPath -Force }

& .venv\Scripts\mcp-inspector-studio.exe init-demo --db $DbPath

$proc = Start-Process -FilePath ".venv\Scripts\mcp-inspector-studio.exe" `
    -ArgumentList "serve", "--host", "127.0.0.1", "--port", "$Port", "--db", $DbPath `
    -PassThru -WindowStyle Hidden

try {
    for ($i = 0; $i -lt 30; $i++) {
        try {
            $health = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/health" -Method Get
            break
        } catch {
            Start-Sleep -Milliseconds 200
        }
    }
    Write-Host "=== Health Check ==="
    $health | ConvertTo-Json -Depth 4

    Write-Host "=== Recorded Sessions ==="
    (Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/sessions" -Method Get) | ConvertTo-Json -Depth 5

    Write-Host "=== Replay Event #4 Against Built-in Mock Server ==="
    $body = '{"target":"mock"}'
    (Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/events/4/replay" -Method Post -ContentType "application/json" -Body $body) | ConvertTo-Json -Depth 6
} finally {
    if ($proc -and -not $proc.HasExited) {
        Stop-Process -Id $proc.Id -Force
    }
}
