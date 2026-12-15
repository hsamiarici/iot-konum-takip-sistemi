"""
DÜĞÜM 2 (PC-2): Ağ & Sis Bilişim Katmanı (Fog / Gateway Processor)
==================================================================
Görevi:
  1. Edge düğümlerinden (PC-1) gelen ham telemetriyi (`iot/raw/+/telemetry`) dinler.
  2. Kenar İşleme (Edge/Fog Analytics):
     - Hız aşımı (> 70 km/h), ani darbe (> 3.5 G), soğuk zincir sıcaklık ihlali (> 8 °C)
       ve düşük pil (< %20) durumlarını BULUTA GİTMEDEN yerel katmanda tespit edip
       `iot/alerts` kanalına anında alarm yayınlar.
  3. Dead-band Veri Seyreltme (Bant Genişliği Optimizasyonu):
     - Cihaz 5 metreden az yer değiştirdiyse ve kritik bir alarm yoksa, kalp atışı
       (heartbeat) süresi dolana kadar gereksiz tekrar paketlerini eler (drop).
  4. Filtrelenmiş temiz veriyi `iot/fog/{dev_id}/telemetry` üzerinden Cloud'a (PC-3) aktarır.
  5. Gerçek zamanlı bant genişliği tasarruf oranını (%) `iot/fog/stats` üzerinden raporlar.

Kullanım:
  python node2_fog_gateway/fog_processor.py --broker 127.0.0.1
"""

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Dict

import paho.mqtt.client as mqtt

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from shared.config import (
    BROKER_HOST,
    BROKER_PORT,
    CRASH_ACCEL_G,
    DEADBAND_DISTANCE_M,
    DEADBAND_HEARTBEAT_S,
    LOW_BATTERY_PCT,
    SPEED_LIMIT_KMH,
    TEMP_MAX_C,
    TOPIC_ALERTS,
    TOPIC_FILTERED_PREFIX,
    TOPIC_RAW_PREFIX,
    TOPIC_STATS,
)
from shared.geo_utils import haversine_distance_m


class FogProcessor:
    def __init__(self, broker: str, port: int, deadband_m: float, heartbeat_s: float):
        self.broker = broker
        self.port = port
        self.deadband_m = deadband_m
        self.heartbeat_s = heartbeat_s

        # Cihaz başına son iletilen durum (Dead-band karşılaştırması için)
        self.last_forwarded: Dict[str, dict] = {}

        # Bant genişliği ve performans sayaçları
        self.raw_packets = 0
        self.forwarded_packets = 0
        self.dropped_packets = 0
        self.raw_bytes = 0
        self.forwarded_bytes = 0
        self.local_alerts_generated = 0

        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="fog-gateway-processor")
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message

    def on_connect(self, client, userdata, flags, reason_code, properties=None):
        if reason_code == 0:
            raw_topic = f"{TOPIC_RAW_PREFIX}/+/telemetry"
            client.subscribe(raw_topic, qos=1)
            print(f"[FOG] Broker bağlantısı kuruldu -> {self.broker}:{self.port}")
            print(f"[FOG] Dinlenen ham kanal: {raw_topic}")
            print(f"[FOG] Dead-band eşiği: {self.deadband_m} m | Heartbeat: {self.heartbeat_s} sn")
            print("-" * 78)
        else:
            print(f"[FOG] Bağlantı hatası: {reason_code}")

    def _detect_local_alerts(self, data: dict):
        alerts = []
        dev_id = data.get("dev_id", "UNKNOWN")
        loc = data.get("loc", {})
        sensors = data.get("sensors", {})

        speed = float(loc.get("speed", 0.0))
        temp = float(sensors.get("temp", 0.0))
        accel_g = float(sensors.get("accel_g", 1.0))
        bat = float(sensors.get("bat", 100.0))

        if speed > SPEED_LIMIT_KMH:
            alerts.append({
                "source": "FOG_GATEWAY",
                "dev_id": dev_id,
                "type": "SPEED_LIMIT",
                "severity": "HIGH",
                "message": f"Hız sınırı aşıldı: {speed:.1f} km/h (Limit: {SPEED_LIMIT_KMH} km/h)",
                "ts": round(time.time(), 3),
                "loc": loc,
            })

        if accel_g > CRASH_ACCEL_G:
            alerts.append({
                "source": "FOG_GATEWAY",
                "dev_id": dev_id,
                "type": "SHOCK_IMPACT",
                "severity": "CRITICAL",
                "message": f"Ani darbe/kaza şüphesi: {accel_g:.2f} G",
                "ts": round(time.time(), 3),
                "loc": loc,
            })

        if temp > TEMP_MAX_C:
            alerts.append({
                "source": "FOG_GATEWAY",
                "dev_id": dev_id,
                "type": "COLD_CHAIN_TEMP",
                "severity": "HIGH",
                "message": f"Soğuk zincir sıcaklık ihlali: {temp:.1f}°C (Maks: {TEMP_MAX_C}°C)",
                "ts": round(time.time(), 3),
                "loc": loc,
            })

        if bat < LOW_BATTERY_PCT:
            alerts.append({
                "source": "FOG_GATEWAY",
                "dev_id": dev_id,
                "type": "LOW_BATTERY",
                "severity": "MEDIUM",
                "message": f"Düşük batarya seviyesi: %{bat:.1f}",
                "ts": round(time.time(), 3),
                "loc": loc,
            })

        return alerts

    def _should_forward(self, dev_id: str, lat: float, lon: float, now: float, has_alert: bool):
        if has_alert or dev_id not in self.last_forwarded:
            return True, "ALARM/INITIAL"

        prev = self.last_forwarded[dev_id]
        dist_m = haversine_distance_m(prev["lat"], prev["lon"], lat, lon)
        elapsed_s = now - prev["ts"]

        if dist_m >= self.deadband_m:
            return True, f"MOVED ({dist_m:.1f}m)"
        if elapsed_s >= self.heartbeat_s:
            return True, f"HEARTBEAT ({elapsed_s:.1f}s)"
        return False, f"DEADBAND_DROP ({dist_m:.2f}m < {self.deadband_m}m)"

    def on_message(self, client, userdata, msg):
        t_start = time.perf_counter()
        raw_bytes_len = len(msg.payload)
        self.raw_packets += 1
        self.raw_bytes += raw_bytes_len

        try:
            data = json.loads(msg.payload.decode("utf-8"))
        except Exception as exc:
            print(f"[FOG] Geçersiz JSON paketi atlandı: {exc}")
            return

        dev_id = data.get("dev_id", "UNKNOWN")
        loc = data.get("loc", {})
        lat = float(loc.get("lat", 0.0))
        lon = float(loc.get("lon", 0.0))
        now = time.time()

        # 1. Yerel (Fog) Anomali Tespiti
        local_alerts = self._detect_local_alerts(data)
        for alert in local_alerts:
            self.local_alerts_generated += 1
            client.publish(TOPIC_ALERTS, json.dumps(alert, ensure_ascii=False), qos=1)
            print(f"  [FOG ALARM] {alert['type']}: {alert['message']}")

        # 2. Dead-band Filtreleme Kararı
        forward, reason = self._should_forward(dev_id, lat, lon, now, bool(local_alerts))
        fog_latency_ms = round((time.perf_counter() - t_start) * 1000.0, 3)

        if forward:
            self.forwarded_packets += 1
            self.last_forwarded[dev_id] = {"lat": lat, "lon": lon, "ts": now}

            # Buluta gönderirken ham NMEA cümlesini çıkarıp yükü daha da optimize et
            filtered_payload = {
                "dev_id": dev_id,
                "seq": data.get("seq"),
                "ts": data.get("ts"),
                "fog_ts": round(now, 3),
                "fog_latency_ms": fog_latency_ms,
                "qos": data.get("qos", 1),
                "loc": loc,
                "sensors": data.get("sensors", {}),
                "radio": data.get("radio", {}),
                "fog_decision": reason,
                "note": data.get("note", ""),
            }
            out_str = json.dumps(filtered_payload, ensure_ascii=False)
            self.forwarded_bytes += len(out_str.encode("utf-8"))

            out_topic = f"{TOPIC_FILTERED_PREFIX}/{dev_id}/telemetry"
            client.publish(out_topic, out_str, qos=1)
            tag = "FORWARD"
        else:
            self.dropped_packets += 1
            tag = "DROPPED"

        # 3. Bant Genişliği Tasarruf İstatistiğini Yayınla
        saved_bytes = max(0, self.raw_bytes - self.forwarded_bytes)
        bw_saved_pct = round((saved_bytes / self.raw_bytes) * 100.0, 2) if self.raw_bytes > 0 else 0.0
        pkt_saved_pct = round((self.dropped_packets / self.raw_packets) * 100.0, 2) if self.raw_packets > 0 else 0.0

        stats = {
            "ts": round(now, 3),
            "raw_packets": self.raw_packets,
            "forwarded_packets": self.forwarded_packets,
            "dropped_packets": self.dropped_packets,
            "raw_bytes": self.raw_bytes,
            "forwarded_bytes": self.forwarded_bytes,
            "bandwidth_saved_pct": bw_saved_pct,
            "packet_reduction_pct": pkt_saved_pct,
            "local_alerts": self.local_alerts_generated,
            "last_latency_ms": fog_latency_ms,
        }
        client.publish(TOPIC_STATS, json.dumps(stats), qos=0)

        print(
            f"[FOG] #{data.get('seq', 0):03d} {tag:7s} | {reason:26s} | "
            f"Paket Tasarrufu: %{pkt_saved_pct:5.1f} | Bant Genişliği Tasarrufu: %{bw_saved_pct:5.1f}"
        )

    def run(self):
        self.client.connect(self.broker, self.port, keepalive=60)
        try:
            self.client.loop_forever()
        except KeyboardInterrupt:
            print("\n[FOG] Sis Bilişim işlemcisi durduruldu.")
            self.client.disconnect()


def main():
    parser = argparse.ArgumentParser(description="IoT Fog/Gateway İşlemcisi (PC-2)")
    parser.add_argument("--broker", default=BROKER_HOST, help="MQTT Broker IP adresi")
    parser.add_argument("--port", type=int, default=BROKER_PORT, help="MQTT port")
    parser.add_argument("--deadband", type=float, default=DEADBAND_DISTANCE_M, help="Minimum hareket eşiği (metre)")
    parser.add_argument("--heartbeat", type=float, default=DEADBAND_HEARTBEAT_S, help="Sabitken maksimum bekleme (sn)")
    args = parser.parse_args()

    fog = FogProcessor(args.broker, args.port, args.deadband, args.heartbeat)
    fog.run()


if __name__ == "__main__":
    main()
