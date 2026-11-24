#!/usr/bin/env python3
"""Local OneCore POS hardware bridge. Binds only to loopback; no remote admin surface."""
from __future__ import annotations

import argparse
import asyncio
import ipaddress
import json
import logging
import os
import re
import secrets
import socket
import sqlite3
import subprocess
import threading
import time
from datetime import datetime, timezone
import urllib.error
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

LOG = logging.getLogger("onecore.pos.bridge")
DEFAULT_CONFIG = Path.home() / ".config" / "onecore-pos-bridge" / "config.json"
MAX_BODY = 128 * 1024
MAX_LINES = 120
MAX_LINE_CHARS = 180


def escpos_receipt(payload: dict[str, Any]) -> bytes:
    """Build safe text-only ESC/POS receipt data; never accept raw printer bytes."""
    lines = payload.get("lines")
    if not isinstance(lines, list) or not lines or len(lines) > MAX_LINES:
        raise ValueError("Receipt must contain 1 to 120 text lines")
    clean = []
    for line in lines:
        if not isinstance(line, (str, int, float)):
            raise ValueError("Receipt lines must be plain text")
        value = re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", str(line))[:MAX_LINE_CHARS]
        clean.append(value.encode("utf-8", errors="replace"))
    body = b"\x1b@" + b"\n".join(clean) + b"\n\n"
    if payload.get("cut", True) is True:
        body += b"\x1dV\x00"
    return body


def drawer_pulse() -> bytes:
    return b"\x1b\x70\x00\x19\xfa"


def validate_config(config: dict[str, Any]) -> None:
    required = ("api_base_url", "organization_id", "device_id", "device_token", "bridge_key", "printers")
    if any(not config.get(key) for key in required):
        raise ValueError("Configuration is missing required fields")
    if not str(config["api_base_url"]).startswith("https://"):
        raise ValueError("OneCore API must use HTTPS")
    if not isinstance(config["printers"], dict) or not config["printers"]:
        raise ValueError("At least one named printer must be configured")
    if config.get("default_printer") not in config["printers"]:
        raise ValueError("default_printer must identify a configured printer")
    for name, printer in config["printers"].items():
        if not isinstance(printer, dict) or printer.get("type") not in {"cups", "windows", "network", "serial", "ble"}:
            raise ValueError(f"Unsupported printer configuration: {name}")
        if printer["type"] == "windows":
            if not str(printer.get("queue", "")).strip():
                raise ValueError("Windows printer requires the installed Windows spool queue name")
            transport = str(printer.get("transport", "usb")).lower()
            if transport not in {"usb", "bluetooth", "network", "other"}:
                raise ValueError("Windows transport must be usb, bluetooth, network or other")
        if printer["type"] == "network":
            ip = ipaddress.ip_address(str(printer.get("host", "")))
            if not ip.is_private or ip.is_multicast or ip.is_unspecified:
                raise ValueError("Network printer must use a private LAN IP address")
            if int(printer.get("port", 9100)) != 9100:
                raise ValueError("Only the configured raw-print port 9100 is supported")
        if printer["type"] == "serial" and not str(printer.get("port", "")).startswith(("COM", "/dev/")):
            raise ValueError("Serial/Bluetooth printer must use a configured COM or /dev device path")
        if printer["type"] == "ble":
            if not printer.get("address") or not printer.get("service_uuid") or not printer.get("characteristic_uuid"):
                raise ValueError("BLE printer requires configured address, service_uuid and characteristic_uuid")
            uuid.UUID(str(printer["service_uuid"]))
            uuid.UUID(str(printer["characteristic_uuid"]))
            chunk_size = int(printer.get("chunk_size", 180))
            if chunk_size < 20 or chunk_size > 512:
                raise ValueError("BLE chunk_size must be between 20 and 512 bytes")


def _print_cups(queue: str, data: bytes) -> None:
    if not queue or len(queue) > 128 or any(ch in queue for ch in "\r\n\x00"):
        raise ValueError("Invalid configured CUPS queue name")
    subprocess.run(["lp", "-d", queue, "-o", "raw", "-"], input=data,
                   check=True, timeout=20, capture_output=True)


def _print_windows(queue: str, data: bytes) -> None:
    try:
        import win32print
    except ImportError as exc:
        raise RuntimeError("Install the optional pywin32 package on Windows") from exc
    handle = win32print.OpenPrinter(queue)
    try:
        job = win32print.StartDocPrinter(handle, 1, ("OneCore POS receipt", None, "RAW"))
        try:
            win32print.StartPagePrinter(handle)
            win32print.WritePrinter(handle, data)
            win32print.EndPagePrinter(handle)
        finally:
            win32print.EndDocPrinter(handle)
    finally:
        win32print.ClosePrinter(handle)




async def _print_ble(printer: dict, data: bytes) -> None:
    try:
        from bleak import BleakClient
    except ImportError as exc:
        raise RuntimeError("Install bleak to use Bluetooth Low Energy receipt printers") from exc
    address = str(printer["address"])
    service_uuid = str(printer["service_uuid"])
    characteristic_uuid = str(printer["characteristic_uuid"])
    chunk_size = int(printer.get("chunk_size", 180))
    response = bool(printer.get("write_with_response", False))
    async with BleakClient(address, timeout=15) as client:
        if not client.is_connected:
            raise RuntimeError("BLE printer did not connect")
        service = client.services.get_service(service_uuid)
        if service is None:
            raise RuntimeError("Configured BLE service UUID was not found on the printer")
        characteristic = service.get_characteristic(characteristic_uuid)
        if characteristic is None:
            raise RuntimeError("Configured BLE write characteristic was not found")
        for offset in range(0, len(data), chunk_size):
            await client.write_gatt_char(
                characteristic, data[offset:offset + chunk_size], response=response
            )
            await asyncio.sleep(0.01)

def discover_windows_devices() -> dict[str, Any]:
    """List installed Windows print queues and paired serial ports without changing drivers."""
    if os.name != "nt":
        raise RuntimeError("Windows device discovery is available only on Windows")
    result: dict[str, Any] = {"printers": [], "serial_ports": []}
    try:
        import win32print
        flags = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
        for item in win32print.EnumPrinters(flags, None, 2):
            port = str(item.get("pPortName") or "")
            upper = port.upper()
            transport = ("usb" if upper.startswith("USB") else
                         "bluetooth" if upper.startswith(("BTH", "COM")) else
                         "network" if upper.startswith(("IP_", "WSD", "TCP")) else "other")
            result["printers"].append({
                "name": str(item.get("pPrinterName") or ""),
                "port": port,
                "transport_hint": transport,
                "driver": str(item.get("pDriverName") or ""),
                "status": int(item.get("Status") or 0),
            })
    except ImportError:
        result["printer_discovery_error"] = "pywin32 is not installed"
    try:
        from serial.tools import list_ports
        result["serial_ports"] = [
            {"port": item.device, "description": item.description, "hardware_id": item.hwid}
            for item in list_ports.comports()
        ]
    except ImportError:
        result["serial_discovery_error"] = "pyserial is not installed"
    return result


async def discover_ble_devices(timeout: float = 5.0) -> list[dict[str, str]]:
    """Discover nearby BLE advertisements; vendor GATT compatibility still needs model-specific config."""
    try:
        from bleak import BleakScanner
    except ImportError as exc:
        raise RuntimeError("Install bleak for Bluetooth LE discovery") from exc
    devices = await BleakScanner.discover(timeout=timeout)
    return [{"address": str(item.address), "name": str(item.name or "")} for item in devices]


def print_to_device(config: dict[str, Any], printer_name: str, data: bytes) -> None:
    printer = config["printers"].get(printer_name)
    if not printer:
        raise ValueError("Requested printer is not configured on this bridge")
    kind = printer["type"]
    if kind == "cups":
        _print_cups(str(printer["queue"]), data)
    elif kind == "windows":
        _print_windows(str(printer["queue"]), data)
    elif kind == "network":
        host, port = str(printer["host"]), int(printer.get("port", 9100))
        ip = ipaddress.ip_address(host)
        if not ip.is_private or port != 9100:
            raise ValueError("Network destination is outside the approved printer profile")
        with socket.create_connection((host, port), timeout=5) as connection:
            connection.sendall(data)
    elif kind == "ble":
        asyncio.run(_print_ble(printer, data))
    elif kind == "serial":
        try:
            import serial
        except ImportError as exc:
            raise RuntimeError("Install pyserial to use USB-serial or paired Bluetooth SPP printers") from exc
        with serial.Serial(str(printer["port"]), baudrate=int(printer.get("baudrate", 9600)),
                           timeout=3, write_timeout=5) as connection:
            connection.write(data)
            connection.flush()
    else:
        raise ValueError("Unsupported printer driver")


def api_request(config: dict[str, Any], method: str, path: str, body: dict | None = None) -> Any:
    base = str(config["api_base_url"]).rstrip("/")
    url = base + "/api/v1" + path
    raw = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=raw, method=method, headers={
        "Accept": "application/json",
        "X-Organization-ID": str(config["organization_id"]),
        "X-POS-Device-Token": str(config["device_token"]),
        **({"Content-Type": "application/json"} if raw is not None else {}),
    })
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        LOG.warning("OneCore device API returned HTTP %s", exc.code)
        raise RuntimeError(f"OneCore device API returned HTTP {exc.code}") from exc


def _receipt_path(config: dict[str, Any]) -> Path:
    path = Path(str(config.get("state_db") or (DEFAULT_CONFIG.parent / "commands.sqlite3"))).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path, timeout=10) as connection:
        connection.execute("CREATE TABLE IF NOT EXISTS command_receipts (command_id INTEGER PRIMARY KEY, status TEXT NOT NULL, result_json TEXT NOT NULL)")
    return path

def _receipt_get(config: dict[str, Any], command_id: int):
    with sqlite3.connect(_receipt_path(config), timeout=10) as connection:
        row = connection.execute("SELECT status, result_json FROM command_receipts WHERE command_id = ?", (command_id,)).fetchone()
    return (row[0], json.loads(row[1])) if row else None

def _receipt_put(config: dict[str, Any], command_id: int, status: str, result: dict[str, Any]) -> None:
    with sqlite3.connect(_receipt_path(config), timeout=10) as connection:
        connection.execute("INSERT INTO command_receipts(command_id,status,result_json) VALUES(?,?,?) ON CONFLICT(command_id) DO UPDATE SET status=excluded.status,result_json=excluded.result_json", (command_id, status, json.dumps(result)))

def process_remote_command(config: dict[str, Any], command: dict[str, Any]) -> None:
    command_id = int(command["id"])
    delivery_attempt = int(command.get("delivery_attempt") or 0)
    receipt = _receipt_get(config, command_id)
    if receipt and receipt[0] in {"completed", "failed"}:
        api_request(config, "POST", f"/pos/devices/{int(config['device_id'])}/peripherals/commands/{command_id}/ack",
                    {"status": receipt[0], "result": receipt[1], "delivery_attempt": delivery_attempt})
        return
    if receipt and receipt[0] == "executing":
        uncertain = {"bridge": "onecore-pos-bridge", "status": "uncertain",
                     "error": "Previous physical outcome unknown; inspect device before retry"}
        _receipt_put(config, command_id, "failed", uncertain)
        api_request(config, "POST", f"/pos/devices/{int(config['device_id'])}/peripherals/commands/{command_id}/ack",
                    {"status": "failed", "result": uncertain, "delivery_attempt": delivery_attempt})
        return
    _receipt_put(config, command_id, "executing", {"status": "executing"})
    try:
        payload = command.get("payload") or {}
        expires_at = payload.get("expires_at")
        if expires_at:
            expiry = datetime.fromisoformat(str(expires_at).replace("Z", "+00:00"))
            if expiry.tzinfo is None:
                expiry = expiry.replace(tzinfo=timezone.utc)
            if expiry < datetime.now(timezone.utc):
                raise ValueError("Peripheral command expired before physical execution")
        name = str(payload.get("printer_name") or config["default_printer"])
        kind, action = command.get("peripheral_type"), command.get("command")
        if kind == "receipt_printer" and action in {"print_receipt", "test_print"}:
            if action == "test_print":
                data = escpos_receipt({"lines": ["OneCore POS printer test", "Device connection verified"]})
            else:
                data = escpos_receipt(payload)
            print_to_device(config, name, data)
        elif kind == "cash_drawer" and action == "open_drawer":
            drawer = config.get("cash_drawer")
            if not isinstance(drawer, dict) or drawer.get("printer_name") not in config["printers"]:
                raise ValueError("Cash drawer is not configured")
            print_to_device(config, str(drawer["printer_name"]), drawer_pulse())
        else:
            raise ValueError("Peripheral command is not supported by this bridge")
        result = {"bridge": "onecore-pos-bridge", "status": "completed", "printer": name}
        status = "completed"
    except Exception as exc:
        LOG.exception("Peripheral command %s failed", command_id)
        result = {"bridge": "onecore-pos-bridge", "status": "failed", "error": str(exc)[:300]}
        status = "failed"
    _receipt_put(config, command_id, status, result)
    api_request(config, "POST",
        f"/pos/devices/{int(config['device_id'])}/peripherals/commands/{command_id}/ack",
        {"status": status, "result": result, "delivery_attempt": delivery_attempt})


def poll_loop(config: dict[str, Any], stop: threading.Event) -> None:
    while not stop.is_set():
        try:
            commands = api_request(config, "GET",
                f"/pos/devices/{int(config['device_id'])}/peripherals/commands")
            if isinstance(commands, list):
                for command in commands:
                    if stop.is_set():
                        break
                    process_remote_command(config, command)
        except Exception as exc:
            LOG.warning("Device poll failed: %s", exc)
        stop.wait(max(2, min(int(config.get("poll_seconds", 5)), 60)))


class Handler(BaseHTTPRequestHandler):
    server_version = "OneCorePOSBridge/1.0"

    def _config(self) -> dict[str, Any]:
        return self.server.config  # type: ignore[attr-defined]

    def _origin_allowed(self) -> bool:
        origin = self.headers.get("Origin", "")
        allowed = set(self._config().get("allowed_origins", ["https://onecore.co.ke"]))
        return origin in allowed

    def _headers(self, status: int, body: bytes = b"") -> None:
        self.send_response(status)
        origin = self.headers.get("Origin", "")
        if self._origin_allowed():
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-OneCore-Bridge-Key")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if body:
            self.wfile.write(body)

    def do_OPTIONS(self) -> None:
        if not self._origin_allowed():
            self._headers(403, b'{"error":"origin_not_allowed"}')
            return
        self._headers(204)

    def do_GET(self) -> None:
        if self.path != "/health":
            self._headers(404, b'{"error":"not_found"}')
            return
        if not self._origin_allowed():
            self._headers(403, b'{"error":"origin_not_allowed"}')
            return
        body = json.dumps({"service": "onecore-pos-bridge", "status": "ready",
                           "version": "1.0"}).encode()
        self._headers(200, body)

    def do_POST(self) -> None:
        if self.path not in {"/print", "/drawer/test"}:
            self._headers(404, b'{"error":"not_found"}')
            return
        if not self._origin_allowed():
            self._headers(403, b'{"error":"origin_not_allowed"}')
            return
        supplied = self.headers.get("X-OneCore-Bridge-Key", "")
        if not secrets.compare_digest(supplied, str(self._config()["bridge_key"])):
            self._headers(401, b'{"error":"unauthorized"}')
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > MAX_BODY:
                raise ValueError("Invalid request size")
            payload = json.loads(self.rfile.read(length))
            if self.path == "/drawer/test":
                drawer = self._config().get("cash_drawer")
                if not isinstance(drawer, dict) or drawer.get("printer_name") not in self._config()["printers"]:
                    raise ValueError("Cash drawer is not configured")
                print_to_device(self._config(), drawer["printer_name"], drawer_pulse())
            else:
                data = escpos_receipt(payload)
                printer = str(payload.get("printer_name") or self._config()["default_printer"])
                print_to_device(self._config(), printer, data)
            body = b'{"status":"printed"}'
            self._headers(200, body)
        except Exception as exc:
            body = json.dumps({"error": str(exc)[:300]}).encode()
            self._headers(400, body)

    def log_message(self, fmt: str, *args: Any) -> None:
        LOG.info("%s - %s", self.address_string(), fmt % args)


def main() -> None:
    parser = argparse.ArgumentParser(description="OneCore local POS printer and drawer bridge")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--check-config", action="store_true")
    parser.add_argument("--discover-windows", action="store_true",
                        help="List installed Windows printer queues and paired serial ports")
    parser.add_argument("--discover-ble", action="store_true",
                        help="Scan nearby Bluetooth LE advertisements")
    args = parser.parse_args()
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
    if args.discover_windows:
        print(json.dumps(discover_windows_devices(), indent=2))
        return
    if args.discover_ble:
        print(json.dumps(asyncio.run(discover_ble_devices()), indent=2))
        return
    config = json.loads(args.config.read_text(encoding="utf-8"))
    validate_config(config)
    if args.check_config:
        print("Configuration valid")
        return
    stop = threading.Event()
    if config.get("device_token"):
        threading.Thread(target=poll_loop, args=(config, stop), daemon=True).start()
    server = ThreadingHTTPServer(("127.0.0.1", int(config.get("listen_port", 17650))), Handler)
    server.config = config  # type: ignore[attr-defined]
    LOG.info("OneCore POS bridge listening on 127.0.0.1:%s", server.server_port)
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        server.server_close()


if __name__ == "__main__":
    main()
