# IoT Tabanlı Dağıtık Konum Tespiti, Sis Bilişim (Fog/Edge) ve Geofencing Testbed Sistemi

Bu proje, **Nesnelerin İnterneti (IoT)** dersi kapsamında dış donanım satın almadan, **3 bağımsız bilgisayar** kullanılarak endüstri standardı **Edge → Fog/Gateway → Cloud** katmanlı mimarisini fiziksel ağ trafiği üzerinde gerçekleyen **Yazılım Tanımlı Dağıtık IoT Test Platformudur (Software-Defined IoT Testbed)**.

---

## Sistem Mimarisi (3-Düğüm Testbed)

```mermaid
flowchart LR
    subgraph PC1["PC-1: Uç Cihaz (Edge Node)"]
        E1["GNSS + Sensör Simülatörü (simulator.py)"]
        E2["NMEA-0183 + JSON Payload"]
        E3["Offline Tampon (Store & Forward)"]
        E1 --> E2 --> E3
    end

    subgraph PC2["PC-2: Ağ & Sis Bilişim (Fog / Gateway)"]
        F1["Wi-Fi Hotspot (AP Modu - Yerel Alt Ağ)"]
        F2["MQTT 3.1.1 Broker (Mosquitto / mini_broker.py)"]
        F3["Fog İşlemci (Dead-band Filtreleme + Yerel Alarm)"]
        F1 --> F2 --> F3
    end

    subgraph PC3["PC-3: Bulut & Uygulama (Cloud / App)"]
        C1["FastAPI Backend + SQLite Zaman Serisi DB"]
        C2["Geofencing Motoru (Haversine)"]
        C3["Canlı Harita Arayüzü (Leaflet.js + WebSocket)"]
        C1 --> C2 --> C3
    end

    PC1 -->|"Wi-Fi / MQTT Publish (Port 1883, QoS 0/1)"| PC2
    PC2 -->|"Filtrelenmiş Veri + İstatistik + Alarm"| PC3
```

---

## Proje Dizin Yapısı

```text
.
├── shared/
│   ├── config.py                     # Ortak ağ, MQTT topic, Fog eşik ve Geofence ayarları
│   └── geo_utils.py                  # Haversine mesafe, Ray-Casting poligon, NMEA-0183 ($GPGGA)
├── node1_edge/
│   ├── simulator.py                  # PC-1: Uç cihaz telemetri simülatörü (QoS 0/1, offline buffer)
│   └── routes/campus_route.json      # Duraklama, normal seyir, hız aşımı ve geofence ihlali içeren rota
├── node2_fog_gateway/
│   ├── mosquitto.conf                # Eclipse Mosquitto LAN/AP yapılandırması
│   ├── mini_broker.py                # Ek kurulumsuz saf Python MQTT 3.1.1 Broker
│   └── fog_processor.py              # PC-2: Dead-band seyreltme, yerel alarm, bant genişliği analizi
├── node3_cloud_app/
│   ├── server.py                     # PC-3: FastAPI + SQLite + Haversine Geofence + WebSocket
│   └── static/                       # Leaflet.js + OpenStreetMap canlı takip arayüzü
├── docs/
│   ├── 01_TEKNIK_RAPOR_VE_MIMARI.md  # Kapsamlı akademik rapor (Teknikler, Veriler, Sinyaller, Alternatifler)
│   ├── 02_KURULUM_VE_3PC_DEMO_REHBERI.md  # 3 PC kurulum, AP Modu ve Wireshark canlı demo rehberi
│   └── 03_SUNUM_SLAYT_TASLAGI.md     # Sunum slayt akışı ve olası jüri soruları
└── requirements.txt
```

---

## Hızlı Başlangıç (Tek Bilgisayarda Test)

1. Bağımlılıkları kurun:
   ```bash
   pip install -r requirements.txt
   ```
2. **Terminal 1 (PC-2 Broker):**
   ```bash
   python node2_fog_gateway/mini_broker.py --host 0.0.0.0 --port 1883
   ```
3. **Terminal 2 (PC-2 Fog İşlemci):**
   ```bash
   python node2_fog_gateway/fog_processor.py --broker 127.0.0.1
   ```
4. **Terminal 3 (PC-3 Cloud & Dashboard):**
   ```bash
   python node3_cloud_app/server.py --broker 127.0.0.1 --port 8000
   ```
5. **Terminal 4 (PC-1 Edge Simülatör):**
   ```bash
   python node1_edge/simulator.py --broker 127.0.0.1 --qos 1 --interval 1.5 --show-nmea
   ```
6. Tarayıcıda açın: **http://127.0.0.1:8000**

> 3 farklı bilgisayarla AP Modu (Hotspot) üzerinde çalıştırmak için [docs/02_KURULUM_VE_3PC_DEMO_REHBERI.md](docs/02_KURULUM_VE_3PC_DEMO_REHBERI.md) rehberini izleyin.

---

## Akademik Dokümantasyon ve Çalışma Rehberleri

* **[Teknik Rapor ve Mimari Analiz](docs/01_TEKNIK_RAPOR_VE_MIMARI.md):** Hangi teknikler, hangi veriler, hangi sinyaller, neden/nasıl/niçin gerekçeleri, alternatif karşılaştırmaları, güç bütçesi, güvenlik mimarisi ve gerçek QoS 0 vs QoS 1 benchmark sonuçları.
* **[Kurulum ve 3-PC Demo Rehberi](docs/02_KURULUM_VE_3PC_DEMO_REHBERI.md):** AP modu, güvenlik duvarı, Wireshark paket analizi ve sunum senaryosu.
* **[Sunum Slayt Taslağı](docs/03_SUNUM_SLAYT_TASLAGI.md):** 12 slaytlık akış ve temel jüri soruları.
* **[Konu Anlatımı ve 15 Zorlu Soru-Cevap](docs/04_KONU_ANLATIMI_VE_SORU_CEVAP.md):** Tüm konuların sıfırdan mantığıyla anlatımı (GNSS, RSSI, NMEA, MQTT, Fog, Haversine, TLS) ve jüri hazırlığı.
* **[Sunum Senaryosu, Rol Dağılımı ve B Planı](docs/05_SUNUM_SENARYOSU_VE_ROL_DAGILIMI.md):** Dakika dakika sunum kılavuzu ve acil durum kurtarma planı.

---

## Otomatik Testler ve QoS Benchmark

```powershell
# 9 birim + uçtan uca entegrasyon testi
python -m unittest discover -s tests -v

# QoS 0 vs QoS 1 ve Fog bant genişliği ölçüm deneyi
python scripts/run_benchmark.py

# Tek bilgisayarda tek tıkla 3-düğüm canlı demo
.\scripts\start_local_demo.ps1
```
