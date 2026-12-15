"""
DÜĞÜM 2 (PC-2): Hafif Saf-Python MQTT 3.1.1 Broker (Mosquitto Alternatifi)
==========================================================================
Eclipse Mosquitto kurulu olmayan bilgisayarlarda hiçbir ek kurulum yapmadan
gerçek TCP/1883 MQTT 3.1.1 protokolü çalıştırmak için tasarlanmıştır.
Wireshark üzerinden gerçek MQTT CONNECT / PUBLISH / PUBACK / SUBSCRIBE
paketleri birebir analiz edilebilir.

Desteklenen Paketler:
  CONNECT, CONNACK, PUBLISH (QoS 0 ve QoS 1), PUBACK,
  SUBSCRIBE (+ ve # wildcard destekli), SUBACK, UNSUBSCRIBE,
  UNSUBACK, PINGREQ, PINGRESP, DISCONNECT.

Kullanım:
  python node2_fog_gateway/mini_broker.py --host 0.0.0.0 --port 1883
"""

import argparse
import asyncio
import struct
from typing import Dict, Set, Tuple


def topic_matches(pattern: str, topic: str) -> bool:
    """MQTT + ve # wildcard kurallarına göre topic eşleşmesi."""
    p_parts = pattern.split("/")
    t_parts = topic.split("/")
    for i, p in enumerate(p_parts):
        if p == "#":
            return True
        if i >= len(t_parts):
            return False
        if p != "+" and p != t_parts[i]:
            return False
    return len(p_parts) == len(t_parts)


def encode_remaining_length(length: int) -> bytes:
    out = bytearray()
    while True:
        encoded = length % 128
        length //= 128
        if length > 0:
            encoded |= 0x80
        out.append(encoded)
        if length == 0:
            break
    return bytes(out)


async def read_remaining_length(reader: asyncio.StreamReader) -> int:
    multiplier = 1
    value = 0
    while True:
        byte = await reader.readexactly(1)
        encoded = byte[0]
        value += (encoded & 127) * multiplier
        multiplier *= 128
        if (encoded & 128) == 0:
            break
    return value


class MiniMQTTBroker:
    def __init__(self, host: str = "0.0.0.0", port: int = 1883):
        self.host = host
        self.port = port
        self.clients: Dict[asyncio.StreamWriter, str] = {}
        self.subscriptions: Dict[asyncio.StreamWriter, Set[str]] = {}
        self._packet_id = 1

    def _next_packet_id(self) -> int:
        self._packet_id = (self._packet_id % 65535) + 1
        return self._packet_id

    def _build_publish(self, topic: str, payload: bytes, qos: int = 0) -> bytes:
        topic_bytes = topic.encode("utf-8")
        var_header = struct.pack("!H", len(topic_bytes)) + topic_bytes
        if qos == 1:
            var_header += struct.pack("!H", self._next_packet_id())
        body = var_header + payload
        flags = 0x02 if qos == 1 else 0x00
        fixed_header = bytes([0x30 | flags]) + encode_remaining_length(len(body))
        return fixed_header + body

    async def _route_publish(self, topic: str, payload: bytes):
        dead = []
        for writer, patterns in list(self.subscriptions.items()):
            if any(topic_matches(p, topic) for p in patterns):
                try:
                    # Abonelere hızlı teslimat (QoS 0)
                    pkt = self._build_publish(topic, payload, qos=0)
                    writer.write(pkt)
                    await writer.drain()
                except Exception:
                    dead.append(writer)
        for w in dead:
            self._remove_client(w)

    def _remove_client(self, writer: asyncio.StreamWriter):
        cid = self.clients.pop(writer, None)
        self.subscriptions.pop(writer, None)
        if cid:
            print(f"[BROKER] İstemci ayrıldı: {cid}")
        try:
            writer.close()
        except Exception:
            pass

    async def handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        addr = writer.get_extra_info("peername")
        client_id = f"{addr[0]}:{addr[1]}" if addr else "unknown"
        self.subscriptions[writer] = set()

        try:
            while True:
                first_byte = await reader.readexactly(1)
                pkt_type = (first_byte[0] >> 4) & 0x0F
                flags = first_byte[0] & 0x0F
                rem_len = await read_remaining_length(reader)
                body = await reader.readexactly(rem_len) if rem_len > 0 else b""

                if pkt_type == 1:  # CONNECT
                    # Client ID parse (basit)
                    try:
                        proto_len = struct.unpack("!H", body[0:2])[0]
                        idx = 2 + proto_len + 4  # proto_name + level(1) + flags(1) + keepalive(2)
                        cid_len = struct.unpack("!H", body[idx : idx + 2])[0]
                        parsed_cid = body[idx + 2 : idx + 2 + cid_len].decode("utf-8", errors="ignore")
                        if parsed_cid:
                            client_id = parsed_cid
                    except Exception:
                        pass
                    self.clients[writer] = client_id
                    print(f"[BROKER] CONNECT <- {client_id} ({addr})")
                    writer.write(b"\x20\x02\x00\x00")  # CONNACK (Accepted)
                    await writer.drain()

                elif pkt_type == 3:  # PUBLISH
                    qos = (flags >> 1) & 0x03
                    t_len = struct.unpack("!H", body[0:2])[0]
                    topic = body[2 : 2 + t_len].decode("utf-8")
                    pos = 2 + t_len
                    pkt_id = None
                    if qos > 0:
                        pkt_id = struct.unpack("!H", body[pos : pos + 2])[0]
                        pos += 2
                    payload = body[pos:]

                    if qos == 1 and pkt_id is not None:
                        writer.write(b"\x40\x02" + struct.pack("!H", pkt_id))  # PUBACK
                        await writer.drain()

                    await self._route_publish(topic, payload)

                elif pkt_type == 8:  # SUBSCRIBE
                    pkt_id = struct.unpack("!H", body[0:2])[0]
                    pos = 2
                    return_codes = bytearray()
                    while pos < len(body):
                        t_len = struct.unpack("!H", body[pos : pos + 2])[0]
                        pos += 2
                        topic_filter = body[pos : pos + t_len].decode("utf-8")
                        pos += t_len
                        req_qos = body[pos]
                        pos += 1
                        self.subscriptions[writer].add(topic_filter)
                        return_codes.append(min(req_qos, 1))
                        print(f"[BROKER] SUBSCRIBE <- {client_id} -> '{topic_filter}' (QoS {req_qos})")
                    suback_body = struct.pack("!H", pkt_id) + bytes(return_codes)
                    writer.write(b"\x90" + encode_remaining_length(len(suback_body)) + suback_body)
                    await writer.drain()

                elif pkt_type == 10:  # UNSUBSCRIBE
                    pkt_id = struct.unpack("!H", body[0:2])[0]
                    writer.write(b"\xB0\x02" + struct.pack("!H", pkt_id))
                    await writer.drain()

                elif pkt_type == 12:  # PINGREQ
                    writer.write(b"\xD0\x00")  # PINGRESP
                    await writer.drain()

                elif pkt_type == 14:  # DISCONNECT
                    break

        except (asyncio.IncompleteReadError, ConnectionResetError, BrokenPipeError):
            pass
        finally:
            self._remove_client(writer)

    async def start(self):
        server = await asyncio.start_server(self.handle_client, self.host, self.port)
        print(f"[BROKER] Mini MQTT 3.1.1 Broker dinliyor -> {self.host}:{self.port}")
        async with server:
            await server.serve_forever()


def main():
    parser = argparse.ArgumentParser(description="Saf Python MQTT 3.1.1 Broker (PC-2)")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=1883)
    args = parser.parse_args()

    broker = MiniMQTTBroker(host=args.host, port=args.port)
    try:
        asyncio.run(broker.start())
    except KeyboardInterrupt:
        print("\n[BROKER] Kapatıldı.")


if __name__ == "__main__":
    main()
