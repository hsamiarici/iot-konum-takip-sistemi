"""
DÜĞÜM 3 (PC-3): Bulut & Uygulama Katmanı (Cloud Backend + Geofencing + Dashboard)
=================================================================================
Görevi:
  1. PC-2 (Fog/Gateway) üzerindeki MQTT Broker'a bağlanarak filtrelenmiş telemetriyi
     (`iot/fog/+/telemetry`), yerel alarmları (`iot/alerts`) ve bant genişliği
     istatistiklerini (`iot/fog/stats`) dinler.
  2. Haversine formülü ile gerçek zamanlı Geofencing (Sanal Çit) kontrolü yapar;
     sınır ihlalinde CLOUD_GEOFENCE alarmı üretir.
  3. Tüm verileri zaman serisi olarak SQLite veritabanına kaydeder.
  4. WebSocket (`/ws`) üzerinden Leaflet.js canlı harita arayüzüne anlık veri aktarır.

Kullanım:
  python node3_cloud_app/server.py --broker 192.168.137.1 --port 8000
"""

import argparse
import asyncio
import json
import sqlite3
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Set

import paho.mqtt.client as mqtt
import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from shared.config import (
    BROKER_HOST,
    BROKER_PORT,
    CLOUD_HOST,
    CLOUD_PORT,
    DB_PATH,
    DEFAULT_GEOFENCE,
    TOPIC_ALERTS,
    TOPIC_FILTERED_PREFIX,
    TOPIC_STATS,
)
from shared.geo_utils import is_inside_circle_geofence

STATIC_DIR = Path(__file__).resolve().parent / "static"


class GeofenceUpdate(BaseModel):
    name: str = "Güvenli Bölge"
    center_lat: float
    center_lon: float
    radius_m: float


class CloudState:
    def __init__(self, broker: str, broker_port: int, db_path: str):
        self.broker = broker
        self.broker_port = broker_port
        self.db_path = db_path
        self.geofence: Dict[str, Any] = dict(DEFAULT_GEOFENCE)
        self.device_inside_state: Dict[str, bool] = {}
        self.fog_stats: Dict[str, Any] = {
            "raw_packets": 0,
            "forwarded_packets": 0,
            "dropped_packets": 0,
            "raw_bytes": 0,
            "forwarded_bytes": 0,
            "bandwidth_saved_pct": 0.0,
            "packet_reduction_pct": 0.0,
            "local_alerts": 0,
            "last_latency_ms": 0.0,
        }
        self.ws_clients: Set[WebSocket] = set()
        self.loop: asyncio.AbstractEventLoop | None = None
        self.mqtt_client: mqtt.Client | None = None
        self.mqtt_connected = False
        self._init_db()

    def _init_db(self):
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS telemetry (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    dev_id TEXT NOT NULL,
                    seq INTEGER,
                    ts REAL NOT NULL,
                    lat REAL NOT NULL,
                    lon REAL NOT NULL,
                    alt REAL,
                    speed REAL,
                    temp REAL,
                    accel_g REAL,
                    bat REAL,
                    sat INTEGER,
                    rssi_dbm INTEGER,
                    inside_geofence INTEGER,
                    geofence_dist_m REAL,
                    e2e_latency_ms REAL,
                    fog_decision TEXT,
                    note TEXT
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source TEXT NOT NULL,
                    dev_id TEXT NOT NULL,
                    type TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    message TEXT NOT NULL,
                    ts REAL NOT NULL
                )
                """
            )
            conn.commit()

    def save_telemetry(self, row: dict):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO telemetry (
                    dev_id, seq, ts, lat, lon, alt, speed, temp, accel_g,
                    bat, sat, rssi_dbm, inside_geofence, geofence_dist_m,
                    e2e_latency_ms, fog_decision, note
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    row["dev_id"],
                    row.get("seq"),
                    row["ts"],
                    row["loc"]["lat"],
                    row["loc"]["lon"],
                    row["loc"].get("alt", 0.0),
                    row["loc"].get("speed", 0.0),
                    row["sensors"].get("temp", 0.0),
                    row["sensors"].get("accel_g", 1.0),
                    row["sensors"].get("bat", 100.0),
                    row["radio"].get("sat", 0),
                    row["radio"].get("rssi_dbm", -70),
                    1 if row["geofence"]["inside"] else 0,
                    row["geofence"]["distance_m"],
                    row["e2e_latency_ms"],
                    row.get("fog_decision", ""),
                    row.get("note", ""),
                ),
            )
            conn.commit()

    def save_alert(self, alert: dict):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO alerts (source, dev_id, type, severity, message, ts)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    alert.get("source", "CLOUD"),
                    alert.get("dev_id", "UNKNOWN"),
                    alert.get("type", "INFO"),
                    alert.get("severity", "MEDIUM"),
                    alert.get("message", ""),
                    alert.get("ts", time.time()),
                ),
            )
            conn.commit()

    def get_recent_telemetry(self, limit: int = 200) -> List[dict]:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM telemetry ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        result = []
        for r in reversed(rows):
            result.append(
                {
                    "dev_id": r["dev_id"],
                    "seq": r["seq"],
                    "ts": r["ts"],
                    "loc": {
                        "lat": r["lat"],
                        "lon": r["lon"],
                        "alt": r["alt"],
                        "speed": r["speed"],
                    },
                    "sensors": {
                        "temp": r["temp"],
                        "accel_g": r["accel_g"],
                        "bat": r["bat"],
                    },
                    "radio": {"sat": r["sat"], "rssi_dbm": r["rssi_dbm"]},
                    "geofence": {
                        "inside": bool(r["inside_geofence"]),
                        "distance_m": r["geofence_dist_m"],
                    },
                    "e2e_latency_ms": r["e2e_latency_ms"],
                    "fog_decision": r["fog_decision"],
                    "note": r["note"],
                }
            )
        return result

    def get_recent_alerts(self, limit: int = 50) -> List[dict]:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM alerts ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    def clear_data(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("DELETE FROM telemetry")
            conn.execute("DELETE FROM alerts")
            conn.commit()
        self.device_inside_state.clear()

    async def broadcast(self, event_type: str, payload: Any):
        if not self.ws_clients:
            return
        message = json.dumps({"event": event_type, "data": payload}, ensure_ascii=False)
        dead = []
        for ws in list(self.ws_clients):
            try:
                await ws.send_text(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.ws_clients.discard(ws)

    def _schedule_broadcast(self, event_type: str, payload: Any):
        if self.loop and self.loop.is_running():
            asyncio.run_coroutine_threadsafe(self.broadcast(event_type, payload), self.loop)

    def start_mqtt(self):
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="cloud-app-server")
        self.mqtt_client = client

        def on_connect(c, userdata, flags, reason_code, properties=None):
            self.mqtt_connected = (reason_code == 0)
            if self.mqtt_connected:
                c.subscribe(f"{TOPIC_FILTERED_PREFIX}/+/telemetry", qos=1)
                c.subscribe(TOPIC_ALERTS, qos=1)
                c.subscribe(TOPIC_STATS, qos=0)
                print(f"[CLOUD] MQTT Broker bağlantısı kuruldu -> {self.broker}:{self.broker_port}")
            else:
                print(f"[CLOUD] MQTT bağlantı hatası: {reason_code}")

        def on_message(c, userdata, msg):
            try:
                data = json.loads(msg.payload.decode("utf-8"))
            except Exception:
                return

            if msg.topic == TOPIC_STATS:
                self.fog_stats = data
                self._schedule_broadcast("stats", data)
                return

            if msg.topic == TOPIC_ALERTS:
                self.save_alert(data)
                self._schedule_broadcast("alert", data)
                return

            # Filtrelenmiş telemetri (iot/fog/{dev_id}/telemetry)
            now = time.time()
            dev_id = data.get("dev_id", "UNKNOWN")
            loc = data.get("loc", {})
            lat = float(loc.get("lat", 0.0))
            lon = float(loc.get("lon", 0.0))

            inside, dist_m = is_inside_circle_geofence(
                lat,
                lon,
                self.geofence["center_lat"],
                self.geofence["center_lon"],
                self.geofence["radius_m"],
            )
            e2e_ms = round(max(0.0, (now - float(data.get("ts", now))) * 1000.0), 2)

            enriched = {
                "dev_id": dev_id,
                "seq": data.get("seq"),
                "ts": data.get("ts", now),
                "qos": data.get("qos", 1),
                "loc": loc,
                "sensors": data.get("sensors", {}),
                "radio": data.get("radio", {}),
                "geofence": {
                    "inside": inside,
                    "distance_m": dist_m,
                    "radius_m": self.geofence["radius_m"],
                },
                "e2e_latency_ms": e2e_ms,
                "fog_decision": data.get("fog_decision", ""),
                "note": data.get("note", ""),
            }
            self.save_telemetry(enriched)
            self._schedule_broadcast("telemetry", enriched)

            # Geofence geçiş / ihlal alarmı
            prev_inside = self.device_inside_state.get(dev_id, True)
            self.device_inside_state[dev_id] = inside
            if not inside and prev_inside:
                geo_alert = {
                    "source": "CLOUD_GEOFENCE",
                    "dev_id": dev_id,
                    "type": "GEOFENCE_BREACH",
                    "severity": "CRITICAL",
                    "message": (
                        f"GÜVENLİ BÖLGE İHLALİ! Merkeze mesafe {dist_m:.1f} m "
                        f"(Sınır: {self.geofence['radius_m']:.0f} m)"
                    ),
                    "ts": round(now, 3),
                }
                self.save_alert(geo_alert)
                self._schedule_broadcast("alert", geo_alert)
            elif inside and not prev_inside:
                geo_ok = {
                    "source": "CLOUD_GEOFENCE",
                    "dev_id": dev_id,
                    "type": "GEOFENCE_RETURN",
                    "severity": "INFO",
                    "message": f"Cihaz güvenli bölgeye geri döndü ({dist_m:.1f} m).",
                    "ts": round(now, 3),
                }
                self.save_alert(geo_ok)
                self._schedule_broadcast("alert", geo_ok)

        client.on_connect = on_connect
        client.on_message = on_message
        try:
            client.connect_async(self.broker, self.broker_port, keepalive=60)
            client.loop_start()
        except Exception as exc:
            print(f"[CLOUD] MQTT başlatma uyarısı: {exc}")

    def stop_mqtt(self):
        if self.mqtt_client:
            self.mqtt_client.loop_stop()
            self.mqtt_client.disconnect()


state: CloudState | None = None


def create_app(broker: str = BROKER_HOST, broker_port: int = BROKER_PORT, db_path: str = DB_PATH) -> FastAPI:
    global state
    state = CloudState(broker=broker, broker_port=broker_port, db_path=db_path)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        assert state is not None
        state.loop = asyncio.get_running_loop()
        state.start_mqtt()
        yield
        state.stop_mqtt()

    app = FastAPI(title="IoT Dağıtık Konum Takip ve Geofencing Sunucusu", lifespan=lifespan)
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/")
    async def index():
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/api/state")
    async def api_state():
        assert state is not None
        return {
            "mqtt_connected": state.mqtt_connected,
            "broker": f"{state.broker}:{state.broker_port}",
            "geofence": state.geofence,
            "telemetry": state.get_recent_telemetry(200),
            "alerts": state.get_recent_alerts(50),
            "stats": state.fog_stats,
        }

    @app.post("/api/geofence")
    async def update_geofence(cfg: GeofenceUpdate):
        assert state is not None
        state.geofence = cfg.model_dump()
        await state.broadcast("geofence", state.geofence)
        return {"ok": True, "geofence": state.geofence}

    @app.post("/api/clear")
    async def clear_history():
        assert state is not None
        state.clear_data()
        await state.broadcast("cleared", {})
        return {"ok": True}

    @app.websocket("/ws")
    async def websocket_endpoint(ws: WebSocket):
        assert state is not None
        await ws.accept()
        state.ws_clients.add(ws)
        try:
            while True:
                await ws.receive_text()
        except WebSocketDisconnect:
            state.ws_clients.discard(ws)

    return app


def main():
    parser = argparse.ArgumentParser(description="IoT Cloud & Dashboard Sunucusu (PC-3)")
    parser.add_argument("--broker", default=BROKER_HOST, help="PC-2 MQTT Broker IP adresi")
    parser.add_argument("--broker-port", type=int, default=BROKER_PORT, help="MQTT port (1883)")
    parser.add_argument("--host", default=CLOUD_HOST, help="Web sunucu dinleme adresi")
    parser.add_argument("--port", type=int, default=CLOUD_PORT, help="Web sunucu portu (8000)")
    args = parser.parse_args()

    app = create_app(broker=args.broker, broker_port=args.broker_port)
    print(f"[CLOUD] Dashboard adresi: http://127.0.0.1:{args.port}")
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
