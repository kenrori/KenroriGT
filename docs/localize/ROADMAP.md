# Lộ trình chuyển đổi

Trạng thái ban đầu của mọi mốc là **chưa triển khai hoặc chưa xác minh**. Đây là mốc công việc, không phải chỉ thị tạo tag. Dùng một nhánh tích hợp, một draft PR nếu có quyền. Ghi bằng chứng từng mốc vào STATUS.md. Tiếp tục ngay trên commit đã kiểm thử khi đạt PASSED, dừng trước mốc kế nếu bị chặn.

| Mốc | Sản phẩm kiểm tra được | Điều kiện sang bước sau |
|---|---|---|
| P0a · Python | Tách danh tính dự án, giữ đóng góp cũ an toàn khi trích xuất và nhập CSV | P0-01, P0-02. Mở lại được JSON cũ. |
| P0b · Python | Gỡ/khôi phục có kiểm tra nguồn gốc cho Tyrano và RPG Maker, sửa hướng dẫn Unity | P0-03 đến 05. Kiểm tra CLI và UI. |
| R1 · Rust | Workspace tối thiểu, core đọc JSON cũ và tính tiến độ, SQLite nhập lại an toàn | M01–02. Rust test độc lập, không sửa dữ liệu Python. |
| R2 · Tauri | Thư viện nhiều dự án, phát hiện engine chỉ đọc, mở cây file và câu song ngữ từ DB | Windows build thử, không đổi đường phát hành cũ. Đối chiếu phát hiện với Python. |
| R3 · Dịch | Sửa và duyệt, tự lưu, tìm, QA, glossary, bộ nhớ theo ngữ cảnh, nhập/xuất dịch ngoài | M02, M04, M07. Dùng đủ khi tắt AI. |
| R4 · Engine | Một game mẫu MV và một MZ đi hết đường trích xuất, dịch, ghi bản thử, mở lại | So kết quả với fixture chuẩn, bảo toàn dữ liệu ngoài phạm vi. |
| R5 · Font | So sánh A/B, TTF/OTF, kiểm tra dấu tiếng Việt, xem khung thoại | M05 và kiểm tra trên bản game mẫu được phép. |
| R6 · Update | Snapshot, phân biệt game/build/patch, so sánh và chuyển bản dịch | M03 và P0-01/02 trên Rust. |
| R7 · Patcher | Xuất patch, hướng dẫn tiếng Việt, cài, sửa, nâng cấp, gỡ Windows | M06 và kiểm thử khôi phục byte trên bản sao độc lập. |
| R8 · Mở rộng | Ren’Py, TyranoScript, Unity theo từng adapter, AI tùy chọn, web/Android trao đổi dự án | Ma trận khả năng riêng từng engine. Không quảng cáo khả năng chưa kiểm thử. |

Mốc ứng viên phát hành đầu tiên là quy trình Windows hoàn chỉnh với ít nhất MV/MZ đã xác nhận. Tạm giữ các engine khác ở Python nếu Rust chưa tương đương. Không xóa Python chỉ vì giao diện mới đã mở được.

## Theo dõi thực hiện

Thêm một dòng sau mỗi nhiệm vụ với mốc, PR, commit được kiểm tra, test, trạng thái và việc kế tiếp. Chỉ gọi là hoàn thành khi có bằng chứng. Tránh sửa hàng loạt phiên bản theo bảng này.

- P0a PASSED · PR #1 · 6a966e4 · 85/85 Python, wheel và Chromium đạt. Tiếp theo P0b. Xem [STATUS](STATUS.md).
- P0b PASSED · PR #1 · b0123fa · 97/97 Python, wheel và Chromium đạt. Tiếp theo R1.
- R1 PASSED · PR #1 · 4dade4f · Rust 5/5, Python 97/97. Tiếp theo R2.
- R2 PASSED · PR #1 · 24c8ef6 · Windows x64 Tauri và Python, SQLite và Chromium đạt. Tiếp theo R3.
