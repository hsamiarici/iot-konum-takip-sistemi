# Tek Bilgisayarda Tüm 3-Düğüm Sistemini Tek Tıkla Başlatma Scripti
# Kullanım: .\scripts\start_local_demo.ps1

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

Write-Host "1/4 - PC-2 Mini MQTT Broker (Port 1883) başlatılıyor..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Root'; python node2_fog_gateway/mini_broker.py --host 0.0.0.0 --port 1883"
Start-Sleep -Seconds 1

Write-Host "2/4 - PC-2 Fog İşlemci (Dead-band & Yerel Alarm) başlatılıyor..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Root'; python node2_fog_gateway/fog_processor.py --broker 127.0.0.1"
Start-Sleep -Seconds 1

Write-Host "3/4 - PC-3 Cloud Sunucu & Dashboard (http://127.0.0.1:8000) başlatılıyor..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Root'; python node3_cloud_app/server.py --broker 127.0.0.1 --port 8000"
Start-Sleep -Seconds 2

Write-Host "4/4 - PC-1 Edge Simülatör (QoS 1, NMEA görünür) başlatılıyor..." -ForegroundColor Yellow
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Root'; python node1_edge/simulator.py --broker 127.0.0.1 --qos 1 --interval 1.5 --show-nmea"

Start-Process "http://127.0.0.1:8000"
Write-Host "Tüm düğümler açıldı! Tarayıcıda http://127.0.0.1:8000 adresini görebilirsiniz." -ForegroundColor Green
