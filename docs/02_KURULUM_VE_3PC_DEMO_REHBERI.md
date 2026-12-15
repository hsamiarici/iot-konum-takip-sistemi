# 3 Bilgisayarlı Dağıtık IoT Testbed Kurulum ve Canlı Demo Rehberi

Bu rehber, projeyi sunum gününde **3 farklı Windows bilgisayar** üzerinde sıfır dış donanımla ve harici internete bile ihtiyaç duymadan (yalnızca harita karoları için PC-3'te opsiyonel internet) çalıştırmak için hazırlanmıştır.

---

## 1. Ağ Topolojisi (AP Modu Kurulumu)

| Bilgisayar | Rol | Ağ Durumu | Çalışan Servisler |
| :--- | :--- | :--- | :--- |
| **PC-2** | **Fog / Gateway** | **Windows Mobil Etkin Nokta (AP Modu) AÇIK** (Genellikle IP: `192.168.137.1`) | `mini_broker.py` (veya Mosquitto) + `fog_processor.py` + Wireshark |
| **PC-1** | **Edge Node** | PC-2'nin Wi-Fi Hotspot ağına bağlı | `node1_edge/simulator.py` |
| **PC-3** | **Cloud / App** | PC-2'nin Wi-Fi Hotspot ağına bağlı | `node3_cloud_app/server.py` + Tarayıcı Dashboard |

---

## 2. Ön Hazırlık (3 Bilgisayarda Bir Kez Yapılır)

Her 3 bilgisayarda Python 3.10+ kurulu olmalı ve proje klasöründe bağımlılıklar yüklenmelidir:

```powershell
git clone https://github.com/hsamiarici/iot-konum-takip-sistemi.git
cd iot-konum-takip-sistemi
pip install -r requirements.txt
```

---

## 3. Adım Adım 3-PC Başlatma Sırası

### Adım 1 — PC-2 (Ağ ve Sis Bilişim Katmanı)
1. **AP Modunu Açın:** Windows Ayarları → Ağ ve İnternet → **Mobil Etkin Nokta** → Açık (Örn. Ağ adı: `IoT-Testbed-AP`).
2. **PC-2 IP Adresini Doğrulayın:**
   ```powershell
   ipconfig
   ```
   *"Yerel Ağ Bağlantısı\* "* altında IPv4 adresi genellikle **`192.168.137.1`** olur.
3. **Güvenlik Duvarında TCP 1883 Portuna İzin Verin** (Yönetici PowerShell):
   ```powershell
   New-NetFirewallRule -DisplayName "IoT MQTT 1883" -Direction Inbound -Protocol TCP -LocalPort 1883 -Action Allow
   ```
4. **MQTT Broker'ı Başlatın (Terminal 1):**
   * *Seçenek A (Sıfır kurulum — Önerilen):*
     ```powershell
     python node2_fog_gateway/mini_broker.py --host 0.0.0.0 --port 1883
     ```
   * *Seçenek B (Eclipse Mosquitto kuruluysa):*
     ```powershell
     mosquitto -c node2_fog_gateway/mosquitto.conf -v
     ```
5. **Fog İşlemcisini Başlatın (Terminal 2):**
   ```powershell
   python node2_fog_gateway/fog_processor.py --broker 127.0.0.1
   ```

---

### Adım 2 — PC-3 (Bulut ve Canlı Harita Katmanı)
1. PC-3'ü **`IoT-Testbed-AP`** Wi-Fi ağına bağlayın.
2. Cloud sunucusunu PC-2'nin IP adresiyle başlatın:
   ```powershell
   python node3_cloud_app/server.py --broker 192.168.137.1 --port 8000
   ```
3. Tarayıcıda **http://127.0.0.1:8000** adresini açın (Projeksiyon ekranına yansıtın).

---

### Adım 3 — PC-1 (Uç Cihaz / Edge Node)
1. PC-1'i **`IoT-Testbed-AP`** Wi-Fi ağına bağlayın.
2. Simülatörü başlatın:
   ```powershell
   python node1_edge/simulator.py --broker 192.168.137.1 --qos 1 --interval 1.5 --show-nmea
   ```

---

## 4. Wireshark ile Canlı Ağ Paketi Gösterimi (Jüriye Ekstra Puan)

PC-2 üzerinde **Wireshark** açın:
1. Mobil Etkin Nokta arayüzünü (genellikle `Local Area Connection* ...`) seçin.
2. Görüntüleme filtresine (Display Filter) şunu yazın:
   ```text
   mqtt
   ```
3. Jüriye canlı olarak şunları gösterin:
   * `Connect Command` ve `Connect Ack` (Oturum kurulumu)
   * `Publish Message` (`iot/raw/TRK-001/telemetry` — PC-1'den gelen ham JSON + NMEA)
   * `Publish Ack (PUBACK)` (QoS 1 teslimat onayı — `--qos 0` ile çalıştırıldığında kaybolduğunu gösterin!)
   * `Publish Message` (`iot/fog/TRK-001/telemetry` — PC-2'den PC-3'e giden filtrelenmiş daha küçük paket)

---

## 5. Sunum Günü Canlı Demo Senaryosu (5 Dakika)

1. **Dakika 1 (Duraklama & Dead-band):** Rota başındaki ilk 4 noktada araç sabit durur. PC-2 terminalinde `DROPPED` yazdığını ve PC-3 panelinde **Bant Genişliği Tasarrufu (%40+)** arttığını gösterin.
2. **Dakika 2 (Hareket & Hız Aşımı):** Araç hızlanıp 76–82 km/h'e çıktığında PC-2'nin **buluta gitmeden** yerel `FOG_GATEWAY • SPEED_LIMIT` alarmı ürettiğini gösterin.
3. **Dakika 3 (Geofence İhlali & Soğuk Zincir):** Araç 650 m'lik yeşil çemberin dışına çıktığında çemberin **KIRMIZIYA** döndüğünü, `CLOUD_GEOFENCE • GEOFENCE_BREACH` ve `COLD_CHAIN_TEMP` alarmlarının düştüğünü gösterin.
4. **Dakika 4 (Dinamik Sanal Çit):** Paneldeki sürgüyle yarıçapı 650 m'den 1000 m'ye çıkarıp haritanın anında güncellendiğini gösterin.
5. **Dakika 5 (Offline Tamponlama Testi):** PC-1'in Wi-Fi'ını 5 saniye kapatıp açın; `BUFFERED` yazan paketlerin bağlantı gelince otomatik senkronize edildiğini gösterin.
