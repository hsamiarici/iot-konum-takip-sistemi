# IoT Tabanlı Konum Tespiti ve Takip Sistemleri: Kapsamlı Teknik Rapor ve Mimari Tasarım

**Proje Konusu:** Dağıtık IoT Testbed Üzerinde Gerçek Zamanlı Konum Tespiti, Sis Bilişim (Fog/Edge Computing) ve Coğrafi Çit (Geofencing) Mimarisi  
**Senaryo Bağlamı:** Akıllı Lojistik ve Soğuk Zincir Varlık Takip Sistemi  
**Test Platformu:** 3 Fiziksel Düğümlü Yazılım Tanımlı IoT Testbed (Edge → Fog/Gateway → Cloud)

---

## 1. Giriş, Problem Tanımı ve Sistem Yaklaşımı

### 1.1. Problem Tanımı
Lojistik, soğuk zincir (aşı, ilaç, hassas gıda) ve filo yönetiminde hareketli varlıkların yalnızca anlık koordinatlarının izlenmesi yeterli değildir. Gerçek saha koşullarında şu dört mühendislik problemi eşzamanlı çözülmelidir:
1. **Kesintisiz Konum ve Durum İzleme:** Konum (enlem, boylam, irtifa, hız) ile çevresel sensör verilerinin (sıcaklık, ivme/darbe, batarya) senkronize toplanması.
2. **Bant Genişliği ve Enerji Verimliliği:** Araç park halindeyken veya sinyal değişmezken buluta sürekli ham veri göndermek hem mobil veri maliyetini hem de uç cihaz pil tüketimini hızla artırır.
3. **Düşük Gecikmeli Kritik Alarm Üretimi:** Hız aşımı, ani darbe/kaza veya soğuk zincir sıcaklık ihlali gibi acil durumların bulut gecikmesine takılmadan yerel ağ geçidi (Fog) seviyesinde anında tespit edilmesi.
4. **Bağlantı Kopmalarına Dayanıklılık:** Tünel, kırsal alan veya sinyal gölgelerinde veri kaybı yaşanmaması için yerel tamponlama (Store-and-Forward) mekanizması.

### 1.2. Neden 3 Bilgisayarlı Dağıtık Testbed? (Metodoloji)
Endüstriyel IoT sistemleri sahaya (PCB/donanım üretimine) çıkmadan önce **Yazılım Tanımlı Test Platformları (Software-Defined IoT Testbeds)** üzerinde doğrulanır. Bu projede dış donanım satın almak yerine 3 fiziksel bilgisayar kullanılarak gerçek ağ katmanları ayrıştırılmıştır:
* **Düğüm 1 (PC-1 — Edge/Algılama Katmanı):** GNSS + IMU + Sıcaklık sensörlü uç cihazı simüle eder; gerçek NMEA-0183 ve JSON telemetri paketlerini Wi-Fi üzerinden gönderir.
* **Düğüm 2 (PC-2 — Ağ & Sis Bilişim / Fog Gateway Katmanı):** Windows Mobil Etkin Nokta (AP Modu) ile izole yerel IoT alt ağı kurar, MQTT Broker çalıştırır ve Dead-band veri filtreleme ile yerel alarm üretimi yapar.
* **Düğüm 3 (PC-3 — Bulut & Uygulama Katmanı):** Zaman serisi veritabanı (SQLite), Haversine Geofencing motoru, WebSocket yayın sunucusu ve Leaflet.js canlı harita arayüzünü barındırır.

---

## 2. Hangi Teknikler Kullanılıyor?

### 2.1. Konum Tespiti Teknikleri

#### A. Açık Alan Konumlandırma: GNSS Trilaterasyon / Multilaterasyon (Seçilen Ana Teknik)
* **Nasıl Çalışır?** Küresel Navigasyon Uydu Sistemleri (GPS, GLONASS, Galileo, BeiDou) uyduları yüksek hassasiyetli atom saatleriyle zaman damgalı RF sinyalleri yayınlar. Alıcı, en az **4 uydudan** gelen sinyalin uçuş süresini (**ToF — Time of Flight**) ölçerek mesafeyi ($d_i = c \cdot \Delta t_i$) hesaplar. 4. uydu, alıcı saat sapmasını (clock bias) elimine etmek için gereklidir.
* **Çıktı:** WGS-84 elipsoidi üzerinde Enlem ($\phi$), Boylam ($\lambda$), İrtifa ($h$), Hız ($v$) ve UTC zaman damgası.
* **Doğruluk:** Standart GNSS ile $2\text{--}5\text{ m}$; RTK/D-GPS ile santimetre mertebesi.

#### B. Kapalı Alan (Indoor) Alternatif Teknikler (Karşılaştırma ve Genişletilebilirlik)
GNSS sinyalleri bina içinde zayıfladığı için kapalı alanlarda şu teknikler kullanılır:
1. **Wi-Fi RSSI Trilaterasyon:** 3 veya daha fazla sabit Access Point'ten alınan sinyal gücü ($\text{RSSI}$, dBm) Log-Distance Path Loss modeli ile mesafeye çevrilir:
   $$\text{RSSI}(d) = \text{RSSI}(d_0) - 10 \cdot n \cdot \log_{10}\left(\frac{d}{d_0}\right)$$
   Burada $n$ ortam sönümleme katsayısıdır (açık alanda $\approx 2$, kapalı ofiste $2.7\text{--}4.0$).
2. **Wi-Fi / BLE Parmak İzi (Fingerprinting):** Çevrimdışı (offline) aşamada ortamın RSSI radyo haritası çıkarılır; çevrimiçi aşamada k-NN veya makine öğrenmesi ile en yakın konum tahmin edilir ($1\text{--}3\text{ m}$ doğruluk).
3. **UWB (Ultra-Wideband) ToA/TDoA:** Çok geniş bantlı nanosaniye darbeleriyle uçuş süresi ölçülür ($10\text{--}30\text{ cm}$ hassasiyet).
4. **IMU / PDR (Dead Reckoning):** İvmeölçer + jiroskop ile GNSS kesildiğinde kısa süreli konum kestirimi yapılır.

### 2.2. Coğrafi Çit (Geofencing) Teknikleri

#### A. Dairesel Geofencing — Haversine Formülü (Projede Aktif)
Dünya küresel bir yüzey olduğu için iki koordinat arası Öklid mesafesi yerine **Haversine büyük daire mesafesi** hesaplanır:

$$a = \sin^2\left(\frac{\Delta\phi}{2}\right) + \cos(\phi_1)\cos(\phi_2)\sin^2\left(\frac{\Delta\lambda}{2}\right)$$

$$d = 2R \cdot \text{atan2}\left(\sqrt{a},\ \sqrt{1-a}\right), \quad R = 6\,371\,000\text{ m}$$

* Eğer $d > r_{\text{güvenli}}$ ise **GEOFENCE_BREACH** (Güvenli Bölge İhlali) alarmı tetiklenir.

#### B. Poligon (Çokgen) Geofencing — Ray-Casting Algoritması (Projede Hazır Modül)
Düzensiz kampüs veya şehir sınırları için noktadan sonsuza çizilen yatay ışının çokgen kenarlarını kaç kez kestiği sayılır: **Tek sayı** ise nokta çokgen içindedir, **çift sayı** ise dışındadır (`shared/geo_utils.py` içinde gerçeklenmiştir).

### 2.3. Sis Bilişim (Fog/Edge Computing) Teknikleri
1. **Mekansal Dead-band Filtreleme (Downsampling):** PC-2 üzerindeki Fog işlemci, ardışık iki konum arasındaki Haversine mesafesi $\Delta d < 5\text{ m}$ ise ve kritik alarm yoksa gereksiz tekrar paketlerini eler (`DROPPED`). Cihazın hâlâ çevrimiçi olduğunu doğrulamak için belirli aralıklarla (`HEARTBEAT = 10 sn`) tek bir doğrulama paketi geçirilir.
2. **Yerel Anomali Tespiti:** Hız aşımı ($> 70\text{ km/h}$), darbe/kaza ($> 3.5\text{ G}$), soğuk zincir sıcaklık ihlali ($> 8\,^\circ\text{C}$) ve düşük pil ($< \%20$) buluta gitmeden PC-2'de anında algılanır.
3. **Store-and-Forward (Offline Tamponlama):** PC-1 ile PC-2 arası ağ koptuğunda uç cihaz veriyi kaybetmez; yerel `offline_buffer.jsonl` dosyasına yazar ve bağlantı geri geldiğinde sırayla senkronize eder.

---

## 3. Hangi Sinyaller Kullanılıyor?

| Katman | Sinyal / Teknoloji | Frekans Bandı | Modülasyon / Protokol | Tipik Güç / Menzil | Projedeki Rolü |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Konum (RF)** | **GNSS (GPS L1 / Galileo E1)** | **1575.42 MHz** (L1), 1227.60 MHz (L2) | BPSK / BOC, CDMA | $-130\text{ dBm}$ (alıcı girişi), Küresel | Saha hedefi; Testbed'de NMEA `$GPGGA` + uydu sayısı olarak simüle edilir |
| **Yerel Ağ (RF)** | **Wi-Fi (IEEE 802.11n/ac)** | **2.4 GHz / 5 GHz** (ISM Bandı) | OFDM / QAM | $-30\text{ ile }-85\text{ dBm}$ RSSI, $30\text{--}100\text{ m}$ | **Testbed'de fiziksel olarak aktif!** PC-2 AP Modu yerel IoT ağı |
| **Saha Alternatifi 1** | **NB-IoT / LTE-M** | 700 / 800 / 900 / 1800 MHz (Lisanslı) | OFDMA / SC-FDMA | $1\text{--}10\text{ km}$ (Hücresel) | Gerçek araç/lojistik sahası için önerilen üretim haberleşmesi |
| **Saha Alternatifi 2** | **LoRaWAN** | **868 MHz** (Avrupa/TR ISM) | CSS (Chirp Spread Spectrum) | $2\text{--}15\text{ km}$, Ultra düşük güç | Kırsal / tarım / düşük frekanslı varlık takibi alternatifi |
| **İç Mekan Alternatifi** | **BLE / UWB** | 2.4 GHz (BLE) / 3.1–10.6 GHz (UWB) | GFSK / Impulse Radio | $10\text{--}50\text{ m}$ | Depo/hastane içi santimetre-metre seviyesi takip |
| **Taşıma & Uygulama** | **TCP/IP + MQTT 3.1.1** | Port **1883** (TLS ile **8883**) | İkili (Binary) Başlık (min 2 Byte) | LAN / WAN | **Testbed'de fiziksel olarak aktif!** Wireshark ile canlı yakalanır |

### MQTT Sinyalleşme ve QoS Akışı
* **QoS 0 (At-most-once / En fazla bir kez):** `Edge --[PUBLISH]--> Broker`. Onay paketi yoktur; en düşük gecikme ve en az bant genişliği, ancak ağ kopmasında paket kaybı olabilir.
* **QoS 1 (At-least-once / En az bir kez — Projede Varsayılan):** `Edge --[PUBLISH]--> Broker --[PUBACK]--> Edge`. Paket kaybını önler, küçük bir onay gecikmesi ekler.
* **QoS 2 (Exactly-once / Tam bir kez):** 4 adımlı el sıkışma (`PUBLISH → PUBREC → PUBREL → PUBCOMP`). Çok yüksek ek yük (overhead) nedeniyle yüksek frekanslı GPS telemetrisi için tercih edilmez.

---

## 4. Hangi Veriler Kullanılıyor?

### 4.1. Ham GNSS Verisi (NMEA-0183 Standardı)
Gerçek GPS modülleri (u-blox NEO-M8N, Quectel L76K vb.) seri port (UART) üzerinden ASCII tabanlı NMEA-0183 cümleleri üretir. Projemizde PC-1 her adımda geçerli XOR checksum'lı `$GPGGA` cümlesi üretir:

```text
$GPGGA,095412.00,4100.4920,N,02858.7040,E,1,10,0.9,35.0,M,38.0,M,,*6A
```
* `095412.00`: UTC Saat (09:54:12)
* `4100.4920,N`: Enlem ($41^\circ\ 00.4920'\text{ K}$)
* `02858.7040,E`: Boylam ($28^\circ\ 58.7040'\text{ D}$)
* `1`: GPS Fix kalitesi (geçerli)
* `10`: Kilitlenen uydu sayısı
* `0.9`: HDOP (Yatay hassasiyet seyreltme katsayısı — 1'in altı mükemmel)
* `35.0,M`: Deniz seviyesinden yükseklik (metre)
* `*6A`: Paket bütünlüğü için XOR kontrol toplamı

### 4.2. Yapılandırılmış Telemetri Veri Paketi (JSON Payload)
PC-1'den `iot/raw/{dev_id}/telemetry` kanalına yayınlanan veri yapısı:

```json
{
  "dev_id": "TRK-001",
  "seq": 12,
  "ts": 1765792452.128,
  "qos": 1,
  "loc": { "lat": 41.01490, "lon": 28.97420, "alt": 18.0, "speed": 61.0 },
  "sensors": { "temp": 6.4, "accel_g": 1.10, "motion": true, "bat": 93.84 },
  "radio": { "sat": 10, "rssi_dbm": -61 },
  "nmea": "$GPGGA,...",
  "note": "GEOFENCE İHLALİ! Güvenli bölge dışına çıkıldı"
}
```
> **Fog Optimizasyonu:** PC-2 (Fog), bu paketi buluta (`iot/fog/TRK-001/telemetry`) aktarırken ham `nmea` dizesini yükten çıkarır; böylece hem tekrar eden sabit paketleri eleyerek hem de paket başına bayt boyutunu küçülterek çift yönlü bant genişliği tasarrufu sağlar.

### 4.3. Veri Formatı Alternatifleri (JSON vs CBOR vs Protobuf)
* **JSON (Seçilen):** İnsan tarafından okunabilir, Wireshark ve web arayüzünde doğrudan hata ayıklanabilir, akademik sunumda şeffaftır (~260–340 Byte).
* **CBOR (RFC 8949):** JSON'un ikili (binary) karşılığıdır; şema gerektirmeden %30–45 boyut tasarrufu sağlar. NB-IoT / LoRaWAN sahasında tercih edilir.
* **Protocol Buffers (Protobuf):** En yüksek sıkıştırma (%50–65), ancak hem cihaz hem sunucu tarafında `.proto` şema derlemesi gerektirir.

### 4.4. Zaman Serisi Veritabanı Şeması (PC-3 SQLite)
* `telemetry` tablosu: `id, dev_id, seq, ts, lat, lon, alt, speed, temp, accel_g, bat, sat, rssi_dbm, inside_geofence, geofence_dist_m, e2e_latency_ms, fog_decision, note`
* `alerts` tablosu: `id, source (FOG_GATEWAY / CLOUD_GEOFENCE), dev_id, type, severity, message, ts`

---

## 5. Neden, Nasıl, Niçin? — Alternatifler ve Karar Matrisleri

### 5.1. Haberleşme Protokolü: Neden MQTT?

| Kriter | **MQTT (Seçilen)** | HTTP REST | CoAP | AMQP |
| :--- | :--- | :--- | :--- | :--- |
| **Taşıma Katmanı** | TCP | TCP | UDP | TCP |
| **Mimari Model** | Publish / Subscribe | Request / Response | Request / Response | Pub/Sub + Queue |
| **Min. Başlık Boyutu** | **2 Byte** | ~200–800 Byte (Header) | 4 Byte | 8 Byte |
| **QoS Desteği** | 0, 1, 2 (Dahili) | Yok (Uygulama katmanı) | Confirmable / Non-conf. | Var |
| **Bant Genişliği / Pil** | Çok verimli | Zayıf (sürekli TCP/Header) | Çok verimli | Orta-Ağır |
| **Seçim / Eleme Gerekçesi** | **Düşük ek yük, anlık Pub/Sub ve QoS 0/1 deneyleri için ideal.** | Her konum paketinde büyük HTTP başlığı ve bağlantı maliyeti yaratır. | UDP tabanlı olduğundan NAT/Firewall geçişi ve güvenilir akış yönetimi daha karmaşıktır. | Kurumsal mesaj kuyrukları için tasarlanmıştır; kısıtlı IoT düğümleri için ağırdır. |

### 5.2. Konumlandırma Teknolojisi: Neden GNSS (+ Testbed Simülasyonu)?

| Teknoloji | Kapsama | Doğruluk | Güç Tüketimi | Altyapı Maliyeti | Ne Zaman Tercih Edilir? |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **GNSS (GPS/Galileo)** | Küresel (Açık Alan) | $2\text{--}5\text{ m}$ | Orta-Yüksek (Uyku modu şart) | Sıfır (Uydular ücretsiz) | **Araç, lojistik, açık alan varlık takibi (Bu proje)** |
| **Wi-Fi RSSI** | Bina İçi | $2\text{--}5\text{ m}$ | Orta | Düşük (Mevcut AP'ler) | Kampüs / ofis / AVM içi konumlandırma |
| **BLE Beacon** | Bina İçi | $1\text{--}3\text{ m}$ | Çok Düşük | Düşük-Orta | Hastane, müze, depo içi yakınlık takibi |
| **UWB** | Bina İçi | $10\text{--}30\text{ cm}$ | Orta | Yüksek | Fabrika içi otonom robot / hassas ekipman takibi |
| **Hücresel (Cell-ID)** | Geniş | $100\text{--}1000\text{ m}$ | Düşük | Operatör | GNSS yoksa kaba konum yedeklemesi (A-GPS) |

### 5.3. Mimari Tercih: Neden Saf Bulut Yerine Edge → Fog → Cloud?
* **Saf Bulut (Edge → Cloud):** Tüm ham veri doğrudan buluta akar. Araç sabitken bile gereksiz trafik oluşur, bulut bağlantısı koptuğunda yerel alarm üretilemez.
* **Katmanlı Fog Mimarisi (Seçilen):**
  * **Bant genişliği tasarrufu:** Dead-band filtreleme + NMEA ayıklama ile buluta giden trafik **%25–%60** oranında azaltılır (canlı panelde anlık ölçülür).
  * **Düşük gecikme:** Hız aşımı ve sıcaklık alarmları bulut turu (RTT) beklemeden PC-2'de milisaniyeler içinde üretilir.
  * **İzolasyon ve güvenlik:** Uç cihazlar doğrudan internete/buluta açık değildir; yalnızca yerel AP alt ağı üzerinden ağ geçidiyle konuşur.

### 5.4. Harita ve Veritabanı Tercihi
* **Harita (Leaflet.js + OpenStreetMap vs Google Maps):** Google Maps API kredi kartı ve kota kısıtı gerektirir; Leaflet.js + OSM tamamen açık kaynak, hafif ve ücretsizdir.
* **Veritabanı (SQLite vs InfluxDB / PostgreSQL+PostGIS):** Ders testbed'inde kurulumsuz taşınabilirlik için SQLite seçilmiştir; yüksek ölçekli (10.000+ araç) üretim ortamına geçişte zaman serisi sıkıştırması için **InfluxDB / TimescaleDB** ve coğrafi indeksleme için **PostGIS** önerilir.

---

## 6. Güç Tüketimi ve Pil Ömrü Matematiksel Analizi (Saha Prototipi Karşılığı)

Bu tasarım gerçek bir gömülü donanıma (**ESP32-WROOM-32 + Quectel L76K GNSS + SIM7080G NB-IoT + MPU6050**) taşındığında güç bütçesi şu şekilde hesaplanır:

$$I_{\text{ort}} = \frac{(T_{\text{aktif}} \times I_{\text{aktif}}) + (T_{\text{uyku}} \times I_{\text{uyku}})}{T_{\text{periyot}}}$$

* **Aktif Gönderim Modu** (GNSS fix + NB-IoT MQTT Publish): $I_{\text{aktif}} \approx 120\text{ mA}$, $T_{\text{aktif}} = 5\text{ sn}$
* **Derin Uyku Modu** (ESP32 Deep Sleep + MPU6050 kesme bekleme): $I_{\text{uyku}} \approx 0.05\text{ mA}$, $T_{\text{uyku}} = 55\text{ sn}$
* **1 Dakikalık Döngüde Ortalama Akım:**
  $$I_{\text{ort}} = \frac{(5 \times 120) + (55 \times 0.05)}{60} \approx 10.04\text{ mA}$$
* **2500 mAh Li-Po Pil ile Sürekli Çalışma Ömrü:**
  $$T_{\text{pil}} = \frac{2500\text{ mAh}}{10.04\text{ mA}} \approx 249\text{ saat} \approx \mathbf{10.3\text{ gün}}$$
* **Dead-band + Hareket Tabanlı Uyku Etkisi:** Araç günün %60'ında park halindeyken uyku modunda kaldığında ortalama akım $\approx 4.1\text{ mA}$'e düşer ve pil ömrü **25+ güne** çıkar.

---

## 7. Güvenlik Mimarisi ve Risk Analizi

| Tehdit / Risk | Testbed Önlemi | Üretim (Saha) Ortamı Çözümü |
| :--- | :--- | :--- |
| **Ağ Dinleme (Eavesdropping / MITM)** | İzole WPA2/WPA3 yerel AP alt ağı | **MQTT over TLS 1.3 (Port 8883)** ile uçtan uca şifreleme |
| **Sahte Cihaz (Spoofing)** | Cihaz kimliği (`dev_id`) ve topic ayrımı | Karşılıklı TLS (**mTLS / X.509 Cihaz Sertifikaları**) ve ACL kuralları |
| **Veri Bütünlüğü Bozulması** | NMEA XOR Checksum + JSON doğrulama | HMAC-SHA256 imza veya TLS kayıt bütünlüğü |
| **Bağlantı Kesintisi / DoS** | Offline Store-and-Forward tamponu + Dead-band hız sınırlama | Broker tarafında istemci başına hız limiti (Rate Limiting) |
| **Yazılım Güvenlik Açıkları** | Modüler Python mimarisi | Dijital imzalı **FOTA (Firmware Over-The-Air)** güncelleme |

---

## 8. Ölçülebilir Deneyler ve Gerçek Benchmark Sonuçları

`scripts/run_benchmark.py` aracı ile 24 noktalı test rotası üzerinde **QoS 0** ve **QoS 1** modları uçtan uca çalıştırılarak aşağıdaki gerçek ölçümler elde edilmiştir:

| Metrik | MQTT QoS 0 (At-most-once) | MQTT QoS 1 (At-least-once) |
| :--- | :---: | :---: |
| Ham Paket Sayısı | 24 | 24 |
| Buluta İletilen Paket | 19 | 19 |
| Fog Dead-band Elenen Paket | 5 (%20.83) | 5 (%20.83) |
| Ham Veri Hacmi (Byte) | 8931 B | 8932 B |
| Filtrelenmiş Veri Hacmi (Byte) | 7103 B | 7101 B |
| **Bant Genişliği Tasarrufu** | **%20.47** | **%20.50** |
| Ort. Publish Gecikmesi (ms) | **0.275 ms** | **0.544 ms** |
| Ort. Uçtan Uca Gecikme (ms) | 3.291 ms | 3.388 ms |
| Üretilen Toplam Alarm | 6 | 6 |

**Deney Yorumu:**
* **QoS 1**, her `PUBLISH` sonrası `PUBACK` onayı beklediği için yayın gecikmesi QoS 0'a kıyasla yaklaşık **2 katına** (`0.275 ms` → `0.544 ms`) çıkmış, ancak paket kaybı riski sıfırlanmış ve uçtan uca toplam gecikmeye etkisi yalnızca **~0.1 ms** olmuştur.
* **Fog Dead-band + NMEA ayıklama**, kısa 24 noktalı rotada bile **%20.5 bant genişliği tasarrufu** sağlamış; uzun süreli park senaryolarında bu tasarruf **%60–%80** bandına ulaşmaktadır.
* **Doğrulama Testleri:** `tests/test_system.py` altındaki 9 birim ve uçtan uca entegrasyon testi (Haversine, Ray-Casting, NMEA Checksum, MQTT Wildcard, Dead-band, Yerel Alarm ve tam 3-düğüm akışı) `OK` sonucuyla başarıyla geçmiştir.
