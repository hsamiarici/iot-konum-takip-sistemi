# IoT Konum Tespiti ve Takip Sistemleri — Kapsamlı Konu Anlatımı ve Sınav/Jüri Çalışma Rehberi

Bu doküman, projemizin arkasındaki **tüm mühendislik kavramlarını ezberlemeden, mantığıyla anlamanız** için hazırlanmıştır. Hoca sunumda *"Bunu neden böyle yaptınız? Nasıl çalışıyor? Alternatifi neydi?"* diye sorduğunda her birinin cevabını burada bulacaksınız.

---

## BÖLÜM 1: Konum Tespiti (Localization) Nasıl Çalışır?

### 1.1. GNSS (GPS, GLONASS, Galileo, BeiDou) — Açık Alanın Kralı
Genelde herkes "GPS" der ama doğru mühendislik terimi **GNSS (Global Navigation Satellite System)**'dir:
* **GPS:** ABD sistemi (en bilineni)
* **GLONASS:** Rusya sistemi
* **Galileo:** Avrupa Birliği sistemi
* **BeiDou:** Çin sistemi

Modern bir alıcı (ör. u-blox NEO-M8N) aynı anda birden fazla uydu sistemini dinleyerek hem daha hızlı kilitlenir (**TTFF — Time To First Fix**) hem de binalar arasında doğruluk kazanır.

#### Peki uydu konumumuzu NASIL bulur? (ToF ve Multilaterasyon)
1. Dünya'nın yaklaşık 20.200 km yukarısında dönen uydularda çok hassas **atom saatleri** vardır.
2. Her uydu sürekli olarak şunu yayınlar: *"Ben şu an uzayda $(X, Y, Z)$ noktasındayım ve saatim tam $t_{\text{gönderim}}$."*
3. Bizim alıcımız bu sinyali $t_{\text{alım}}$ anında yakalar. Sinyal ışık hızıyla ($c \approx 3 \times 10^8\text{ m/s}$) geldiği için uyduya olan mesafe:
   $$d = c \cdot (t_{\text{alım}} - t_{\text{gönderim}})$$
4. **Hoca sorarsa: "Neden 3 değil de en az 4 uydu gerekiyor?"**
   * *Cevap:* 3 boyutlu uzayda $(x, y, z)$ bulmak için matematiksel olarak 3 kürenin kesişimi (3 denklem) yeterlidir. **ANCAK** uydularda atom saati varken bizim küçük ucuz cihazımızda kuvars saat vardır ve mikrosaniye düzeyinde saat sapması ($\Delta t_{\text{bias}}$) oluşur. $1\ \mu\text{s}$'lik saat hatası $300\text{ metre}$ konum hatası demektir! Bu 4. bilinmeyeni ($\Delta t_{\text{bias}}$) çözmek için **4. uydu** şarttır.

#### HDOP ve Multipath Nedir?
* **HDOP (Horizontal Dilution of Precision):** Uydular gökyüzünde birbirine çok yakınsa kesişim açısı daralır ve hata büyür (HDOP yüksek). Uydular gökyüzüne geniş dağılmışsa HDOP $< 1.0$ olur ve konum çok keskindir.
* **Multipath (Çoklu Yol Hatası):** Uydu sinyali yüksek binalardan sekerek alıcıya dolaylı yoldan ulaşırsa uçuş süresi uzamış gibi görünür ve konum 10–30 metre sapar.

---

### 1.2. Kapalı Alanda (Indoor) GPS Neden Çalışmaz? Alternatifler Nelerdir?
GPS sinyali Dünya yüzeyine ulaştığında yaklaşık **$-130\text{ dBm}$** kadar aşırı zayıftır (20.000 km öteden gelen 50 Watt'lık bir ampul gibidir). Beton duvarlar ve çatılar bu sinyali tamamen soğurur. Bu yüzden kapalı alanlarda şu alternatif teknikler kullanılır:

1. **Wi-Fi RSSI Trilaterasyon:**
   * Ortamdaki en az 3 sabit Wi-Fi Access Point'ten gelen sinyal şiddeti (**RSSI — Received Signal Strength Indicator**, dBm cinsinden; örn. `-45 dBm` çok yakın, `-85 dBm` çok uzak) ölçülür.
   * **Log-Distance Path Loss** modeliyle sinyal gücü mesafeye çevrilir ve 3 dairenin kesişiminden konum bulunur.
   * *Zayıf yönü:* İnsan vücudu, duvar ve mobilyalar sinyali dalgalandırır; doğruluk 2–5 metre civarındadır.
2. **Wi-Fi / BLE Parmak İzi (Fingerprinting):**
   * Önce binanın her köşesinde RSSI ölçülüp bir harita (veritabanı) çıkarılır. Sonra cihazın o an ölçtüğü RSSI vektörü makine öğrenmesi (k-NN) ile haritadaki en yakın noktayla eşleştirilir.
3. **BLE (Bluetooth Low Energy) Beacon:**
   * AVM, hastane ve müzelerde pilleri yıllarca giden küçük vericilerdir. Çok düşük enerji harcar (1–3 m doğruluk).
4. **UWB (Ultra-Wideband):**
   * 3.1–10.6 GHz arası çok geniş bantta nanosaniyelik darbeler yollar. Sinyal şiddetine değil **uçuş süresine (ToA/TDoA)** baktığı için **10–30 cm** gibi inanılmaz hassasiyet verir (Apple AirTag, fabrika robotları). Maliyeti yüksektir.
5. **Dead Reckoning (IMU / İvmeölçer + Jiroskop):**
   * Tünel gibi GNSS'in koptuğu yerlerde *"son bilinen konum + hız × yön"* hesabıyla geçici konum kestirimi yapar. Zamanla hata birikir (drift).

---

## BÖLÜM 2: Sinyaller ve Frekanslar — Neden Hepsi Farklı?

Fizikte temel bir kural vardır (**Friis İletim Denklemi**):
* **Frekans DÜŞTÜKÇE (dalga boyu büyüdükçe):** Sinyal daha uzağa gider, duvarlardan daha iyi geçer, ama veri hızı (bant genişliği) düşer. *(Örn: LoRaWAN 868 MHz — 10 km gider ama saniyede sadece birkaç kilobit taşır).*
* **Frekans YÜKSELDİKÇE (dalga boyu küçüldükçe):** Çok yüksek veri hızı taşır ama menzili kısalır ve engellere çabuk takılır. *(Örn: Wi-Fi 5 GHz, UWB 6.5 GHz).*

| Teknoloji | Frekans | Menzil | Veri Hızı | Güç Tüketimi | Kullanım Yeri |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **GNSS (GPS L1)** | 1575.42 MHz | Küresel (Tek yönlü alım) | 50 bps (navigasyon mesajı) | Orta-Yüksek | Açık alan konum bulma |
| **Wi-Fi (802.11)** | 2.4 GHz / 5 GHz | 30–100 m | 50–1000 Mbps | Yüksek | **Bizim 3-PC Testbed'imiz** (AP Modu yerel ağ) |
| **NB-IoT / LTE-M** | 700–2100 MHz | 1–10 km | 20 kbps – 1 Mbps | Çok Düşük | Gerçek sahada araç/lojistik takibi |
| **LoRaWAN** | 868 MHz (TR/AB) | 2–15 km | 0.3–50 kbps | Ultra Düşük | Kırsal alan, tarım, konteyner takibi |
| **BLE** | 2.4 GHz | 10–50 m | 1–2 Mbps | Ultra Düşük | İç mekan beacon, giyilebilir cihazlar |

---

## BÖLÜM 3: Veri Katmanı — Cihaz Ne Üretir, Ne Gönderir?

### 3.1. NMEA-0183 Nedir? (`$GPGGA`)
GPS modülleri ham konum verisini standart bir metin protokolüyle (NMEA-0183) gönderir. Projemizde PC-1'de `--show-nmea` ile bunu canlı gösteriyoruz:
```text
$GPGGA,095412.00,4100.4920,N,02858.7040,E,1,10,0.9,35.0,M,38.0,M,,*6A
```
* `$GP`: GPS sistemi (`$GN` olursa çoklu GNSS)
* `GGA`: Global Positioning System Fix Data (Konum, uydu sayısı, irtifa)
* `4100.4920,N`: 41 derece 00.4920 dakika Kuzey (ondalık dereceye çevrilirken: $41 + 0.4920/60 = 41.0082^\circ$)
* `*6A`: `$` ile `*` arasındaki tüm karakterlerin **XOR** toplamıdır. Seri hatta tek bir bit bozulursa alıcı bunu anında yakalayıp bozuk paketi reddeder.

### 3.2. Neden JSON Gönderiyoruz? Alternatifleri Ne?
* **JSON (Bizim seçimimiz):** Metin tabanlıdır, her dilde kolayca ayrıştırılır, Wireshark ve sunum ekranında okunabilirliği mükemmeldir.
* **CBOR (Concise Binary Object Representation):** JSON'un ikili (binary) hâlidir. Aynı veriyi %30–45 daha küçük boyutta taşır; gerçek NB-IoT/LoRa sahasında kota tasarrufu için kullanılır.
* **Protobuf (Protocol Buffers):** Google'ın ikili şema formatıdır; en küçük boyutu verir ama cihaz ve sunucuda derlenmiş şema dosyası gerektirir.

---

## BÖLÜM 4: MQTT Protokolü — Neden IoT'nin Kalbi?

### 4.1. HTTP REST vs MQTT Farkı
* **HTTP (İstek-Yanıt / Request-Response):** Cihaz her konum göndermek istediğinde sunucuya koca bir mektup yazar (`POST /api/loc HTTP/1.1`, `Host:`, `User-Agent:`, `Content-Type:`... sadece başlık 200–500 Byte tutar!). Ayrıca sunucu cihaza kendiliğinden anında veri itemez.
* **MQTT (Yayınla-Abone Ol / Publish-Subscribe):**
  * Ortada bir **Broker** (PC-2) vardır.
  * **Publisher** (PC-1) veriyi bir **Topic**'e (`iot/raw/TRK-001/telemetry`) bırakır, kimin dinlediğini bilmek zorunda değildir (**gevşek bağlılık / decoupling**).
  * **Subscriber** (PC-2 Fog ve PC-3 Cloud) ilgilendiği kanallara abone olur.
  * Sabit başlığı yalnızca **2 Byte**'tır! Çok az veri ve pil harcar.

### 4.2. Topic Hiyerarşisi ve Wildcard'lar (`+` ve `#`)
Bizim projemizde kullandığımız topic yapısı:
* `iot/raw/TRK-001/telemetry` → PC-1'den gelen ham veri
* `iot/raw/+/telemetry` → `+` tek bir seviyeyi temsil eder; Fog işlemci bu sayede ister 1 ister 500 araç olsun hepsini tek abonelikle dinler!
* `iot/fog/TRK-001/telemetry` → Fog'dan süzülüp buluta giden temiz veri
* `iot/alerts` → Hem Fog hem Cloud alarmları
* `iot/fog/stats` → Canlı bant genişliği tasarruf metrikleri
* `#` ise altındaki **tüm** seviyeleri kapsar (örn. `iot/#`).

### 4.3. QoS (Quality of Service) Seviyeleri
* **QoS 0 (At-most-once — "Gönder ve Unut"):** En hızlısı, onay paketi (`PUBACK`) yok. Ağ koparsa paket kaybolabilir.
* **QoS 1 (At-least-once — "En az bir kez"):** Broker paketi alınca `PUBACK` döner. Dönmezse cihaz tekrar yollar. **Projemizde varsayılan olarak QoS 1 kullanıyoruz** çünkü hem güvenilir hem de düşük gecikmelidir.
* **QoS 2 (Exactly-once — "Tam bir kez"):** 4 adımlı el sıkışma (`PUBLISH → PUBREC → PUBREL → PUBCOMP`). Bankacılık/fatura gibi kritik yerlerde kullanılır; saniyede bir gelen GPS verisi için aşırı yavaştır.

---

## BÖLÜM 5: Edge → Fog → Cloud Mimarisi Neden Önemli?

* **Edge (Uç — PC-1):** Verinin doğduğu yerdir. Sensörü okur, ağ koparsa yerel diske tamponlar (**Store-and-Forward**).
* **Fog / Gateway (Sis — PC-2):** Uç ile Bulut arasındaki yerel akıldır.
  1. **Dead-band Mekansal Filtreleme:** Araç 5 metreden az kıpırdadıysa (park/trafik ışığı) aynı koordinatı buluta tekrar tekrar yollayıp ağı şişirmez (`DROPPED`). Sadece 10 saniyede bir *"cihaz hâlâ hayatta"* demek için 1 paket (**Heartbeat**) geçirir.
  2. **Yük Küçültme:** Buluta giderken ham NMEA metnini ayıklar.
  3. **Düşük Gecikmeli Yerel Alarm:** Hız aşımı (> 70 km/h) veya sıcaklık ihlali (> 8 °C) bulut turunu beklemeden PC-2'de milisaniyede yakalanır.
* **Cloud (Bulut — PC-3):** Büyük resmi görür. Tüm verileri zaman serisi veritabanında (SQLite) saklar, harita sınırlarını (**Geofencing**) denetler ve operatöre canlı dashboard sunar.

---

## BÖLÜM 6: Geofencing Matematiği — Neden Haversine?

Haritada iki nokta arası mesafeyi $\sqrt{(x_2-x_1)^2 + (y_2-y_1)^2}$ (Pisagor) ile hesaplarsanız **yanlış** olur! Çünkü Dünya düz değil küredir: Ekvator'da 1 derece boylam ~111 km iken İstanbul enleminde ($41^\circ$) $\cos(41^\circ) \times 111 \approx 84\text{ km}$'dir.

Bu yüzden **Haversine formülü** kullanılır: Küre yüzeyi üzerindeki en kısa yay uzunluğunu (büyük daire mesafesi) metre hassasiyetinde verir.

Eğer güvenli bölge daire değil de düzensiz bir kampüs/şehir sınırı (poligon) ise **Ray-Casting (Işın Atma)** algoritması kullanılır: Noktadan sağa doğru sonsuza bir çizgi çizilir; poligon kenarlarını **tek sayıda** kesiyorsa nokta içeride, **çift sayıda** kesiyorsa dışarıdadır.

---

## BÖLÜM 7: Hocanın Sorabileceği 15 Kritik "Neden / Nasıl / Niçin?" Sorusu

1. **S: Neden gerçek ESP32/GPS yerine 3 bilgisayar kullandınız?**
   * **C:** Donanım maliyeti ve kapalı sınıf ortamında GPS uydu sinyali alamama sorununa takılmak yerine, endüstride saha öncesi doğrulamada kullanılan **Yazılım Tanımlı Dağıtık IoT Testbed** yaklaşımını uyguladık. Bu sayede gerçek Wi-Fi AP alt ağı, gerçek TCP/MQTT paket trafiği ve gerçek Fog filtreleme gecikmelerini fiziksel olarak ölçebildik.
2. **S: Sınıfta GPS çekmiyor, peki gerçek cihaz olsa nasıl test ederdiniz?**
   * **C:** Açık havada GNSS (u-blox NEO-M8N) ile, kapalı alanda ise aynı 3 bilgisayarı sabit AP yapıp Wi-Fi RSSI Trilaterasyon ile konum bulabiliriz.
3. **S: Neden 4 uydu gerekiyor?**
   * **C:** 3 boyutlu $(x, y, z)$ koordinatına ek olarak alıcının saat sapmasını ($\Delta t$) sıfırlamak için 4. denklem gerekir.
4. **S: MQTT Broker neden PC-2'de, PC-3'te değil?**
   * **C:** Sis bilişim (Fog) prensibine göre uç cihazlar (PC-1) doğrudan buluta (PC-3) değil yerel ağ geçidine (PC-2) bağlanır. Böylece ham veri yerel ağda filtrelenir ve buluta giden trafik azalır.
5. **S: Fog katmanınız ne kadar bant genişliği tasarrufu sağladı?**
   * **C:** 24 noktalı test rotamızda 5 sabit paket Dead-band ile elendi ve ham NMEA ayıklandı; toplamda **~%20–%25** anlık bant genişliği tasarrufu ölçtük. Araç uzun süre park halinde kaldığında bu oran **%60–%80**'e çıkar.
6. **S: Araç sabit dururken tüm paketleri elerseniz cihazın bozulduğunu nereden anlayacaksınız?**
   * **C:** **Heartbeat (Kalp Atışı)** mekanizmasıyla! `DEADBAND_HEARTBEAT_S = 10 sn` dolduğunda araç hiç kıpırdamasa bile 1 doğrulama paketi geçiriyoruz.
7. **S: Wi-Fi koparsa veriler kayboluyor mu?**
   * **C:** Hayır. PC-1 üzerinde **Store-and-Forward (offline_buffer.jsonl)** mekanizması var. Bağlantı koptuğunda paketleri yerel diske kaydeder, bağlantı gelince sırayla Broker'a aktarır.
8. **S: Neden HTTP değil MQTT?**
   * **C:** HTTP'nin her istekte büyük metin başlığı ve bağlantı yükü vardır. MQTT 2 baytlık başlık, Pub/Sub mimarisi ve dahili QoS 0/1 desteğiyle IoT için çok daha verimlidir.
9. **S: QoS 0 ile QoS 1 arasında ne fark ölçtünüz?**
   * **C:** QoS 1'de her `PUBLISH` sonrası `PUBACK` onayı beklendiği için gecikme biraz artar ama paket kaybı önlenir. Wireshark'ta `PUBACK` paketinin QoS 1'de görülüp QoS 0'da kaybolduğunu canlı gösterebiliyoruz.
10. **S: Neden QoS 2 kullanmadınız?**
    * **C:** 4 aşamalı el sıkışma aşırı ağ ve pil maliyeti yaratır; sürekli akan konum verisinde QoS 1 en ideal dengedir.
11. **S: Neden Google Maps değil Leaflet + OpenStreetMap?**
    * **C:** Google Maps ücretli API anahtarı ve kredi kartı gerektirir; Leaflet.js + OSM tamamen açık kaynak, hafif ve ücretsizdir.
12. **S: Gerçek sahada bu sistemi nasıl haberleştirirdiniz? Wi-Fi araçta çalışmaz!**
    * **C:** Kesinlikle! Gerçek sahada araç hareketli olduğu için Wi-Fi yerine **NB-IoT / LTE-M (SIM7080G)** hücresel IoT veya kırsal/düşük frekanslı takipte **LoRaWAN (868 MHz)** kullanırız. Üst katmandaki MQTT, Fog ve Cloud yazılımı birebir aynı kalır.
13. **S: Güvenlik açısından açıklarınız neler, üretimde nasıl kapatırsınız?**
    * **C:** Testbed'de Wireshark ile paketleri görebilmek için izole WPA2 yerel ağda şifresiz Port 1883 kullandık. Üretimde **TLS 1.3 (Port 8883)**, cihaz başına **X.509 sertifikası (mTLS)**, Broker ACL yetkileri ve imzalı **FOTA** zorunludur.
14. **S: 10.000 araç bağlansa SQLite yeter mi?**
    * **C:** Hayır, SQLite tek dosya tabanlıdır ve testbed/prototip içindir. 10.000+ araç ölçeğinde Broker tarafında **EMQX / HiveMQ Cluster**, veritabanında ise zaman serisi için **TimescaleDB / InfluxDB** ve coğrafi sorgular için **PostgreSQL + PostGIS** kullanırız.
15. **S: Neden hem Fog'da hem Cloud'da alarm var?**
    * **C:** Hız aşımı, darbe ve soğuk zincir sıcaklığı tek bir paketten yerel olarak anlaşılabilir, bu yüzden en düşük gecikme için **Fog (PC-2)** üretir. Coğrafi çit (Geofence) ise operatörün haritadan dinamik değiştirebildiği merkezi bir kural olduğu için **Cloud (PC-3)** tarafında hesaplanır.
