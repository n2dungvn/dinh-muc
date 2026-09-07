# Source manifest — TT38/2026/TT-BXD + CV9947/BXD-VPB

## Legal basis

- `38/2026/TT-BXD`, Bộ Xây dựng, ban hành 26/06/2026, hiệu lực 01/07/2026.
- `9947/BXD-VPB`, Bộ Xây dựng, ngày 29/06/2026: thay thế toàn bộ Phụ lục I-VIII đã phát hành kèm TT38/2026/TT-BXD.
- Official TT38 metadata page: https://moc.gov.vn/pl/Pages/ChiTietVanBan.aspx?TypeVB=1&vID=742
- Government-hosted copy of Công văn 9947/BXD-VPB: https://vpubnd.daklak.gov.vn/CMS/Content/VanBan/2026/7.2026/9947-BXD-VP.pdf

## Official source verification

On 07/09/2026 the eight local PDFs were downloaded again from the Government legal-document file host `datafiles.chinhphu.vn` and compared byte-for-byte by SHA-256. **All 8/8 hashes are identical to the local files in this project.** The project therefore treats the Government-hosted files as the canonical download source; the historical mirror URLs below are retained only for provenance.

Official TT38 attachment URLs are stored in `scripts/build_index.py` and copied into each appendix metadata entry as `officialUrl`.

## Historical replacement appendix mirrors used for the original rebuild

These mirror URLs were used to bootstrap the first clean rebuild and are retained for traceability. They are no longer the only provenance basis because the current local files have now been verified byte-for-byte against the Government-hosted attachments.

- PL1: https://cdn.thuviennhadat.vn/upload/hinh-anh-bai-viet/DTTM/2026/PL1-TT-38.pdf
- PL2: https://cdn.thuviennhadat.vn/upload/hinh-anh-bai-viet/DTTM/2026/PL2-TT-38.pdf
- PL3: https://cdn.thuviennhadat.vn/upload/hinh-anh-bai-viet/DTTM/2026/PL3-TT-38.pdf
- PL4: https://cdn.thuviennhadat.vn/upload/hinh-anh-bai-viet/DTTM/2026/PL4-TT-38.pdf
- PL5: https://cdn.thuviennhadat.vn/upload/hinh-anh-bai-viet/DTTM/2026/PL5-TT-38.pdf
- PL6: https://cdn.thuviennhadat.vn/upload/hinh-anh-bai-viet/DTTM/2026/PL6-TT-38.pdf
- PL7: https://cdn.thuviennhadat.vn/upload/hinh-anh-bai-viet/DTTM/2026/PL7-TT-38.pdf
- PL8: https://cdn.thuviennhadat.vn/upload/hinh-anh-bai-viet/DTTM/2026/PL8-TT-38.pdf

## Pinned local files

| File | Bytes | SHA-256 |
|---|---:|---|
| PL1-TT38-9947.pdf | 3125562 | 9a6b29a3021377d7fb714b89ed3f678ba31b1c86d0fe13f6b1e8566c3e78292e |
| PL2-TT38-9947.pdf | 8808217 | 454ad108280159d4b041753efef0e248a989be02b26f8d1076eea19c42dd44fb |
| PL3-TT38-9947.pdf | 4084240 | 8249a4e999c23522b6b26376a262b98ca24196ecb066490dc98e107b35b23c3b |
| PL4-TT38-9947.pdf | 4511823 | c64e09f7d03d80b7d918112244a7bd174182df723e9876b7e697cb86141aeb08 |
| PL5-TT38-9947.pdf | 3021040 | 0a70b321b6bbde0187d4a62b412e160580bd8b82187f084fe9e32238d819a493 |
| PL6-TT38-9947.pdf | 3761613 | b440641b2a71edb72cca419ad38e67ea91e9697edf3603d6f600b890c6c61df8 |
| PL7-TT38-9947.pdf | 2366666 | de6c99f53053abf453b1dcf20e4790f92b3d79f5cd22e621fe2ddfe0fb6672d4 |
| PL8-TT38-9947.pdf | 1006971 | 74738c35c1da28e78cf78903c280efb69d287295c7f88c49b70f75c3d0d9fbbf |

## Excluded legacy sources

`source_vbhn36/` and the seven `Thong tu 12.2021...pdf` files are **not build inputs**. They remain only as historical files unless explicitly deleted in a separate cleanup.
