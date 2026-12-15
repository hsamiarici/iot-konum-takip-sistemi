"""
DÜĞÜM 1 (PC-1): Uç Cihaz / Algılama Katmanı (Software-Defined Edge Node)
========================================================================
Görevi:
  - Gerçek bir GNSS (GPS/GLONASS/Galileo) + İvmeölçer (MPU6050) + Sıcaklık (SHT31)
    donanım düğümünü yazılımsal olarak simüle eder.
  - Her adımda gerçek NMEA-0183 ($GPGGA) cümlesi ve optimize JSON telemetri paketi üretir.
  - MQTT protokolü (QoS 0 veya QoS 1) üzerinden PC-2'deki Fog/Gateway düğümüne yayınlar.
  - Bağlantı koptuğunda veriyi yerel diske (offline_buffer.jsonl) tamponlar (Store-and-Forward)
    ve bağlantı geri geldiğinde sırayla iletir.

Kullanım:
  python node1_edge/simulator.py --broker 192.168.137.1 --qos 1 --interval 1.5
"""

import argparse
import json
import os
import random
import sys
import time
from pathlib import Path

import paho.mqtt.client as mqtt

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from shared.config import BROKER_HOST, BROKER_PORT, TOPIC_RAW_PREFIX
from shared.geo_utils import format_gpgga

DEFAULT_ROUTE_PATH = Path(__file__).resolve().parent / "routes" / "campus_route.json"
OFFLINE_BUFFER_PATH = Path(__file__).resolve().parent / "offline_buffer.jsonl"


def load_route(route_path: Path):
    with open(route_path, "r", encoding="utf-8") as f:
        return json.load(f)


def append_offline_buffer(payload: dict):
    with open(OFFLINE_BUFFER_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(payload, ensure_ascii=False) + "\n")


def flush_offline_buffer(client: mqtt.Client, topic: str, qos: int) -> int:
    if not OFFLINE_BUFFER_PATH.exists():
        return 0
    lines = OFFLINE_BUFFER_PATH.read_text(encoding="utf-8").splitlines()
    if not lines:
        return 0
    sent = 0
    remaining = []
    for line in lines:
        if not line.strip():
            continue
        info = client.publish(topic, line, qos=qos)
        if info.rc == mqtt.MQTT_ERR_SUCCESS:
            sent += 1
        else:
            remaining.append(line)
    if remaining:
        OFFLINE_BUFFER_PATH.write_text("\n".join(remaining) + "\n", encoding="utf-8")
    else:
        OFFLINE_BUFFER_PATH.unlink(missing_ok=True)
    return sent


def main():
    parser = argparse.ArgumentParser(description="IoT Edge Node (PC-1) Konum & Telemetri Simülatörü")
    parser.add_argument("--broker", default=BROKER_HOST, help="PC-2 MQTT Broker IP adresi")
    parser.add_argument("--port", type=int, default=BROKER_PORT, help="MQTT port (varsayılan 1883)")
    parser.add_argument("--device-id", default="TRK-001", help="Cihaz kimliği (dev_id)")
    parser.add_argument("--qos", type=int, choices=[0, 1], default=1, help="MQTT QoS seviyesi (0 veya 1)")
    parser.add_argument("--interval", type=float, default=1.5, help="Gönderim periyodu (saniye)")
    parser.add_argument("--route", default=str(DEFAULT_ROUTE_PATH), help="Rota JSON dosya yolu")
    parser.add_argument("--once", action="store_true", help="Rotayı tek tur oynatıp çık")
    parser.add_argument("--show-nmea", action="store_true", help="Üretilen ham NMEA $GPGGA cümlesini yazdır")
    args = parser.parse_args()

    route = load_route(Path(args.route))
    topic = f"{TOPIC_RAW_PREFIX}/{args.device_id}/telemetry"

    connected_flag = {"ok": False}

    def on_connect(client, userdata, flags, reason_code, properties=None):
        connected_flag["ok"] = (reason_code == 0)
        if connected_flag["ok"]:
            print(f"[EDGE] Broker bağlantısı kuruldu -> {args.broker}:{args.port} (QoS={args.qos})")
            flushed = flush_offline_buffer(client, topic, args.qos)
            if flushed:
                print(f"[EDGE] Offline tampondan {flushed} paket senkronize edildi.")
        else:
            print(f"[EDGE] Bağlantı hatası: reason_code={reason_code}")

    def on_disconnect(client, userdata, disconnect_flags, reason_code, properties=None):
        connected_flag["ok"] = False
        print(f"[EDGE] Broker bağlantısı kesildi (rc={reason_code}). Offline tamponlama aktif.")

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"edge-{args.device_id}")
    client.on_connect = on_connect
    client.on_disconnect = on_disconnect

    try:
        client.connect(args.broker, args.port, keepalive=60)
    except Exception as exc:
        print(f"[EDGE] İlk bağlantı kurulamadı ({exc}). Offline modda devam ediliyor...")

    client.loop_start()

    seq = 0
    battery = 96.0
    print(f"[EDGE] Cihaz={args.device_id} | Rota={len(route)} nokta | Topic={topic}")
    print("-" * 78)

    try:
        while True:
            for idx, wp in enumerate(route, start=1):
                seq += 1
                # Gerçekçi küçük GNSS ve sensör gürültüsü
                lat = round(wp["lat"] + random.uniform(-0.000005, 0.000005), 6)
                lon = round(wp["lon"] + random.uniform(-0.000005, 0.000005), 6)
                speed = round(max(0.0, wp["speed"] + random.uniform(-0.8, 0.8)) if wp["speed"] > 0 else 0.0, 2)
                temp = round(wp["temp"] + random.uniform(-0.1, 0.1), 2)
                accel_g = round(wp["accel_g"] + random.uniform(-0.02, 0.02), 2)
                satellites = random.randint(8, 12)
                rssi_dbm = random.randint(-72, -52)
                battery = round(max(12.0, battery - (0.18 if speed > 0 else 0.04)), 2)

                nmea_sentence = format_gpgga(lat, lon, wp["alt"], satellites)

                payload = {
                    "dev_id": args.device_id,
                    "seq": seq,
                    "ts": round(time.time(), 3),
                    "qos": args.qos,
                    "loc": {
                        "lat": lat,
                        "lon": lon,
                        "alt": wp["alt"],
                        "speed": speed,
                    },
                    "sensors": {
                        "temp": temp,
                        "accel_g": accel_g,
                        "motion": speed > 0.5,
                        "bat": battery,
                    },
                    "radio": {
                        "sat": satellites,
                        "rssi_dbm": rssi_dbm,
                    },
                    "nmea": nmea_sentence,
                    "note": wp.get("note", ""),
                }

                encoded = json.dumps(payload, ensure_ascii=False)
                byte_len = len(encoded.encode("utf-8"))

                if connected_flag["ok"]:
                    t0 = time.perf_counter()
                    info = client.publish(topic, encoded, qos=args.qos)
                    if args.qos == 1:
                        info.wait_for_publish(timeout=3.0)
                    pub_ms = (time.perf_counter() - t0) * 1000.0
                    status = f"SENT ({byte_len}B, {pub_ms:.1f}ms)"
                else:
                    append_offline_buffer(payload)
                    status = f"BUFFERED ({byte_len}B)"

                print(
                    f"[#{seq:03d} | {idx:02d}/{len(route)}] {status} | "
                    f"({lat:.5f}, {lon:.5f}) | {speed:5.1f} km/h | {temp:4.1f}°C | Bat:{battery:5.1f}% | {wp.get('note', '')}"
                )
                if args.show_nmea:
                    print(f"       NMEA: {nmea_sentence}")

                time.sleep(args.interval)

            if args.once:
                break
            print("[EDGE] Rota tamamlandı, yeni tur başlıyor...")
    except KeyboardInterrupt:
        print("\n[EDGE] Simülatör durduruldu.")
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
