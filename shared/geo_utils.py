"""
Coğrafi Hesaplama (Haversine, Geofencing) ve NMEA-0183 Yardımcı Modülü
======================================================================
- Haversine formülü: Küresel yüzey üzerinde iki enlem/boylam arası metre cinsinden mesafe.
- Point-in-Polygon (Ray Casting): Poligon tabanlı sanal çit (geofence) kontrolü.
- NMEA-0183 ($GPGGA / $GPRMC): Gerçek GNSS alıcılarının ürettiği seri port cümle formatı.
"""

from datetime import datetime, timezone
import math
from typing import Iterable, Tuple

EARTH_RADIUS_M = 6_371_000.0  # Ortalama Dünya yarıçapı (metre)


def haversine_distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """İki WGS-84 koordinatı arasındaki büyük daire mesafesini metre cinsinden döndürür."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return EARTH_RADIUS_M * c


def is_inside_circle_geofence(
    lat: float, lon: float, center_lat: float, center_lon: float, radius_m: float
) -> Tuple[bool, float]:
    """Dairesel sanal çit kontrolü. (icinde_mi, merkeze_mesafe_m) döndürür."""
    dist = haversine_distance_m(lat, lon, center_lat, center_lon)
    return dist <= radius_m, round(dist, 2)


def is_inside_polygon(lat: float, lon: float, polygon: Iterable[Tuple[float, float]]) -> bool:
    """Ray-Casting algoritması ile noktanın çokgen (poligon) içinde olup olmadığını kontrol eder."""
    pts = list(polygon)
    n = len(pts)
    if n < 3:
        return False

    inside = False
    j = n - 1
    for i in range(n):
        yi, xi = pts[i]
        yj, xj = pts[j]
        intersects = ((yi > lat) != (yj > lat)) and (
            lon < (xj - xi) * (lat - yi) / ((yj - yi) + 1e-12) + xi
        )
        if intersects:
            inside = not inside
        j = i
    return inside


def _to_nmea_deg_min(value: float, is_lat: bool) -> Tuple[str, str]:
    """Ondalık dereceyi NMEA DDMM.MMMM / DDDMM.MMMM formatına çevirir."""
    abs_val = abs(value)
    deg = int(abs_val)
    minutes = (abs_val - deg) * 60.0
    if is_lat:
        hemi = "N" if value >= 0 else "S"
        formatted = f"{deg:02d}{minutes:07.4f}"
    else:
        hemi = "E" if value >= 0 else "W"
        formatted = f"{deg:03d}{minutes:07.4f}"
    return formatted, hemi


def _nmea_checksum(sentence_body: str) -> str:
    """NMEA-0183 XOR kontrol toplamı (checksum) hesaplar."""
    cs = 0
    for ch in sentence_body:
        cs ^= ord(ch)
    return f"{cs:02X}"


def format_gpgga(lat: float, lon: float, alt_m: float = 35.0, satellites: int = 9, hdop: float = 0.9) -> str:
    """Gerçek bir GPS modülünün ürettiği NMEA-0183 $GPGGA cümlesini üretir."""
    utc_time = datetime.now(timezone.utc).strftime("%H%M%S.00")
    lat_str, lat_h = _to_nmea_deg_min(lat, is_lat=True)
    lon_str, lon_h = _to_nmea_deg_min(lon, is_lat=False)
    body = f"GPGGA,{utc_time},{lat_str},{lat_h},{lon_str},{lon_h},1,{satellites:02d},{hdop:.1f},{alt_m:.1f},M,38.0,M,,"
    return f"${body}*{_nmea_checksum(body)}"
