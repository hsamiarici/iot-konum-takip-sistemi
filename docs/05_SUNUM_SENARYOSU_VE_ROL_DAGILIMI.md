# Sunum Günü Kılavuzu: Rol Dağılımı, Dakika Dakika Akış ve B Planı

Bu rehber, sunum günü masada **3 bilgisayarı** kurup hocaya ve sınıfa kusursuz, özgüvenli bir canlı demo yapmanız için hazırlanmıştır.

---

## 1. Masadaki Fiziksel Yerleşim ve Rol Dağılımı

Masaya 3 bilgisayarı soldan sağa veri akışı sırasıyla dizin:

```text
  [ PC-1: EDGE ]  ---- Wi-Fi ---->  [ PC-2: FOG / AP ]  ---- Wi-Fi ---->  [ PC-3: CLOUD / HARİTA ]
   (Kişi 1)                          (Kişi 2 - Merkez)                      (Projeksiyon Ekranı)
```

* **Konuşmacı 1 (PC-1 — Edge & Problem/Teori):**
  * Projenin amacını, konum tespiti tekniklerini (GNSS, Wi-Fi RSSI, UWB), ham NMEA/JSON verisini ve PC-1 simülatörünü anlatır.
  * Canlı demoda `simulator.py` komutunu çalıştırır, gerekirse Wi-Fi'ı kapatıp açarak **Offline Tamponlama**yı gösterir.
* **Konuşmacı 2 (PC-2 — Ağ/Fog & Protokoller):**
  * AP Modu yerel ağını, MQTT protokolünü (QoS 0 vs 1), Dead-band filtrelemeyi ve bant genişliği tasarrufunu anlatır.
  * Canlı demoda **PC-2 terminalindeki `DROPPED` / `FORWARD` satırlarını** ve **Wireshark `mqtt` ekranını** gösterir.
* **Konuşmacı 3 (veya 2 kişiyseniz ortak — PC-3 Cloud & Geofencing):**
  * Projeksiyona bağlı PC-3'te canlı **Leaflet haritasını**, Haversine Geofencing çemberini, dinamik yarıçap sürgüsünü, canlı alarm günlüğünü ve güvenlik/güç bütçesi sonuçlarını sunar.

---

## 2. Sunumdan 15 Dakika Önce Kontrol Listesi

1. **PC-2'de:** Windows Mobil Etkin Nokta'yı açın (`IoT-Testbed-AP`). `ipconfig` ile IP'yi kontrol edin (`192.168.137.1`).
2. **PC-1 ve PC-3'ü** bu Wi-Fi ağına bağlayın.
3. **PC-2'de** `mini_broker.py` ve `fog_processor.py` başlatın.
4. **PC-3'te** `server.py --broker 192.168.137.1` başlatın ve tarayıcıda `http://127.0.0.1:8000` açıp **"Rotayı Temizle"** butonuna basın.
5. **PC-1'de** şu komutu yazıp **Enter'a basmadan** bekletin:
   ```powershell
   python node1_edge/simulator.py --broker 192.168.137.1 --qos 1 --interval 1.5 --show-nmea
   ```
6. *(Opsiyonel)* PC-2'de Wireshark'ı açıp `mqtt` filtresini hazır edin.

---

## 3. 8 Dakikalık İdeal Sunum Akışı

| Süre | Bölüm | Ne Anlatılacak / Ne Gösterilecek? |
| :--- | :--- | :--- |
| **00:00 – 01:30** | **Giriş & Mimari** | *"Dışarıdan tek bir Arduino alıp basit devre kurmak yerine, endüstrideki gibi 3 bilgisayarı Edge, Fog ve Cloud katmanlarına ayırarak gerçek bir Yazılım Tanımlı IoT Testbed kurduk."* Masadaki 3 bilgisayarı işaret edin. |
| **01:30 – 03:00** | **Teknikler, Sinyaller, Veriler** | GNSS 4 uydu mantığı, 1575.42 MHz vs Wi-Fi 2.4/5 GHz vs NB-IoT/LoRa, NMEA `$GPGGA` + JSON vs CBOR, neden HTTP değil MQTT (2 Byte başlık, QoS 0/1). |
| **03:00 – 05:30** | **CANLI DEMO** | 1. PC-1'de Enter'a basın (`--show-nmea`).<br>2. İlk 4 sabit noktada PC-2'nin paketleri **Dead-band ile elediğini (`DROPPED`)** ve projeksiyondaki **Bant Genişliği Tasarrufu (%)** göstergesinin arttığını gösterin.<br>3. Araç hızlanınca **Fog Yerel Hız Alarmı**nı gösterin.<br>4. Araç 650 m dışına çıkınca çemberin **KIRMIZIYA** dönüp **Geofence İhlali** + **Soğuk Zincir Sıcaklık Alarmı** ürettiğini gösterin.<br>5. Sürgüyle sanal çit yarıçapını canlı büyütün. |
| **05:30 – 06:30** | **Wireshark & Benchmark** | PC-2'de Wireshark `mqtt` paketlerini (`PUBLISH`, `PUBACK`) ve QoS 0 vs QoS 1 deney sonuç tablosunu gösterin. |
| **06:30 – 07:30** | **Güç Bütçesi & Güvenlik** | Gerçek ESP32 + SIM7080G donanımına geçildiğinde Deep Sleep ile 10.3 → 25+ gün pil ömrü ve TLS 1.3 / mTLS güvenlik tasarımını özetleyin. |
| **07:30 – 08:00** | **Kapanış & Sorular** | *"Sorularınızı alabiliriz."* |

---

## 4. Aksilik Olursa B Planı (Acil Durum Kurtarma)

* **Durum 1: Okul ortamında Wi-Fi paraziti yüzünden PC-1/PC-3, PC-2'ye bağlanamıyor veya Firewall engelliyor.**
  * *Çözüm:* 10 saniyede tek bilgisayarda `.\scripts\start_local_demo.ps1` çalıştırarak tüm 3 katmanı localhost üzerinde canlı gösterebilirsiniz (mimari ve kod birebir aynıdır).
* **Durum 2: Sınıfta hiç internet yok ve OpenStreetMap harita karoları yüklenmiyor.**
  * *Çözüm:* PC-3'ü dersten önce internete bağlıyken `http://127.0.0.1:8000` sayfasında 1 kez açıp haritayı gezerseniz tarayıcı önbelleği (cache) karoları saklar. Ayrıca internet olmasa bile Leaflet çizgileri, yeşil/kırmızı geofence çemberi, canlı hareketli araç ikonu ve tüm telemetri/alarm kartları sorunsuz çalışır.
* **Durum 3: Hoca "Test yaptınız mı, kanıtınız nerede?" derse.**
  * *Çözüm:* Terminalde anında şu iki komutu koşturun:
    ```powershell
    python -m unittest discover -s tests -v
    python scripts/run_benchmark.py
    ```
    9 otomatik testin `OK` geçtiğini ve QoS 0 vs QoS 1 tablosunun canlı üretildiğini gözünün önünde görecektir!
