# One-command install + start (Windows): setup, build, run.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
try {
  if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw 'Docker Desktop is not installed. Install it first: https://docs.docker.com/get-docker/'
  }
  docker compose version | Out-Null
  if ($LASTEXITCODE -ne 0) { throw 'Docker Compose is not available. Start Docker Desktop and retry.' }
  & "$PSScriptRoot\setup.ps1"
  docker compose up --build -d
  if ($LASTEXITCODE -ne 0) { throw 'docker compose up failed. Is Docker Desktop running?' }
  Write-Host 'Spring is starting at http://localhost:3000 (give it a few seconds).'
  Write-Host 'Stop with: docker compose down'
} catch {
  Write-Host "Error: $($_.Exception.Message)" -ForegroundColor Red
  exit 1
}
