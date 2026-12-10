$ErrorActionPreference = "Stop"

$RootDir = Split-Path -Parent $PSScriptRoot

$RootEnv = Join-Path $RootDir ".env"
$RootEnvExample = Join-Path $RootDir ".env.example"
if (-not (Test-Path $RootEnv)) {
    Copy-Item $RootEnvExample $RootEnv
    Write-Host "Created $RootEnv from .env.example"
} else {
    Write-Host "$RootEnv already exists; skipping."
}

$BackendEnv = Join-Path $RootDir "backend\.env"
$BackendEnvExample = Join-Path $RootDir "backend\.env.example"
if (-not (Test-Path $BackendEnv)) {
    Copy-Item $BackendEnvExample $BackendEnv
    Write-Host "Created $BackendEnv from backend\.env.example"
} else {
    Write-Host "$BackendEnv already exists; skipping."
}

Write-Host "Setup complete. Review .env files before running 'docker compose up -d --build'."
