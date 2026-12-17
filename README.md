# Tra cứu định mức xây dựng theo TT38 và TT85/2026/TT-BXD

Mở **[Tra_cuu_dinh_muc.html](Tra_cuu_dinh_muc.html)** để tra cứu trên máy tính. Tệp chứa toàn bộ ứng dụng và dữ liệu, có thể dùng khi không có Internet. Cần mạng khi mở văn bản gốc trên website cơ quan ban hành.

Ứng dụng mặc định mở **TT38 + TT85** và ghi “Xem trước” trước ngày **15/01/2027** theo giờ Việt Nam. Chọn **TT38 gốc** để tra theo 08 phụ lục TT38 đã thay thế theo CV 9947/BXD-VPB. Tab **TT85** cho phép tìm trong 45 mục sửa đổi và xem Điều 3 về chuyển tiếp. Khi lập hồ sơ cần đối chiếu văn bản chính thức và thời điểm áp dụng.

## Lưu hẳn trên iPhone và Android

Chỉ chép **[Dinh_muc_TT85.html](Dinh_muc_TT85.html)** vào điện thoại. Trên iPhone, lưu vào **Tệp**. Trên Android, lưu vào **Tải xuống**. Chạm tệp để mở và tra cứu ngoại tuyến.

- Khi có ô tìm kiếm, nhập mã hoặc tên công tác.
- Khi trình xem không chạy JavaScript, chạm **Tìm mã hoặc từ khóa** rồi dùng bàn phím ngay trong tệp. Gõ **AC43210** để tra AC.43210, **BETONG** để tìm bê tông, **COC** để tìm cọc hoặc **27** để tìm Bảng 2.7. Chạm vào mã hoặc tên công tác để hiện bảng ngay trong tệp. Chọn **Quay lại** để tiếp tục xem danh sách đang tìm. Bàn phím này nhận tối đa 8 ký tự, tìm theo đầu mã, từ đơn và một số cụm từ thông dụng, bỏ dấu và khoảng trắng.
- Cũng có thể chạm phụ lục → đầu mã → khoảng mã → bảng cần đọc. Vuốt ngang trong bảng rộng để xem các cột còn lại.
- Chọn **TT38 + TT85**, **Chỉ TT85** hoặc **TT38 gốc** ngay đầu danh mục. Cuối danh mục có quy định chuyển tiếp và 45 mục sửa đổi, bổ sung.

### Tìm bằng kính lúp trong PDF

Mở [Tra_cuu_TT85.pdf](output/pdf/Tra_cuu_TT85.pdf), chạm kính lúp và nhập mã đầy đủ hoặc cụm từ tiếng Việt có dấu. Mỗi trang có dải chỉ mục chứa cả mã ghép từ hàng và hậu tố cột. Bản PDF xếp TT85 trước, giữ TT38 gốc để so sánh. Chạm dải cam trên các trang TT38 được đánh dấu để đến trang sửa đổi. Muốn tạo lại PDF, cài ReportLab cùng PyMuPDF và chạy `python scripts/build_phone_pdf.py`.

### Chuyển tệp qua Wi-Fi một lần (tùy chọn)

1. Kết nối hai thiết bị cùng Wi-Fi tin cậy. Trên máy tính Windows, bấm đúp **[Mo_tren_dien_thoai.cmd](Mo_tren_dien_thoai.cmd)**. Để chọn sẵn **Tải tệp dùng ngoại tuyến**.
2. Quét QR, xác nhận tải về và lưu tệp vào điện thoại. Đóng cửa sổ sau khi tải xong. Từ lần sau mở bản đã lưu, không cần máy tính. Tùy chọn **Xem qua Wi-Fi** chỉ dành cho việc xem trực tiếp.
3. Nếu không kết nối được, thử địa chỉ mạng khác trong danh sách. Một số mạng khách tách thiết bị hoặc tường lửa có thể chặn kết nối. Máy tính cần Python, Tkinter và ReportLab để tạo QR. Có thể dùng `python -m pip install reportlab` nếu máy khác thiếu thư viện này.

Mỗi lần chạy tạo đường dẫn mới. Máy chỉ phục vụ hai bản HTML qua đường dẫn tạm, không liệt kê thư mục và không đưa dữ liệu lên dịch vụ công cộng.

## Dữ liệu cập nhật

- [Thông tư 85/2026/TT-BXD](https://chinhphu.vn/?docid=220564&pageid=27160&typegroupid=6) ngày 30/11/2026 có hiệu lực từ 15/01/2027. [PDF Bộ Xây dựng](https://moc.gov.vn/Images/FileVanBan/BXD_85-2026-TT-BXD_30112026.pdf) có 84 trang. Bản trong thư mục có SHA-256 `40753cdaa7b6936344d140e9d78ac12f0fa59987c640fa30d2e67665c8c5f6c2`. Hai tệp khác nhau ở mức byte, kết quả đối chiếu văn bản, vị trí từ và ảnh kết xuất khớp 84/84 trang.
- Phụ lục I, II, III, IV của TT85 lần lượt cập nhật PL2, PL4, PL6, PL7 của TT38. Bộ lọc theo thứ tự phụ lục TT38. Chi tiết chỉ rõ PDF và trang chứa bảng, kèm căn cứ TT85 nếu chỉ thay hướng dẫn.
- 114 bảng TT85 gồm 35 bảng công tác và 79 bảng cấp phối (1.164 dòng). 1.311 mã hoặc nhóm chưa có trong chỉ mục cũ được bổ sung. 30 mục trùng được thay trong chế độ cập nhật. Các con số này đếm mục tra cứu của ứng dụng, bao gồm nhóm, mã hàng và mã chi tiết.
- Tổng sau cập nhật là **15.143 mã/bảng duy nhất** và 15.146 kết quả. Ví dụ tra `AC.43210`, `C5111`, `AF.88410`, `MO.01502`, `SE.47334`, `11.14111` và `12.10285`.
- `scripts/build_tt85.py` trích xuất tệp **Thông tư 85, sửa đổi, bổ sung Thông 38 về_ĐMXD.pdf** thành `data/tt85.json`, giữ riêng bộ gốc TT38. Khi nạp bản mới, `app.js` thay mã trùng, gắn hướng dẫn và cập nhật tên Chương III của PL6. Liên kết chứa `&tt=38` mở lại bản TT38.

## Căn cứ pháp lý

- Thông tư 38/2026/TT-BXD — Ban hành định mức xây dựng, ngày 26/06/2026, hiệu lực 01/07/2026.
- Công văn 9947/BXD-VPB — ngày 29/06/2026, thay thế Phụ lục I đến VIII đã phát hành kèm theo Thông tư 38/2026/TT-BXD.
- Trang văn bản Bộ Xây dựng: `https://moc.gov.vn/pl/Pages/ChiTietVanBan.aspx?TypeVB=1&vID=742`.

## Nguồn TT38/CV9947

Dữ liệu nền lấy từ 08 file trong `source_tt38_9947/`:

1. `PL1-TT38-9947.pdf` — 3,125,562 bytes — SHA-256 `9a6b29a3021377d7fb714b89ed3f678ba31b1c86d0fe13f6b1e8566c3e78292e`
2. `PL2-TT38-9947.pdf` — 8,808,217 bytes — SHA-256 `454ad108280159d4b041753efef0e248a989be02b26f8d1076eea19c42dd44fb`
3. `PL3-TT38-9947.pdf` — 4,084,240 bytes — SHA-256 `8249a4e999c23522b6b26376a262b98ca24196ecb066490dc98e107b35b23c3b`
4. `PL4-TT38-9947.pdf` — 4,511,823 bytes — SHA-256 `c64e09f7d03d80b7d918112244a7bd174182df723e9876b7e697cb86141aeb08`
5. `PL5-TT38-9947.pdf` — 3,021,040 bytes — SHA-256 `0a70b321b6bbde0187d4a62b412e160580bd8b82187f084fe9e32238d819a493`
6. `PL6-TT38-9947.pdf` — 3,761,613 bytes — SHA-256 `b440641b2a71edb72cca419ad38e67ea91e9697edf3603d6f600b890c6c61df8`
7. `PL7-TT38-9947.pdf` — 2,366,666 bytes — SHA-256 `de6c99f53053abf453b1dcf20e4790f92b3d79f5cd22e621fe2ddfe0fb6672d4`
8. `PL8-TT38-9947.pdf` — 1,006,971 bytes — SHA-256 `74738c35c1da28e78cf78903c280efb69d287295c7f88c49b70f75c3d0d9fbbf`

Chi tiết provenance được lưu tại `source_tt38_9947/SOURCE.md`. Ngày 07/09/2026, cả 08 file local đã được đối chiếu SHA-256 với các file đính kèm trực tiếp trên `datafiles.chinhphu.vn` và **trùng byte-for-byte 8/8**. URL Chính phủ, checksum và dung lượng từng PDF được ghi vào metadata JSON.

## Phạm vi 08 phụ lục

1. PL1 — Định mức dự toán khảo sát xây dựng công trình.
2. PL2 — Định mức dự toán xây dựng công trình.
3. PL3 — Định mức dự toán lắp đặt hệ thống kỹ thuật của công trình.
4. PL4 — Định mức dự toán lắp đặt máy và thiết bị công nghệ.
5. PL5 — Định mức dự toán thí nghiệm chuyên ngành xây dựng.
6. PL6 — Định mức dự toán sửa chữa và bảo dưỡng công trình xây dựng.
7. PL7 — Định mức sử dụng vật liệu xây dựng.
8. PL8 — Định mức chi phí quản lý dự án và tư vấn xây dựng.

PL8 tra theo toàn bộ số bảng chính thức: `Bảng 1.1`, `Bảng 2.1` đến `Bảng 2.26`, cùng 06 bảng chữ `Bảng DD1`, `Bảng CN1`, `Bảng CN2`, `Bảng TL1`, `Bảng HTKT1`, `Bảng HTKT2`.

## Dữ liệu nền TT38 trước khi áp dụng TT85

Kết quả full rebuild từ 08 PDF TT38/CV9947:

- **13.832** mã/bảng tra cứu duy nhất.
- **13.835** record, trong đó **7.971** record là mã đầy đủ được phục hồi từ hậu tố cột của bảng nguồn; khi cùng mã đã xuất hiện ở text/mục lục, record có geometry bảng (`table/row/column`) được ưu tiên.
- **1.889** trang PDF.
- **2.880** bảng hình học được nhận dạng.
- **11.410** record có dòng/mã nguồn gắn trực tiếp với bảng.
- **13.805** record có bảng trên trang nguồn.
- **33** bảng định mức chi phí của PL8.
- **0** tiêu đề generic sau chuẩn hóa.

Các mã runtime có nhiều occurrence được giữ riêng chỉ còn: `BD.29100`, `11.12129`, `12.32501`. Trường hợp subgroup như `AF.61740` được xác định bằng vị trí tiêu đề ngay trước bảng; hậu tố in lại `11/12` được lưu ở `sourceVariantSuffix` nhưng mã tra cứu đúng là `AF.61741/42`. Các mã nghi ngờ/lệch chuỗi khác chỉ được gắn warning để người dùng đối chiếu, không tự sửa dữ liệu nguồn.

## Kiến trúc

- `index.html`, `styles.css`, `app.js`: frontend static.
- `data/norms.json`: dữ liệu text-layer trung gian.
- `data/index.json`: chỉ mục runtime.
- `data/details-PL1.json` ... `data/details-PL8.json`: text trang và bảng hình học.
- `scripts/build_index.py`: đọc 08 PDF TT38/CV9947, tạo record thô và checksum.
- `scripts/build_structured_data.py`: nhận dạng bảng theo geometry PDF, căn các dòng hao phí theo tọa độ dọc, phục hồi mã đầy đủ từ hậu tố cột + context subgroup, ưu tiên provenance bảng khi va chạm text/mục lục, chuẩn hóa title cho cả mã gốc và mã đầy đủ, chuẩn hóa chương và tạo runtime data.
- `scripts/build_standalone_html.py` đóng gói hai bản độc lập. `Tra_cuu_dinh_muc.html` dùng JSON dạng văn bản. `Dinh_muc_TT85.html` dùng dữ liệu nén zlib và giải nén từng phần bằng DecompressionStream. Cả hai tệp đều nhúng danh mục HTML do scripts/direct_book.py tạo. Danh mục dùng các điều khiển HTML gốc và chỉ được thay bằng giao diện tìm kiếm sau khi ứng dụng nạp thành công.

## Rebuild database

```bash
pip install -r requirements.txt
python scripts/build_index.py
python scripts/build_structured_data.py --workers 8
python scripts/build_tt85.py
python scripts/build_standalone_html.py
```

Parser khóa `PyMuPDF==1.28.0`. Dữ liệu được lấy từ text-layer và hình học bảng PDF, không OCR.

Nếu chỉ thay logic index/title/warning mà muốn tái sử dụng chính các `details-PL*.json` đã build từ **cùng bộ TT38/CV9947**, có thể dùng:

```bash
python scripts/build_structured_data.py --reuse-details
```

Không dùng `--reuse-details` khi thay bộ PDF nguồn.

## Test

```bash
python -m py_compile scripts/build_index.py scripts/build_structured_data.py scripts/build_standalone_html.py
python -m unittest discover -s tests
node tests/test_app_logic.js
python scripts/build_standalone_html.py
python tests/smoke_standalone.py
```

Khi có Playwright, WebKit và Chrome, chạy `node tests/mobile.js` để kiểm thử mô phỏng hai điện thoại. Có thể truyền URL ứng dụng làm đối số đầu tiên.

## Chạy local

```bash
python -m http.server 3000
```

Mở `http://localhost:3000`.

## Nguyên tắc sử dụng

- Dùng `source_tt38_9947/` cho bản gốc và PDF TT85 cho lớp sửa đổi; không fallback sang `source_vbhn36/` hay PDF 2021.
- Mã đầy đủ như `CA.11110` được suy ra có cấu trúc từ mã hàng + hậu tố chính thức ở cột bảng, kèm `baseCode`, hậu tố, cột nguồn và phương pháp mapping để audit lại.
- Không tự sửa mã hoặc số liệu nghi ngờ trong tài liệu nguồn; chỉ cảnh báo để đối chiếu.
- Khi dùng cho hồ sơ chính thức, vẫn cần kiểm tra văn bản và tài liệu pháp lý có hiệu lực tại thời điểm áp dụng.
