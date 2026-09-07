# Tra cứu định mức - TT38/2026/TT-BXD + CV9947/BXD-VPB

Ứng dụng static tra cứu định mức xây dựng được rebuild sạch theo **Thông tư 38/2026/TT-BXD ngày 26/06/2026**, có hiệu lực từ **01/07/2026**, sử dụng **08 phụ lục I-VIII thay thế theo Công văn 9947/BXD-VPB ngày 29/06/2026**.

> Dataset hiện tại **không sử dụng 36/VBHN-BXD hoặc bộ PDF Thông tư 12/2021/TT-BXD làm đầu vào build**. Thư mục `source_vbhn36/` và các PDF 2021 nếu còn trong project chỉ là dữ liệu lịch sử, bị loại khỏi pipeline hiện hành.

## Căn cứ pháp lý

- Thông tư 38/2026/TT-BXD — Ban hành định mức xây dựng, ngày 26/06/2026, hiệu lực 01/07/2026.
- Công văn 9947/BXD-VPB — ngày 29/06/2026, thay thế Phụ lục I đến VIII đã phát hành kèm theo Thông tư 38/2026/TT-BXD.
- Trang văn bản Bộ Xây dựng: `https://moc.gov.vn/pl/Pages/ChiTietVanBan.aspx?TypeVB=1&vID=742`.

## Nguồn build hiện hành

Pipeline chỉ đọc 08 file trong `source_tt38_9947/`:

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

## Database hiện tại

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
- `scripts/build_standalone_html.py`: đóng gói toàn bộ ứng dụng vào `Tra_cuu_dinh_muc.html`.

## Rebuild database

```bash
pip install -r requirements.txt
python scripts/build_index.py
python scripts/build_structured_data.py --workers 8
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
python -m unittest tests/test_data_regression.py
node tests/test_app_logic.js
python scripts/build_standalone_html.py
python tests/smoke_standalone.py
```

## Chạy local

```bash
python -m http.server 3000
```

Mở `http://localhost:3000`.

## Nguyên tắc sử dụng

- Luôn rebuild từ `source_tt38_9947/`; không fallback sang `source_vbhn36/` hay PDF 2021.
- Mã đầy đủ như `CA.11110` được suy ra có cấu trúc từ mã hàng + hậu tố chính thức ở cột bảng, kèm `baseCode`, hậu tố, cột nguồn và phương pháp mapping để audit lại.
- Không tự sửa mã hoặc số liệu nghi ngờ trong tài liệu nguồn; chỉ cảnh báo để đối chiếu.
- Khi dùng cho hồ sơ chính thức, vẫn cần kiểm tra văn bản và tài liệu pháp lý có hiệu lực tại thời điểm áp dụng.
