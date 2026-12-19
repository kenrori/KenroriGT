# Kenrori Localize cho Windows x64

Bản thử của thư viện dự án chạy cục bộ với WebView2. Mở ứng dụng, chọn **Nhập JSON**, chọn một tệp dự án Python từ thư mục projects. Kiểm tra số câu, trường chưa biết và cảnh báo mất thư mục game. Chọn **Nhập dự án** hoặc **Nhập bản sao** nếu cần một UUID độc lập. Chỉ chọn dữ liệu dự án tin cậy, không chọn settings.json. Tệp JSON gốc được giữ nguyên. Giới hạn tệp nhập hiện là 256 MiB.

Tìm theo tên, engine hoặc đường dẫn. Khi hai tên giống nhau, đối chiếu đường dẫn và tám ký tự đầu của UUID. Ghim để ưu tiên hay lưu trữ để ẩn dự án khỏi danh sách chính. Chọn tệp, chọn câu rồi quay lại thư viện. **Mở tiếp** khôi phục lần chọn cuối. Tím là tỷ lệ dịch, xanh là tỷ lệ duyệt. QA ở R2 đếm câu cần xem lại và ký tự NUL. Biểu tượng mặt trời đổi sang giao diện sáng.

**Quét game** mở hộp thoại chọn thư mục. Quét tối đa bốn cấp, 50.000 mục, chỉ nhận diện MV/MZ dựa trên System.json và tệp lõi tương ứng. Không chạy JavaScript trong game. Đường dẫn kết quả trỏ tới thư mục chứa data/ và js/, có thể là www/ bên trong thư mục game. Các khả năng ghi và gỡ ở đây chỉ phản ánh phần Rust.

## Dựng và kiểm tra

Cần Node 24, Rust stable kèm rustfmt và clippy, MSVC Build Tools, Windows SDK và WebView2. Từ gốc repo, dùng PowerShell 7.

```powershell
cd apps/desktop
npm ci
npm run typecheck
npm test
npm run build
cd ../..
cargo fmt --all -- --check
cargo clippy --workspace --all-targets --locked -- -D warnings
cargo test --workspace --locked
cargo build -p kenrori-localize --locked
target/debug/kenrori-localize.exe
```

Trên Linux có thể kiểm thử core và thư viện SQLite. Để thử tương tác bằng Chromium, sau khi dựng giao diện, cài Playwright Python trong venv và cung cấp Chromium. Chạy từ gốc repo.

```sh
cargo build --example fixture --locked
python apps/desktop/test_browser.py
```

Cầu nối kiểm thử gọi Rust qua stdin với SQLite tạm. Bản desktop gọi lệnh Tauri nội bộ. Chỉ Rust mở hộp thoại tệp. Frontend nhận mã phiên xem trước để nhập đúng dữ liệu đã đọc và không thể yêu cầu đọc tệp tùy ý. Thư viện Windows nằm tại `%LOCALAPPDATA%\com.kenrori.localize\library.sqlite`. Đóng ứng dụng trước khi sao lưu thư mục. Khi quay lại, giữ bản sao toàn bộ, dùng DB trước nâng cấp hoặc mở lại JSON bằng công cụ Python.

Workflow desktop-check chỉ chạy thử trên PR, không phát hành. Tham số `--smoke-test` mở DB tạm có một dự án tổng hợp và thoát khi WebView đã nhận danh sách và tiêu đề khớp.
