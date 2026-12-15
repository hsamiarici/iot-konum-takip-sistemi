(() => {
  const map = L.map("map").setView([41.0082, 28.9784], 15);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: "&copy; OpenStreetMap contributors",
  }).addTo(map);

  let geofenceCircle = null;
  let routePolyline = L.polyline([], { color: "#0284c7", weight: 4, opacity: 0.85 }).addTo(map);
  let deviceMarker = null;
  let lastCoords = null;
  let currentGeofence = { center_lat: 41.0082, center_lon: 28.9784, radius_m: 650 };

  const el = (id) => document.getElementById(id);

  function drawGeofence(cfg, breach = false) {
    currentGeofence = cfg;
    const color = breach ? "#dc2626" : "#16a34a";
    if (geofenceCircle) {
      geofenceCircle.setLatLng([cfg.center_lat, cfg.center_lon]);
      geofenceCircle.setRadius(cfg.radius_m);
      geofenceCircle.setStyle({ color, fillColor: color });
    } else {
      geofenceCircle = L.circle([cfg.center_lat, cfg.center_lon], {
        radius: cfg.radius_m,
        color,
        fillColor: color,
        fillOpacity: 0.12,
        weight: 2,
      }).addTo(map);
    }
    el("radius-slider").value = cfg.radius_m;
    el("radius-label").textContent = `${Math.round(cfg.radius_m)} m`;
  }

  function updateTelemetry(t) {
    const lat = t.loc.lat;
    const lon = t.loc.lon;
    lastCoords = [lat, lon];

    if (!deviceMarker) {
      deviceMarker = L.circleMarker(lastCoords, {
        radius: 9,
        color: "#ffffff",
        weight: 2,
        fillColor: "#0284c7",
        fillOpacity: 1,
      }).addTo(map);
      map.setView(lastCoords, 15);
    } else {
      deviceMarker.setLatLng(lastCoords);
    }

    const inside = t.geofence ? t.geofence.inside : true;
    deviceMarker.setStyle({ fillColor: inside ? "#0284c7" : "#dc2626" });
    deviceMarker.bindPopup(
      `<strong>${t.dev_id}</strong><br>Hız: ${t.loc.speed} km/h<br>Sıcaklık: ${t.sensors.temp} °C<br>Pil: %${t.sensors.bat}`
    );

    routePolyline.addLatLng(lastCoords);

    el("dev-id").textContent = t.dev_id;
    el("m-speed").textContent = `${Number(t.loc.speed).toFixed(1)} km/h`;
    el("m-temp").textContent = `${Number(t.sensors.temp).toFixed(1)} °C`;
    el("m-bat").textContent = `%${Number(t.sensors.bat).toFixed(1)}`;
    el("m-radio").textContent = `${t.radio.sat} uydu / ${t.radio.rssi_dbm} dBm`;
    el("m-dist").textContent = t.geofence ? `${t.geofence.distance_m} m` : "--";
    el("m-lat").textContent = `${t.e2e_latency_ms} ms`;
    el("m-note").textContent = t.note || `Fog Kararı: ${t.fog_decision}`;

    const badge = el("geo-status-badge");
    if (inside) {
      badge.textContent = "GÜVENLİ BÖLGE İÇİ";
      badge.className = "geo-badge inside";
      drawGeofence(currentGeofence, false);
    } else {
      badge.textContent = "GEOFENCE İHLALİ!";
      badge.className = "geo-badge breach";
      drawGeofence(currentGeofence, true);
    }
  }

  function updateStats(s) {
    if (!s) return;
    el("s-packets").textContent = `${s.raw_packets} / ${s.forwarded_packets} / ${s.dropped_packets}`;
    el("s-bw").textContent = `%${Number(s.bandwidth_saved_pct || 0).toFixed(1)}`;
    el("s-pkt-red").textContent = `%${Number(s.packet_reduction_pct || 0).toFixed(1)}`;
    el("s-fog-alerts").textContent = `${s.local_alerts || 0}`;
  }

  function prependAlert(a) {
    const list = el("alert-list");
    const empty = list.querySelector(".empty");
    if (empty) empty.remove();

    const li = document.createElement("li");
    li.className = a.severity || "MEDIUM";
    const timeStr = new Date((a.ts || Date.now() / 1000) * 1000).toLocaleTimeString("tr-TR");
    li.innerHTML = `
      <div class="alert-meta">
        <span><strong>${a.source}</strong> &bull; ${a.type}</span>
        <span>${timeStr}</span>
      </div>
      <div>${a.message}</div>
    `;
    list.prepend(li);
    while (list.children.length > 40) {
      list.lastElementChild.remove();
    }
  }

  async function loadInitialState() {
    const res = await fetch("/api/state");
    const data = await res.json();
    drawGeofence(data.geofence);
    updateStats(data.stats);
    for (const pt of data.telemetry || []) {
      updateTelemetry(pt);
    }
    for (const a of (data.alerts || []).reverse()) {
      prependAlert(a);
    }
  }

  function connectWS() {
    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(`${proto}//${location.host}/ws`);
    const dot = el("conn-dot");
    const status = el("ws-status");

    ws.onopen = () => {
      dot.classList.add("online");
      status.textContent = "Canlı Bağlı (WebSocket)";
    };
    ws.onclose = () => {
      dot.classList.remove("online");
      status.textContent = "Yeniden bağlanıyor...";
      setTimeout(connectWS, 2000);
    };
    ws.onmessage = (ev) => {
      const msg = JSON.parse(ev.data);
      if (msg.event === "telemetry") updateTelemetry(msg.data);
      else if (msg.event === "stats") updateStats(msg.data);
      else if (msg.event === "alert") prependAlert(msg.data);
      else if (msg.event === "geofence") drawGeofence(msg.data);
      else if (msg.event === "cleared") {
        routePolyline.setLatLngs([]);
        el("alert-list").innerHTML = '<li class="empty">Kayıtlar temizlendi.</li>';
      }
    };
  }

  el("radius-slider").addEventListener("change", async (ev) => {
    const radius_m = Number(ev.target.value);
    el("radius-label").textContent = `${radius_m} m`;
    await fetch("/api/geofence", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...currentGeofence, radius_m }),
    });
  });

  el("btn-center").addEventListener("click", () => {
    if (lastCoords) map.setView(lastCoords, 16);
  });

  el("btn-clear").addEventListener("click", async () => {
    await fetch("/api/clear", { method: "POST" });
  });

  loadInitialState().then(connectWS);
})();
