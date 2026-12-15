# Sunum Slayt Taslağı ve Jüri Soru-Cevap Hazırlığı

## Önerilen Slayt Akışı (12 Slayt)

1. **Kapak:** IoT Tabanlı Dağıtık Konum Tespiti, Sis Bilişim (Fog/Edge) ve Geofencing Testbed Sistemi.
2. **Problem ve Motivasyon:** Soğuk zincir / lojistik varlık takibinde konum, bant genişliği, gecikme ve kopma sorunları.
3. **Neden 3-PC Yazılım Tanımlı Testbed?** Saha öncesi doğrulama, fiziksel ağ trafiği, gerçek TCP/MQTT paketleri.
4. **Sistem Mimarisi (3 Katman):** PC-1 (Edge) → PC-2 (AP Modu + Fog/Gateway) → PC-3 (Cloud + Leaflet Dashboard).
5. **Kullanılan Teknikler:** GNSS Multilaterasyon (ToF), Haversine & Ray-Casting Geofencing, Dead-band Seyreltme, Store-and-Forward.
6. **Kullanılan Sinyaller:** GNSS 1575.42 MHz (L1), Wi-Fi 2.4/5 GHz (AP Modu), NB-IoT/LoRaWAN alternatifleri, TCP/MQTT 1883.
7. **Kullanılan Veriler:** Ham NMEA-0183 (`$GPGGA`), JSON telemetri şeması, JSON vs CBOR vs Protobuf analizi.
8. **Neden MQTT? (Protokol Karşılaştırması):** MQTT vs HTTP REST vs CoAP vs AMQP tablosu ve QoS 0 vs QoS 1 farkı.
9. **Alternatif Konumlandırma Teknolojileri:** GNSS vs Wi-Fi RSSI vs BLE vs UWB karşılaştırma matrisi.
10. **Güç Bütçesi ve Güvenlik:** 2500 mAh pil ile Deep Sleep + hareket tabanlı uyku hesabı (10.3 → 25+ gün) ve TLS 1.3 / mTLS.
11. **Canlı Demo & Wireshark Analizi:** 3 bilgisayar üzerinden gerçek zamanlı harita, Fog bant genişliği tasarrufu ve alarm gösterimi.
12. **Sonuç ve Gelecek Çalışmalar:** ESP32 + SIM7080G saha prototipine geçiş, InfluxDB/PostGIS ölçekleme, kapalı alan Wi-Fi RSSI hibrit geçişi.

---

## Olası Hoca / Jüri Soruları ve Kısa Net Cevaplar

* **Soru 1: Neden HTTP REST değil de MQTT seçtiniz?**
  * *Cevap:* HTTP her paket için yüzlerce baytlık başlık ve istek-yanıt yükü taşır. MQTT minimum 2 baytlık ikili başlığa, dahili Publish/Subscribe yapısına ve QoS 0/1 teslimat garantisine sahiptir; IoT cihazlarında hem bant genişliği hem pil ömrü açısından çok daha verimlidir.
* **Soru 2: Fog (PC-2) katmanı olmasaydı ne değişirdi?**
  * *Cevap:* Araç sabit dururken bile tüm ham paketler ve ham NMEA dizeleri buluta giderdi (bant genişliği israfı). Ayrıca hız aşımı veya sıcaklık alarmı buluta gidip dönmek zorunda kalırdı. Fog katmanı ile %30–%60 bant genişliği tasarrufu ve milisaniye seviyesinde yerel alarm elde ettik.
* **Soru 3: İki koordinat arası mesafeyi neden basit Pisagor/Öklid ile hesaplamadınız?**
  * *Cevap:* Dünya küresel bir yüzeye sahiptir; enlem arttıkça boylam dereceleri arası mesafe daralır ($\cos\phi$ etkisi). Haversine formülü küre yüzeyi üzerindeki gerçek büyük daire mesafesini yüksek doğrulukla verir.
* **Soru 4: Kapalı alanda (tünel/depo) GPS çekmezse sistem ne yapar?**
  * *Cevap:* Kısa kesintilerde PC-1 üzerindeki Store-and-Forward offline tamponu veri kaybını önler. Kalıcı kapalı alan takibi gerektiğinde ise mimari aynı MQTT/Fog/Cloud hattını koruyarak algılama katmanında Wi-Fi RSSI Trilaterasyon veya BLE/UWB'ye geçebilir.
* **Soru 5: QoS 2 neden kullanmadınız?**
  * *Cevap:* QoS 2, her paket için 4 adımlı el sıkışma (`PUBLISH → PUBREC → PUBREL → PUBCOMP`) gerektirir. Saniyede bir gelen konum verisinde bir paketin nadiren iki kez gelmesi kritik değildir; bu yüzden güvenilirlik ve hız dengesi en iyi olan QoS 1 (ve karşılaştırma için QoS 0) tercih edilmiştir.
