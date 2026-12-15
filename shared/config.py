"""
IoT Tabanlı Dağıtık Konum Tespiti ve Takip Sistemi - Ortak Yapılandırma
========================================================================
3 Bilgisayarlı Testbed Mimarisi:
  - PC-1 (Edge Node)       : Ham konum ve sensör telemetrisi üretir (MQTT Publish)
  - PC-2 (Fog / Gateway)   : AP Modu + MQTT Broker + Kenar Filtreleme (Dead-band & Yerel Alarm)
  - PC-3 (Cloud / App)     : FastAPI + SQLite + Geofencing Motoru + Canlı Leaflet Haritası

Not: 3 farklı bilgisayarda çalıştırırken ortam değişkeni (env var) ile
BROKER_HOST değerini PC-2'nin yerel IP adresine (ör. 192.168.137.1) ayarlayın.
"""

import os

# Ağ ve MQTT Broker Ayarları (PC-2)
BROKER_HOST = os.getenv("IOT_BROKER_HOST", "127.0.0.1")
BROKER_PORT = int(os.getenv("IOT_BROKER_PORT", "1883"))

# Cloud Web Sunucu Ayarları (PC-3)
CLOUD_HOST = os.getenv("IOT_CLOUD_HOST", "0.0.0.0")
CLOUD_PORT = int(os.getenv("IOT_CLOUD_PORT", "8000"))

# MQTT Topic Hiyerarşisi
TOPIC_RAW_PREFIX = "iot/raw"           # Edge -> Fog: iot/raw/{device_id}/telemetry
TOPIC_FILTERED_PREFIX = "iot/fog"      # Fog -> Cloud: iot/fog/{device_id}/telemetry
TOPIC_ALERTS = "iot/alerts"            # Fog & Cloud -> Tüm aboneler
TOPIC_STATS = "iot/fog/stats"          # Fog -> Cloud: Bant genişliği tasarrufu istatistikleri

# Kenar İşleme (Fog Computing) Eşikleri
DEADBAND_DISTANCE_M = float(os.getenv("IOT_DEADBAND_M", "5.0"))       # 5 metreden az hareket varsa filtrele
DEADBAND_HEARTBEAT_S = float(os.getenv("IOT_HEARTBEAT_S", "10.0"))    # Sabitken en geç 10 sn'de bir "hayattayım" paketi
SPEED_LIMIT_KMH = float(os.getenv("IOT_SPEED_LIMIT_KMH", "70.0"))     # Hız aşımı alarm eşiği (km/h)
CRASH_ACCEL_G = float(os.getenv("IOT_CRASH_ACCEL_G", "3.5"))          # Ani darbe/kaza algılama eşiği (G)
TEMP_MAX_C = float(os.getenv("IOT_TEMP_MAX_C", "8.0"))                # Soğuk zincir maksimum sıcaklık (°C)
LOW_BATTERY_PCT = float(os.getenv("IOT_LOW_BATTERY_PCT", "20.0"))     # Düşük pil alarm eşiği (%)

# Varsayılan Dairesel Geofence (Güvenli Bölge) - İstanbul Teknik / Kampüs Örnek Merkezi
DEFAULT_GEOFENCE = {
    "name": "Güvenli Lojistik Bölgesi (Merkez)",
    "center_lat": 41.0082,
    "center_lon": 28.9784,
    "radius_m": 650.0,
}

# Varsayılan Veritabanı Yolu (PC-3)
DB_PATH = os.getenv(
    "IOT_DB_PATH",
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "node3_cloud_app", "telemetry.db"),
)
