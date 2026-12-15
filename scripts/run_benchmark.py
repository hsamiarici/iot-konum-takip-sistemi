"""
QoS 0 vs QoS 1 ve Fog Bant Genişliği Deney / Benchmark Aracı
============================================================
Hocaya ve final raporuna doğrudan konulabilecek somut ölçüm tablosu üretir:
  - Aynı 24 noktalı rotayı önce QoS 0, sonra QoS 1 ile koşturur.
  - Ortalama MQTT yayın gecikmesini (ms), ham/filtrelenmiş bayt miktarını,
    Dead-band elenen paket oranını (%) ve bant genişliği tasarrufunu (%) ölçer.

Kullanım:
  python scripts/run_benchmark.py
"""

import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import paho.mqtt.client as mqtt

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from shared.config import TOPIC_RAW_PREFIX
from shared.geo_utils import format_gpgga


def run_single_trial(qos: int, broker_port: int, cloud_port: int) -> dict:
    route_path = ROOT_DIR / "node1_edge" / "routes" / "campus_route.json"
    route = json.loads(route_path.read_text(encoding="utf-8"))

    with tempfile.TemporaryDirectory() as tmpdir:
        env = os.environ.copy()
        env["IOT_DB_PATH"] = os.path.join(tmpdir, f"bench_qos{qos}.db")

        p_broker = subprocess.Popen(
            [sys.executable, str(ROOT_DIR / "node2_fog_gateway" / "mini_broker.py"), "--host", "127.0.0.1", "--port", str(broker_port)],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        time.sleep(0.7)
        p_fog = subprocess.Popen(
            [sys.executable, str(ROOT_DIR / "node2_fog_gateway" / "fog_processor.py"), "--broker", "127.0.0.1", "--port", str(broker_port)],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        p_cloud = subprocess.Popen(
            [sys.executable, str(ROOT_DIR / "node3_cloud_app" / "server.py"), "--broker", "127.0.0.1", "--broker-port", str(broker_port), "--port", str(cloud_port)],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        pub_latencies_ms = []
        try:
            time.sleep(1.5)
            client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"bench-qos{qos}")
            client.connect("127.0.0.1", broker_port, keepalive=60)
            client.loop_start()
            time.sleep(0.3)

            topic = f"{TOPIC_RAW_PREFIX}/BENCH-{qos}/telemetry"
            for seq, wp in enumerate(route, start=1):
                payload = {
                    "dev_id": f"BENCH-{qos}",
                    "seq": seq,
                    "ts": round(time.time(), 4),
                    "qos": qos,
                    "loc": {"lat": wp["lat"], "lon": wp["lon"], "alt": wp["alt"], "speed": wp["speed"]},
                    "sensors": {"temp": wp["temp"], "accel_g": wp["accel_g"], "motion": wp["speed"] > 0, "bat": 90.0},
                    "radio": {"sat": 10, "rssi_dbm": -60},
                    "nmea": format_gpgga(wp["lat"], wp["lon"], wp["alt"], 10),
                    "note": wp.get("note", ""),
                }
                encoded = json.dumps(payload, ensure_ascii=False)
                t0 = time.perf_counter()
                info = client.publish(topic, encoded, qos=qos)
                info.wait_for_publish(timeout=3.0)
                pub_latencies_ms.append((time.perf_counter() - t0) * 1000.0)
                time.sleep(0.05)

            time.sleep(0.8)
            client.loop_stop()
            client.disconnect()

            with urllib.request.urlopen(f"http://127.0.0.1:{cloud_port}/api/state", timeout=5) as resp:
                state = json.loads(resp.read().decode("utf-8"))

            e2e_list = [t["e2e_latency_ms"] for t in state["telemetry"]]
            return {
                "qos": qos,
                "raw_packets": state["stats"]["raw_packets"],
                "forwarded_packets": state["stats"]["forwarded_packets"],
                "dropped_packets": state["stats"]["dropped_packets"],
                "raw_bytes": state["stats"]["raw_bytes"],
                "forwarded_bytes": state["stats"]["forwarded_bytes"],
                "bandwidth_saved_pct": state["stats"]["bandwidth_saved_pct"],
                "packet_reduction_pct": state["stats"]["packet_reduction_pct"],
                "avg_pub_ms": round(statistics.mean(pub_latencies_ms), 3),
                "avg_e2e_ms": round(statistics.mean(e2e_list), 3) if e2e_list else 0.0,
                "alerts_count": len(state["alerts"]),
            }
        finally:
            for p in (p_cloud, p_fog, p_broker):
                p.terminate()
                try:
                    p.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    p.kill()


def main():
    print("QoS 0 ve QoS 1 Benchmark başlatılıyor...")
    r0 = run_single_trial(qos=0, broker_port=1891, cloud_port=8011)
    r1 = run_single_trial(qos=1, broker_port=1892, cloud_port=8012)

    print("\n=== DENEY SONUÇ TABLOSU (Markdown) ===")
    print("| Metrik | MQTT QoS 0 (At-most-once) | MQTT QoS 1 (At-least-once) |")
    print("| :--- | :---: | :---: |")
    print(f"| Ham Paket Sayısı | {r0['raw_packets']} | {r1['raw_packets']} |")
    print(f"| Buluta İletilen Paket | {r0['forwarded_packets']} | {r1['forwarded_packets']} |")
    print(f"| Fog Dead-band Elenen Paket | {r0['dropped_packets']} (%{r0['packet_reduction_pct']}) | {r1['dropped_packets']} (%{r1['packet_reduction_pct']}) |")
    print(f"| Ham Veri Hacmi (Byte) | {r0['raw_bytes']} B | {r1['raw_bytes']} B |")
    print(f"| Filtrelenmiş Veri Hacmi (Byte) | {r0['forwarded_bytes']} B | {r1['forwarded_bytes']} B |")
    print(f"| **Bant Genişliği Tasarrufu** | **%{r0['bandwidth_saved_pct']}** | **%{r1['bandwidth_saved_pct']}** |")
    print(f"| Ort. Publish Gecikmesi (ms) | {r0['avg_pub_ms']} ms | {r1['avg_pub_ms']} ms |")
    print(f"| Ort. Uçtan Uca Gecikme (ms) | {r0['avg_e2e_ms']} ms | {r1['avg_e2e_ms']} ms |")
    print(f"| Üretilen Toplam Alarm | {r0['alerts_count']} | {r1['alerts_count']} |")


if __name__ == "__main__":
    main()
