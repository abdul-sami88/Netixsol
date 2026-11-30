# PowerShell script to download Pakistan OSM extract, clip to Lahore, and build OSRM MLD files
$ErrorActionPreference = "Stop"

$DataDir = Join-Path $PSScriptRoot "..\data\osrm"
New-Item -ItemType Directory -Force -Path $DataDir | Out-Null

$PbfUrl = "https://download.geofabrik.de/asia/pakistan-latest.osm.pbf"
$PbfPath = Join-Path $DataDir "pakistan-latest.osm.pbf"
$LahorePbf = Join-Path $DataDir "lahore-latest.osm.pbf"

if (-not (Test-Path $PbfPath)) {
    Write-Host "Downloading Pakistan OSM PBF from Geofabrik..."
    Invoke-WebRequest -Uri $PbfUrl -OutFile $PbfPath
}

Write-Host "Clipping to Lahore bounding box (74.15,31.35,74.55,31.65) using osmium (if installed) or using full PBF..."
if (Get-Command osmium -ErrorAction SilentlyContinue) {
    osmium extract -b 74.15,31.35,74.55,31.65 $PbfPath -o $LahorePbf --overwrite
} else {
    Copy-Item $PbfPath $LahorePbf -Force
}

Write-Host "Running OSRM extract, partition, and customize via Docker..."
docker run -t -v "${DataDir}:/data" ghcr.io/project-osrm/osrm-backend osrm-extract -p /opt/car.lua /data/lahore-latest.osm.pbf
docker run -t -v "${DataDir}:/data" ghcr.io/project-osrm/osrm-backend osrm-partition /data/lahore-latest.osrm
docker run -t -v "${DataDir}:/data" ghcr.io/project-osrm/osrm-backend osrm-customize /data/lahore-latest.osrm

Write-Host "OSRM data ready! Start services with: docker compose up -d"
