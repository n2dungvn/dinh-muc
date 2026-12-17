"""Serve Dinh_muc_TT85_Mobile.html over LAN with QR code for iPhone Safari & Android Chrome."""
from __future__ import annotations

import gzip
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
from pathlib import Path
import secrets
import socket
import threading

ROOT = Path(__file__).resolve().parents[1]
MOBILE = ROOT / "Dinh_muc_TT85_Mobile.html"
LAN = [ipaddress.ip_network(cidr) for cidr in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]


def lan_addresses() -> list[str]:
    addresses = socket.gethostbyname_ex(socket.gethostname())[2]
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            sock.connect(("192.0.2.1", 80))
            addresses.insert(0, sock.getsockname()[0])
        except OSError:
            pass
    return [ip for ip in dict.fromkeys(addresses) if any(ipaddress.ip_address(ip) in net for net in LAN)]


def make_mobile_server(address: str):
    raw = MOBILE.read_bytes()
    compressed = gzip.compress(raw, compresslevel=4)
    route = "/" + secrets.token_urlsafe(12)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            download = self.path == route + "/tai"
            if not download and self.path != route:
                self.send_error(404)
                return
            zipped = not download and "gzip" in self.headers.get("Accept-Encoding", "")
            payload = raw if download else (compressed if zipped else raw)
            self.send_response(200)
            if download:
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Disposition", f'attachment; filename="{MOBILE.name}"')
            else:
                self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            if zipped:
                self.send_header("Content-Encoding", "gzip")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            try:
                self.wfile.write(payload)
            except (ConnectionResetError, BrokenPipeError):
                pass

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer((address, 0), Handler)
    return server, f"http://{address}:{server.server_port}{route}"


def qr_matrix(url: str):
    from reportlab.graphics.barcode.qrencoder import QRCode, QRErrorCorrectLevel
    code = QRCode(4, QRErrorCorrectLevel.M)
    code.addData(url)
    code.make()
    return code.modules


def main() -> None:
    import tkinter as tk
    from tkinter import messagebox, ttk

    root = tk.Tk()
    root.title("Định mức TT85 · Bản Mobile (Bàn phím thật)")
    root.configure(background="white", padx=24, pady=18)
    root.resizable(False, False)

    addresses = lan_addresses()
    if not addresses or not MOBILE.is_file():
        messagebox.showerror(
            "Không thể mở",
            "Hãy kết nối máy tính với Wi-Fi/LAN." if not addresses
            else "Chưa có Dinh_muc_TT85_Mobile.html. Hãy chạy: python scripts/build_mobile_html.py",
        )
        root.destroy()
        return

    active = None
    base_url = ""

    def stop():
        nonlocal active
        if active:
            active.shutdown()
            active.server_close()
            active = None

    def update(event=None):
        nonlocal active, base_url
        stop()
        picture.delete("all")
        try:
            active, base_url = make_mobile_server(address.get())
        except OSError as exc:
            messagebox.showerror("Không thể mở kết nối", str(exc))
            link.set("")
            return
        threading.Thread(target=active.serve_forever, kwargs={"poll_interval": 0.15}, daemon=True).start()
        display_qr()

    def display_qr():
        if not active:
            return
        picture.delete("all")
        url = base_url + ("/tai" if download.get() else "")
        instruction.set(
            "Tải Dinh_muc_TT85_Mobile.html về điện thoại.\nTrên Android mở bằng Chrome để dùng bàn phím thật."
            if download.get() else
            "Quét QR bằng Camera iPhone/Android → mở trong Safari/Chrome.\nDùng bàn phím thật, gõ là ra kết quả ngay!"
        )
        link.set(url)
        try:
            matrix = qr_matrix(url)
        except ImportError:
            picture.create_text(143, 143, text="Nhập đường dẫn bên dưới vào Safari/Chrome.", width=250)
            return
        for y, row in enumerate(matrix):
            for x, bit in enumerate(row):
                if bit:
                    left, top = (x + 4) * 7, (y + 4) * 7
                    picture.create_rectangle(left, top, left + 7, top + 7, fill="black", outline="")

    tk.Label(root, text="Mở bản Mobile trên iPhone & Android", bg="white", fg="#12385c", font=("Segoe UI", 15, "bold")).pack(pady=3)
    tk.Label(root, text="Cùng Wi-Fi với máy tính, quét mã QR bằng Camera.", bg="white", fg="#476078", font=("Segoe UI", 10)).pack(pady=2)

    download = tk.BooleanVar(value=False)
    opts = tk.Frame(root, bg="white")
    opts.pack(pady=6)
    for val, text in [(False, "Mở bằng Safari/Chrome (bàn phím thật)"), (True, "Tải file HTML ngoại tuyến")]:
        tk.Radiobutton(opts, text=text, variable=download, value=val, command=display_qr, bg="white", font=("Segoe UI", 10)).pack(side="left", padx=6)

    address = tk.StringVar(value=addresses[0])
    if len(addresses) > 1:
        combo = ttk.Combobox(root, values=addresses, textvariable=address, state="readonly")
        combo.pack(pady=4)
        combo.bind("<<ComboboxSelected>>", update)

    picture = tk.Canvas(root, width=287, height=287, highlightthickness=0, bg="white")
    picture.pack()
    link = tk.StringVar()
    ttk.Entry(root, textvariable=link, width=56, state="readonly", justify="center").pack(pady=5)
    instruction = tk.StringVar()
    tk.Label(root, textvariable=instruction, bg="white", fg="#173b5d", font=("Segoe UI", 10)).pack(pady=4)
    ttk.Button(root, text="Đóng", command=root.destroy).pack(pady=8)

    update()
    try:
        root.mainloop()
    finally:
        stop()


if __name__ == "__main__":
    main()
