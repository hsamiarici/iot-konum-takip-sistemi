"""
IoT Dağıtık Konum Takip Sistemi - Kapsamlı Birim ve Entegrasyon Test Paketi
===========================================================================
Test Edilen Bileşenler:
  1. Coğrafi Hesaplamalar: Haversine mesafe, Dairesel Geofence, Ray-Casting Poligon
  2. NMEA-0183 ($GPGGA) üretim formatı ve XOR Checksum doğrulaması
  3. Fog Gateway: Dead-band mekansal filtreleme, Heartbeat geçişi, Yerel Alarm üretimi
  4. Mini MQTT 3.1.1 Broker: Wildcard (+ ve #) topic eşleştirme
  5. Uçtan Uca Entegrasyon: Edge -> MiniBroker -> Fog -> Cloud (FastAPI + SQLite)
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from node2_fog_gateway.fog_processor import FogProcessor
from node2_fog_gateway.mini_broker import topic_matches
from shared.geo_utils import (
    _nmea_checksum,
    format_gpgga,
    haversine_distance_m,
    is_inside_circle_geofence,
    is_inside_polygon,
)


class TestGeoUtils(unittest.TestCase):
    def test_haversine_zero_distance(self):
        self.assertAlmostEqual(haversine_distance_m(41.0082, 28.9784, 41.0082, 28.9784), 0.0, places=3)

    def test_haversine_known_distance_istanbul_ankara(self):
        # İstanbul (41.0082, 28.9784) - Ankara (39.9334, 32.8597) ~ 349-352 km
        dist_km = haversine_distance_m(41.0082, 28.9784, 39.9334, 32.8597) / 1000.0
        self.assertTrue(345.0 < dist_km < 355.0, f"Beklenen ~350 km, bulunan: {dist_km:.2f} km")

    def test_circle_geofence_inside_and_outside(self):
        inside, dist_in = is_inside_circle_geofence(41.0090, 28.9780, 41.0082, 28.9784, 650.0)
        self.assertTrue(inside)
        self.assertLess(dist_in, 650.0)

        outside, dist_out = is_inside_circle_geofence(41.0160, 28.9740, 41.0082, 28.9784, 650.0)
        self.assertFalse(outside)
        self.assertGreater(dist_out, 650.0)

    def test_polygon_ray_casting(self):
        square = [
            (41.000, 28.970),
            (41.000, 28.990),
            (41.020, 28.990),
            (41.020, 28.970),
        ]
        self.assertTrue(is_inside_polygon(41.010, 28.980, square))
        self.assertFalse(is_inside_polygon(41.025, 28.980, square))

    def test_nmea_gpgga_format_and_checksum(self):
        sentence = format_gpgga(41.0082, 28.9784, alt_m=35.0, satellites=10, hdop=0.8)
        self.assertTrue(sentence.startswith("$GPGGA,"))
        self.assertIn("*", sentence)
        body, cs = sentence[1:].split("*")
        self.assertEqual(cs, _nmea_checksum(body))
        parts = body.split(",")
        self.assertEqual(parts[3], "N")
        self.assertEqual(parts[5], "E")
        self.assertEqual(parts[7], "10")


class TestMQTTWildcards(unittest.TestCase):
    def test_topic_matching(self):
        self.assertTrue(topic_matches("iot/raw/+/telemetry", "iot/raw/TRK-001/telemetry"))
        self.assertFalse(topic_matches("iot/raw/+/telemetry", "iot/fog/TRK-001/telemetry"))
        self.assertTrue(topic_matches("iot/#", "iot/fog/TRK-001/telemetry"))
        self.assertTrue(topic_matches("iot/alerts", "iot/alerts"))
        self.assertFalse(topic_matches("iot/alerts", "iot/alerts/extra"))


class TestFogLogic(unittest.TestCase):
    def test_deadband_and_heartbeat(self):
        fog = FogProcessor("127.0.0.1", 1883, deadband_m=5.0, heartbeat_s=10.0)
        t0 = 1000.0
        # İlk paket her zaman geçer
        ok, reason = fog._should_forward("TRK-1", 41.00820, 28.97840, t0, has_alert=False)
        self.assertTrue(ok)
        fog.last_forwarded["TRK-1"] = {"lat": 41.00820, "lon": 28.97840, "ts": t0}

        # 1 metre hareket ve 2 sn sonra -> elenmeli (DEADBAND_DROP)
        ok, reason = fog._should_forward("TRK-1", 41.00821, 28.97840, t0 + 2.0, has_alert=False)
        self.assertFalse(ok)
        self.assertIn("DEADBAND_DROP", reason)

        # 11 sn sonra sabit kalsa bile -> HEARTBEAT geçmeli
        ok, reason = fog._should_forward("TRK-1", 41.00821, 28.97840, t0 + 11.0, has_alert=False)
        self.assertTrue(ok)
        self.assertIn("HEARTBEAT", reason)

        # 50 metre hareket -> MOVED geçmeli
        ok, reason = fog._should_forward("TRK-1", 41.00870, 28.97840, t0 + 3.0, has_alert=False)
        self.assertTrue(ok)
        self.assertIn("MOVED", reason)

    def test_local_alert_detection(self):
        fog = FogProcessor("127.0.0.1", 1883, deadband_m=5.0, heartbeat_s=10.0)
        sample = {
            "dev_id": "TRK-9",
            "loc": {"lat": 41.0, "lon": 28.9, "speed": 85.0},
            "sensors": {"temp": 9.5, "accel_g": 4.2, "bat": 15.0},
        }
        alerts = fog._detect_local_alerts(sample)
        types = {a["type"] for a in alerts}
        self.assertEqual(types, {"SPEED_LIMIT", "SHOCK_IMPACT", "COLD_CHAIN_TEMP", "LOW_BATTERY"})


class TestEndToEndPipeline(unittest.TestCase):
    def test_full_three_node_flow(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_file = os.path.join(tmpdir, "test_telemetry.db")
            env = os.environ.copy()
            env["IOT_DB_PATH"] = db_file

            broker_port = "1889"
            cloud_port = "8009"

            p_broker = subprocess.Popen(
                [sys.executable, str(ROOT_DIR / "node2_fog_gateway" / "mini_broker.py"), "--host", "127.0.0.1", "--port", broker_port],
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            time.sleep(0.8)
            p_fog = subprocess.Popen(
                [sys.executable, str(ROOT_DIR / "node2_fog_gateway" / "fog_processor.py"), "--broker", "127.0.0.1", "--port", broker_port],
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            p_cloud = subprocess.Popen(
                [sys.executable, str(ROOT_DIR / "node3_cloud_app" / "server.py"), "--broker", "127.0.0.1", "--broker-port", broker_port, "--port", cloud_port],
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

            try:
                time.sleep(1.5)
                sim = subprocess.run(
                    [
                        sys.executable,
                        str(ROOT_DIR / "node1_edge" / "simulator.py"),
                        "--broker", "127.0.0.1",
                        "--port", broker_port,
                        "--qos", "1",
                        "--interval", "0.05",
                        "--once",
                    ],
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=20,
                )
                self.assertEqual(sim.returncode, 0, sim.stderr)
                time.sleep(0.8)

                with urllib.request.urlopen(f"http://127.0.0.1:{cloud_port}/api/state", timeout=5) as resp:
                    data = json.loads(resp.read().decode("utf-8"))

                self.assertTrue(data["mqtt_connected"])
                self.assertGreaterEqual(data["stats"]["raw_packets"], 24)
                self.assertGreater(data["stats"]["dropped_packets"], 0)
                self.assertGreater(data["stats"]["bandwidth_saved_pct"], 10.0)
                alert_types = {a["type"] for a in data["alerts"]}
                self.assertIn("SPEED_LIMIT", alert_types)
                self.assertIn("COLD_CHAIN_TEMP", alert_types)
                self.assertIn("GEOFENCE_BREACH", alert_types)
            finally:
                for p in (p_cloud, p_fog, p_broker):
                    p.terminate()
                    try:
                        p.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        p.kill()


if __name__ == "__main__":
    unittest.main(verbosity=2)
