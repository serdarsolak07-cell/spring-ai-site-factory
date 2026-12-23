# Automatic first-time setup: creates .env with random internal keys.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$envPath = Join-Path $PSScriptRoot '.env'
if (Test-Path $envPath) { Write-Host '.env exists; leaving secrets unchanged.'; return }
function New-Key {
  $bytes = New-Object byte[] 32
  $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
  try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
  return [BitConverter]::ToString($bytes).Replace("-", "").ToLowerInvariant()
}
$content = @"
SPRING_KEY=$(New-Key)
ROUTER_KEY=$(New-Key)
TOOLS_TOKEN=$(New-Key)
INTERNAL_KEY=$(New-Key)
N8N_ENCRYPTION_KEY=$(New-Key)
DEEPSEEK_API_KEY=
DEEPSEEK_MODEL=deepseek-chat
NVIDIA_API_KEY=
NVIDIA_API_KEY_2=
NVIDIA_MODEL=nvidia/nemotron-3-ultra-550b-a55b
NVIDIA_BASE_URL=https://integrate.api.nvidia.com/v1
LOCAL_MODEL=unsloth-local
LOCAL_MODEL_URL=http://host.docker.internal:8000/v1/chat/completions
AI_SITES_PATH=./ai-sites
SCRAPE_ALLOWED_HOSTS=
CONTEXT_TOKENS=8192
CONTEXT_ESIK=0.8
ORTAK_HAFIZA_URL=
ORTAK_HAFIZA_SIFRE=
"@
[System.IO.File]::WriteAllText($envPath, $content, (New-Object System.Text.UTF8Encoding($false)))
Write-Host 'Generated .env with random secrets.'
