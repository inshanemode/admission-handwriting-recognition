param(
    [string]$ModelPath = "models\qwen3-vl-8b-gguf\Qwen3VL-8B-Instruct-Q4_K_M.gguf",
    [string]$MmprojPath = "models\qwen3-vl-8b-gguf\mmproj-Qwen3VL-8B-Instruct-Q8_0.gguf",
    [string]$LlamaServerPath = "tools\llama.cpp\b9311-cpu\llama-server.exe",
    [int]$Port = 8088,
    [int]$Threads = 8,
    [int]$CtxSize = 4096,
    [int]$ImageMinTokens = 256,
    [int]$ImageMaxTokens = 768
)

$ErrorActionPreference = "Stop"

$root = Resolve-Path (Join-Path $PSScriptRoot "..")
$model = Resolve-Path (Join-Path $root $ModelPath)
$mmproj = Resolve-Path (Join-Path $root $MmprojPath)
$server = Resolve-Path (Join-Path $root $LlamaServerPath)
$logDir = Join-Path $root "runs\qwen3vl_autolabel"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

$healthUrl = "http://127.0.0.1:$Port/health"
try {
    $health = Invoke-RestMethod $healthUrl -TimeoutSec 2
    if ($health.status -eq "ok") {
        Write-Host "Qwen3-VL server is already running at $healthUrl"
        exit 0
    }
} catch {
}

$outLog = Join-Path $logDir "server.out.log"
$errLog = Join-Path $logDir "server.err.log"
$args = @(
    "-m", $model.Path,
    "-mm", $mmproj.Path,
    "--host", "127.0.0.1",
    "--port", "$Port",
    "--ctx-size", "$CtxSize",
    "--threads", "$Threads",
    "--parallel", "1",
    "--image-min-tokens", "$ImageMinTokens",
    "--image-max-tokens", "$ImageMaxTokens",
    "--no-warmup"
)

$proc = Start-Process `
    -FilePath $server.Path `
    -ArgumentList $args `
    -WindowStyle Hidden `
    -RedirectStandardOutput $outLog `
    -RedirectStandardError $errLog `
    -PassThru

Write-Host "Started llama-server pid=$($proc.Id). Waiting for $healthUrl ..."
for ($i = 0; $i -lt 120; $i++) {
    try {
        $health = Invoke-RestMethod $healthUrl -TimeoutSec 2
        if ($health.status -eq "ok") {
            Write-Host "Qwen3-VL server is ready at http://127.0.0.1:$Port"
            exit 0
        }
    } catch {
        Start-Sleep -Seconds 2
    }
}

Write-Host "Server did not become ready. Last log lines:"
Get-Content $errLog -Tail 80 -ErrorAction SilentlyContinue
exit 1
