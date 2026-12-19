# Kenrori Localize | Hướng dẫn tiếp quản

Tên sản phẩm mới là **Kenrori Localize**. Bộ cài bản dịch dự kiến mang tên **Kenrori Localize Patcher**. Repo đích kenrori/Kenrori-Localize. Giữ, lịch sử Git, lệnh kenrorigt, thư mục .kenrorigt và khả năng mở dự án Python trong giai đoạn chuyển đổi. Đích đã chốt là Rust + Tauri 2.

## Bắt đầu mỗi nhiệm vụ

1. Đọc [hồ sơ tiếp quản](docs/localize/README.md), [kiến trúc](docs/localize/ARCHITECTURE.md), [kiểm thử](docs/localize/ACCEPTANCE.md) và [lộ trình](docs/localize/ROADMAP.md). Đối chiếu với HEAD và các hướng dẫn trong thư mục đang sửa. Phân biệt hiện trạng và đề xuất.
2. Xem git status, bảo toàn thay đổi của người khác. Chạy tuần tự P0a đến R8 theo docs/localize/PROMPTS.md trên một nhánh tích hợp, từng mốc có commit kiểm thử riêng. Chỉ chuyển mốc khi PASSED. Không cần chờ merge giữa các mốc. Không tự merge, thay release workflow, tăng phiên bản, tạo tag hay phát hành nếu nhiệm vụ không yêu cầu.
3. Phản hồi bằng tiếng Việt. Ghi rõ giới hạn đã kiểm thử, file thay đổi, lệnh và kết quả, cách hoàn tác, việc tiếp theo. Cập nhật trạng thái trong ROADMAP bằng bằng chứng thực tế. Không đánh dấu đạt nếu môi trường thiếu công cụ.

## Nguyên tắc bắt buộc của sản phẩm

- Mặc định ngoại tuyến, một người làm nhiều dự án. Không tài khoản, thành viên, webhook hay phụ thuộc website Kenrori. AI là tùy chọn. Dùng dữ liệu giả cho CI. Không commit game, save, bản dịch riêng, API key hoặc log nhạy cảm.
- Chỉ thao tác trên fixture hoặc bản sao được chỉ định. Không chạy EXE, kịch bản hay plugin lấy từ game trong bước phân tích. Tách quyền đọc, lập kế hoạch và ghi. Không cho frontend thực thi lệnh tùy ý.
- Không nhận dạng dự án bằng tên thư mục. Không tự chuyển bản dịch chỉ dựa vào ID, số dòng hay câu giống nhau. Câu đổi số, biến, người nói hoặc ngữ cảnh phải được xem lại.
- Không xóa thư mục dùng chung, không quét *.bak để khôi phục hàng loạt. Khi thiếu chứng cứ nguồn gốc file hoặc gặp thay đổi bên ngoài, dừng thao tác ghi và báo xung đột. Không đụng save.
- Giữ Python làm chuẩn đối chiếu phần đúng. Không sao chép lỗi cũ sang Rust. Giữ đường quay lại cho dữ liệu cũ. Không thêm Rust vào quy trình đóng gói Python cũ theo mặc định.
- Kiểm tra giấy phép tại phiên bản phụ thuộc định dùng. Chưa chốt giấy phép toàn dự án. Không tự cấp phép lại mã bên thứ ba.

## Kiểm tra

Python hiện hữu dùng python -m pytest -q trong môi trường tách biệt có đủ phụ thuộc theo pyproject.toml và workflow. Các lệnh Rust/JS chỉ áp dụng sau khi tạo workspace tương ứng. Khi có Cargo workspace, chạy cargo fmt --all -- --check, cargo clippy --workspace --all-targets -- -D warnings và cargo test --workspace tại gốc workspace. Ghi rõ nếu chỉ chạy được core. Với UI, chạy kiểm tra kiểu, test, build và thao tác thật trên màn hình đã thay đổi. Phân biệt chạy trình duyệt với bản Windows đóng gói.
