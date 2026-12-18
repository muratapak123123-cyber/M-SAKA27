import argparse
import json
import os
import shutil
import sys
import tempfile
import threading
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

APP_VERSION = "27.4"
HOST = "127.0.0.1"
DEFAULT_PORT = 8765
MAX_PROFILE_BYTES = 1024 * 1024
PROFILE_LOCK = threading.Lock()


def resource_path(relative_path: str) -> Path:
    if hasattr(sys, "_MEIPASS"):
        base_dir = Path(sys._MEIPASS)
    else:
        base_dir = Path(__file__).resolve().parent
    return base_dir / relative_path


def default_profile_path() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "profile_27_4.json"
    return Path(__file__).resolve().parent / "profile_27_4.json"


def default_profile() -> dict:
    return {"version": APP_VERSION, "model": "iPhone 14", "features": []}


def backup_existing_profile(profile_path: Path) -> Path | None:
    if not profile_path.is_file():
        return None

    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup_path = profile_path.with_name(f"{profile_path.name}.{timestamp}.bak")
    suffix = 1
    while backup_path.exists():
        backup_path = profile_path.with_name(
            f"{profile_path.name}.{timestamp}-{suffix}.bak"
        )
        suffix += 1
    shutil.copy2(profile_path, backup_path)
    return backup_path


def write_profile(profile_path: Path, payload: dict) -> Path | None:
    profile_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=profile_path.parent,
            prefix=f".{profile_path.name}.",
            suffix=".tmp",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            json.dump(payload, temporary_file, ensure_ascii=False, indent=2)
            temporary_file.write("\n")
            temporary_file.flush()
            os.fsync(temporary_file.fileno())

        with PROFILE_LOCK:
            backup_path = backup_existing_profile(profile_path)
            os.replace(temporary_path, profile_path)
        temporary_path = None
        return backup_path
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def read_profile(profile_path: Path) -> dict:
    if not profile_path.exists():
        return default_profile()
    payload = json.loads(profile_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Profil kök içeriği bir JSON nesnesi olmalı.")
    return payload


def import_profile(source_path: Path, profile_path: Path) -> Path | None:
    payload = json.loads(source_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("İçe aktarılacak profil bir JSON nesnesi olmalı.")
    payload["version"] = APP_VERSION
    return write_profile(profile_path, payload)


def export_profile(profile_path: Path, target_path: Path) -> Path | None:
    if profile_path.resolve() == target_path.resolve():
        raise ValueError("Dışa aktarma hedefi kayıtlı profille aynı dosya olamaz.")
    return write_profile(target_path, read_profile(profile_path))


def make_handler(html_path: Path, profile_path: Path):
    class MisakaHandler(BaseHTTPRequestHandler):
        server_version = f"misaka/{APP_VERSION}"

        def _send_json(self, status: int, payload: dict) -> None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)

        def _request_is_local(self) -> bool:
            expected_host = f"{HOST}:{self.server.server_port}"
            if self.headers.get("Host", "").lower() != expected_host:
                self._send_json(403, {"error": "İstek yerel adres üzerinden yapılmalı."})
                return False

            origin = self.headers.get("Origin")
            if origin is not None and origin != f"http://{expected_host}":
                self._send_json(403, {"error": "İstek kaynağı kabul edilmedi."})
                return False
            return True

        def do_GET(self) -> None:
            if not self._request_is_local():
                return

            request_path = urlsplit(self.path).path
            if request_path in ("/", "/index.html", "/mobilegestalt.html"):
                try:
                    content = html_path.read_bytes()
                except OSError:
                    self._send_json(
                        404, {"error": f"Arayüz bulunamadı: {html_path.name}"}
                    )
                    return

                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(content)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("X-Frame-Options", "DENY")
                self.send_header(
                    "Content-Security-Policy",
                    "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                    "script-src 'self' 'unsafe-inline'; frame-ancestors 'none'",
                )
                self.end_headers()
                self.wfile.write(content)
                return

            if request_path == "/api/load":
                try:
                    self._send_json(200, read_profile(profile_path))
                except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                    self._send_json(500, {"error": str(exc)})
                return

            self._send_json(404, {"error": "Endpoint bulunamadı"})

        def do_POST(self) -> None:
            if not self._request_is_local():
                return

            request_path = urlsplit(self.path).path
            if request_path == "/api/reset":
                try:
                    backup_path = write_profile(profile_path, default_profile())
                except OSError as exc:
                    self._send_json(500, {"ok": False, "error": str(exc)})
                    return
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "message": "Profil sıfırlandı.",
                        "backup": str(backup_path) if backup_path else None,
                    },
                )
                return

            if request_path != "/api/save":
                self._send_json(404, {"error": "Endpoint bulunamadı"})
                return

            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > MAX_PROFILE_BYTES:
                    self._send_json(413, {"ok": False, "error": "Profil boyutu geçersiz."})
                    return
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
                if not isinstance(payload, dict):
                    raise ValueError("Profil kök içeriği bir JSON nesnesi olmalı.")
                payload["version"] = APP_VERSION
                backup_path = write_profile(profile_path, payload)
            except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
                return
            except OSError as exc:
                self._send_json(500, {"ok": False, "error": str(exc)})
                return

            self._send_json(
                200,
                {
                    "ok": True,
                    "path": str(profile_path),
                    "backup": str(backup_path) if backup_path else None,
                },
            )

        def log_message(self, format: str, *args) -> None:
            return

    return MisakaHandler


def start_server(port: int = DEFAULT_PORT, open_browser: bool = True) -> None:
    html_path = resource_path("mobilegestalt.html")
    profile_path = default_profile_path()
    if not html_path.is_file():
        raise FileNotFoundError(f"Arayüz dosyası bulunamadı: {html_path}")
    if not 1 <= port <= 65535:
        raise ValueError("Port 1 ile 65535 arasında olmalı.")

    server = ThreadingHTTPServer((HOST, port), make_handler(html_path, profile_path))
    server.daemon_threads = True
    url = f"http://{HOST}:{server.server_port}/"
    print(f"[misaka {APP_VERSION}] Yerel bilgi arayüzü: {url}")
    print(f"[misaka {APP_VERSION}] Profil dosyası: {profile_path}")
    print("Arayüz cihaz ayarlarını değiştirmez. Kapatmak için Ctrl+C.")

    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url, new=2)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nSunucu kapatılıyor...")
    finally:
        server.server_close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description=f"misaka {APP_VERSION} yerel bilgi arayüzü ve profil aracı"
    )
    parser.add_argument("--export", metavar="DOSYA", help="Profili JSON dosyasına aktar")
    parser.add_argument(
        "--import", dest="import_file", metavar="DOSYA", help="JSON profili içe aktar"
    )
    parser.add_argument("--reset", action="store_true", help="Profili varsayılana sıfırla")
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_PORT,
        help=f"Yerel HTTP portu (varsayılan: {DEFAULT_PORT})",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Arayüzü otomatik olarak tarayıcıda açma",
    )
    args = parser.parse_args()
    profile_path = default_profile_path()

    try:
        if args.export:
            target_path = Path(args.export)
            backup_path = export_profile(profile_path, target_path)
            print(f"[misaka {APP_VERSION}] Profil dışa aktarıldı: {target_path}")
            if backup_path:
                print(f"Mevcut hedef yedeklendi: {backup_path}")
            return

        if args.import_file:
            backup_path = import_profile(Path(args.import_file), profile_path)
            print(f"[misaka {APP_VERSION}] Profil içe aktarıldı: {profile_path}")
            if backup_path:
                print(f"Önceki profil yedeklendi: {backup_path}")
            return

        if args.reset:
            backup_path = write_profile(profile_path, default_profile())
            print(f"[misaka {APP_VERSION}] Profil varsayılana sıfırlandı.")
            if backup_path:
                print(f"Önceki profil yedeklendi: {backup_path}")
            return

        start_server(args.port, open_browser=not args.no_browser)
    except (
        OSError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        ValueError,
    ) as exc:
        parser.exit(1, f"Hata: {exc}\n")


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    main()
