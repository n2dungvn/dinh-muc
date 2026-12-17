"""Download or preview a self-contained HTML file on a phone over the LAN."""
from __future__ import annotations

import gzip
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
from pathlib import Path
import secrets
import socket
import threading

HTML = Path(__file__).resolve().parents[1] / "Tra_cuu_dinh_muc.html"
MOBILE = HTML.with_name("Dinh_muc_TT85.html")
LAN = [ipaddress.ip_network(cidr) for cidr in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]


def lan_addresses():
    addresses = socket.gethostbyname_ex(socket.gethostname())[2]
    # Prefer the interface used by the default route. UDP connect sends no data.
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            sock.connect(("192.0.2.1", 80))
            addresses.insert(0, sock.getsockname()[0])
        except OSError:
            pass
    return [ip for ip in dict.fromkeys(addresses) if any(ipaddress.ip_address(ip) in net for net in LAN)]


def make_server(address):
    content = HTML.read_bytes()
    mobile = MOBILE.read_bytes()
    compressed = gzip.compress(content, compresslevel=3)
    route = "/" + secrets.token_urlsafe(16)

    class Page(BaseHTTPRequestHandler):
        def do_GET(self):
            download = self.path == route + "/tai"
            if not download and self.path != route:
                self.send_error(404)
                return
            zipped = not download and "gzip" in self.headers.get("Accept-Encoding", "")
            payload = mobile if download else (compressed if zipped else content)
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

    server = ThreadingHTTPServer((address, 0), Page)
    return server, f"http://{address}:{server.server_port}{route}"


def qr_matrix(url):
    from reportlab.graphics.barcode.qrencoder import QRCode, QRErrorCorrectLevel
    code = QRCode(4, QRErrorCorrectLevel.M)
    code.addData(url)
    code.make()
    return code.modules


def main():
    import tkinter as tk
    from tkinter import messagebox, ttk

    root = tk.Tk()
    root.title("Tra cứu định mức trên điện thoại")
    root.configure(background="white", padx=24, pady=18)
    root.resizable(False, False)
    addresses = lan_addresses()
    if not addresses or not HTML.is_file() or not MOBILE.is_file():
        messagebox.showerror("Không thể mở", "Hãy kết nối máy tính với Wi-Fi hoặc mạng LAN." if not addresses
                             else "Cần có Dinh_muc_TT85.html và Tra_cuu_dinh_muc.html bên cạnh tệp khởi động.")
        root.destroy()
        return
    active = None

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
            active, base_url = make_server(address.get())
        except OSError as exc:
            messagebox.showerror("Không thể mở kết nối", str(exc))
            link.set("")
            return
        threading.Thread(target=active.serve_forever, kwargs={"poll_interval":0.15}, daemon=True).start()
        display_qr()

    def display_qr():
        if not active:
            return
        picture.delete("all")
        url = base_url + ("/tai" if download.get() else "")
        instruction.set(
            "Chọn Tải về rồi lưu Dinh_muc_TT85.html vào điện thoại.\nTải xong có thể đóng cửa sổ này và tắt máy tính."
            if download.get() else
            "Mở bằng Safari hoặc Chrome. Giữ cửa sổ này để tải lại trang.\nChọn chế độ tải tệp ở trên nếu muốn lưu bản ngoại tuyến."
        )
        link.set(url)
        try:
            matrix = qr_matrix(url)
        except ImportError:
            picture.create_text(143, 143, text="Nhập đường dẫn bên dưới vào điện thoại.", width=250)
            return
        for y, row in enumerate(matrix):
            for x, bit in enumerate(row):
                if bit:
                    left, top = (x + 4) * 7, (y + 4) * 7
                    picture.create_rectangle(left, top, left+7, top+7, fill="black", outline="")

    def label(text, **opts):
        tk.Label(root, text=text, bg="white", fg="#173b5d", **opts).pack(pady=3)

    base_url = ""
    label("Chuyển định mức sang điện thoại", font=("Segoe UI", 16, "bold"))
    label("Kết nối cùng Wi-Fi với máy tính, sau đó quét mã QR.", font=("Segoe UI", 10))
    download = tk.BooleanVar(value=True)
    options = tk.Frame(root, bg="white")
    options.pack(pady=6)
    for value, title in [(True, "Tải tệp dùng ngoại tuyến"), (False, "Xem qua Wi-Fi")]:
        tk.Radiobutton(options, text=title, variable=download, value=value, command=display_qr,
                       bg="white", font=("Segoe UI", 10)).pack(side="left", padx=5)
    address = tk.StringVar(value=addresses[0])
    if len(addresses) > 1:
        label("Nếu không kết nối được, thử địa chỉ mạng khác trong danh sách.")
        combo = ttk.Combobox(root, values=addresses, textvariable=address, state="readonly")
        combo.pack(pady=5)
        combo.bind("<<ComboboxSelected>>", update)
    picture = tk.Canvas(root, width=287, height=287, highlightthickness=0, bg="white")
    picture.pack()
    link = tk.StringVar()
    ttk.Entry(root, textvariable=link, width=55, state="readonly", justify="center").pack(pady=5)
    instruction = tk.StringVar()
    tk.Label(root, textvariable=instruction, bg="white", fg="#173b5d", font=("Segoe UI", 10)).pack(pady=4)
    ttk.Button(root, text="Ngừng chia sẻ", command=root.destroy).pack(pady=8)
    update()
    try:
        root.mainloop()
    finally:
        stop()


if __name__ == "__main__":
    main()
