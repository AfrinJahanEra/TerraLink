<#
.SYNOPSIS
  Nightly backup of the TerraLink Postgres database and Storage folder (BACKEND_PLAN.md §1b, Phase 8).
.EXAMPLE
  .\scripts\backup.ps1 -BackupDir "D:\Backups\TerraLink" -BackupRemote "gdrive:terralink-backups"
#>
param(
  [string]$DatabaseUrl = $(if ($env:DATABASE_URL) { $env:DATABASE_URL } else { "postgresql://postgres:postgres@127.0.0.1:54322/postgres" }),
  [string]$StorageDir = $(if ($env:STORAGE_DIR) { $env:STORAGE_DIR } else { ".\storage" }),
  [string]$BackupDir = $(if ($env:BACKUP_DIR) { $env:BACKUP_DIR } else { ".\backups" }),
  [int]$RetentionDays = 14,
  [string]$BackupRemote = $env:BACKUP_REMOTE
)

$ErrorActionPreference = "Stop"
$stamp = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHHmmssZ")
$outDir = Join-Path $BackupDir $stamp
New-Item -ItemType Directory -Force -Path $outDir | Out-Null

Write-Host "[$stamp] Dumping Postgres database..."
$dumpFile = Join-Path $outDir "terralink.dump"
& pg_dump --format=custom --no-owner --no-acl $DatabaseUrl --file $dumpFile
if ($LASTEXITCODE -ne 0) { throw "pg_dump failed with exit code $LASTEXITCODE" }

if (Test-Path $StorageDir) {
  Write-Host "[$stamp] Archiving storage directory ($StorageDir)..."
  $zipFile = Join-Path $outDir "storage.zip"
  Compress-Archive -Path (Join-Path $StorageDir "*") -DestinationPath $zipFile -Force
} else {
  Write-Host "[$stamp] Storage directory $StorageDir not found; skipping storage archive."
}

if ($BackupRemote) {
  if (Get-Command rclone -ErrorAction SilentlyContinue) {
    Write-Host "[$stamp] Syncing $outDir to $BackupRemote/$stamp..."
    & rclone copy $outDir "$BackupRemote/$stamp"
    if ($LASTEXITCODE -ne 0) { throw "rclone copy failed with exit code $LASTEXITCODE" }
  } else {
    Write-Warning "BACKUP_REMOTE is set but rclone is not installed."
  }
}

Write-Host "[$stamp] Pruning local backups older than $RetentionDays days..."
$cutoff = (Get-Date).AddDays(-$RetentionDays)
Get-ChildItem -Path $BackupDir -Directory | Where-Object { $_.LastWriteTime -lt $cutoff } | Remove-Item -Recurse -Force

Write-Host "[$stamp] Backup complete: $outDir"
