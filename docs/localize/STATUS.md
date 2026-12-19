# Kenrori Localize • Nhật ký kiểm chứng

Repo 1480103059, main 4a212ce, tài liệu 78a790b, tiếp tục [draft PR #1](https://github.com/kenrori/KenroriGT/pull/1) từ 8d65bc5. GitHub trả 404 cho tên đích và 403 Resource not accessible by integration khi yêu cầu đổi tên tại chỗ. Cần quyền Administration write của kết nối. Giữ nguyên remote, lịch sử và đường phát hành.

|Mốc|Trạng thái|Mã kiểm thử|
|---|---|---|
|P0a|PASSED|6a966e4|
|P0b|PASSED|b0123fa|
|R1|PASSED|4dade4f|
|R2|PASSED|24c8ef6|
|R3|IN_PROGRESS|—|
|R4|TODO|—|
|R5|TODO|—|
|R6|TODO|—|
|R7|TODO|—|
|R8|TODO|—|

Mốc TODO chưa chạy, chưa có dữ liệu hay thay đổi cần hoàn tác. Debian 13 x64, Python 3.12.14 trong venv, KENRORIGT_HOME tạm trước import, chỉ dùng mẫu tổng hợp. Cài bằng `python -m pip install -e '.[claude]' pytest mss`. Mốc cơ sở `python -m pytest -q` đạt 71, trượt 0, bỏ qua 0.

## Kiểm kê P0a

`git grep -ilE 'kenrori[ _-]?(gt|game)'` trên 8d65bc5 cho 24 tệp. Phần công khai cần chuyển ở R2 gồm README, pyproject, packaging (spec, entry, version), build.yml, tiêu đề và thông báo ui, cli, overlay, engines, lookup, mô tả package, ZIP, hướng dẫn gỡ và các kỳ vọng trong tests. Giữ module Python và alias CLI kenrorigt, biến KENRORIGT_HOME/LOG, thư mục .kenrorigt, tệp cũ, mã và tên plugin, manifest, backup, tiền tố file sinh ra cho game cũ. Không đổi lịch sử.

## P0a • P0-01 và P0-02

34fd834 tái hiện 11 lỗi trong 12 ca. Đổi nhánh điều kiện Tyrano cũng tái hiện lỗi kế thừa sai. 6a966e4, cùng môi trường cơ sở, `python -m pytest -q tests/test_identity.py` 14/0/0, `python -m pytest -q` 85/0/0 (đạt/trượt/bỏ qua). `node --check kenrorigt/ui/static/app.js`, `python -m pip wheel --no-deps .` và Chromium headless sửa, rời ô, tải lại bản dịch mẫu đều đạt. Chưa dùng kết quả này làm bằng chứng Windows.

Hai thư mục Game, trùng slug, đổi metadata, ngôn ngữ, người nói, nhãn, số HP, dòng chèn, trùng câu, CSV cũ và mới, JSON cũ, Unity khi chơi. Giữ bản cũ chưa chắc chắn trong history của JSON. Sao lưu JSON trước khi dùng. CSV cũ chỉ nhập với --confirm-legacy sau khi tự đối chiếu game, ngôn ngữ và cảnh. Đổi vị trí cài hoặc metadata nhận dạng có thể tạo dự án riêng. Hoàn tác mã trên nhánh riêng bằng git revert 6a966e4 34fd834, dùng lại bản JSON đã sao lưu.

[CI Windows P0a](https://github.com/kenrori/KenroriGT/actions/runs/50513296139) đạt cả hai tác vụ.

## P0b • P0-03 đến P0-05

2168040 tái hiện 12 lỗi. b0123fa Debian 13, Python 3.12.14, `python -m pytest -q tests/test_installation.py` 12/0/0, `python -m pytest -q` 97/0/0. Kiểm tra cú pháp JS, wheel như P0a, Chromium headless sửa và mở lại, chèn, ZIP rồi gỡ, kiểm tra byte gốc đạt. Mẫu KS BOM + CRLF, CLI hai lần gỡ, thay build, .bak lạ, thiếu/hỏng backup, UI RPG với save và mod, lỗi ghi giữa chừng, Unity plugin ngoài, hướng dẫn SHA-256. Hai kỳ vọng cũ đã thay bằng kiểm tra bảo toàn tệp live Unity và loại plugins.js dùng chung khỏi ZIP.

Nhật ký riêng trong KENRORIGT_HOME/installs, gỡ trước khi đổi phiên bản. Khi mất điện và còn pending.json, dừng để kiểm tra thủ công. Chưa có Patcher R7. Không phân phối ZIP mẫu. Khôi phục mã bằng git revert b0123fa 2168040 sau khi gỡ trên bản sao đã kiểm chứng.

[CI Windows P0b](https://github.com/kenrori/KenroriGT/actions/runs/50513753248) đạt cả hai tác vụ.

## R1 • M01–02

4dade4f Debian 13 x64, Rust 1.100.1, SQLite đóng gói. `cargo fmt --all -- --check`, `cargo clippy --workspace --all-targets -- -D warnings`, `cargo build --workspace --locked` đạt, `cargo test --workspace` 5/0/0, `python -m pytest -q` 97/0/0. JSON mẫu do Project.save ở 4a212ce và b0123fa tạo, mẫu mở rộng Unicode, khóa lạ, ID trùng, thiếu root, nhập lại, sao chép, lỗi DDL và lỗi giữa 2 câu. Kiểm tra byte gốc sau mở lại. Tổng 1/100 cho cả dịch và duyệt, mẫu số 0 trả None. Chỉ nhập bản JSON dự án tin cậy không chứa bí mật. Chưa liên kết game mất root. Thoát ứng dụng, giữ DB và phục hồi bản .bak trước migration nếu cần. Có thể dùng lại Python và JSON nguyên trạng. Hoàn tác mã bằng git revert 4dade4f b08cfa2.

Đối chiếu cargo metadata --locked và Cargo.lock. rusqlite 0.32.1, libsqlite3-sys 0.30.1 (MIT, SQLite public domain), serde 1.0.230, serde_json 1.0.157, sha2 0.10.9, uuid 1.29.3 và tempfile 3.27.0 có lựa chọn MIT hoặc Apache-2.0. Giữ thông báo theo phụ thuộc, kể cả Unicode-3.0, trước khi phân phối.

## R2 • Thư viện Windows x64

8c9bf66 [Windows Tauri](https://github.com/kenrori/KenroriGT/actions/runs/50514726020) và [Python](https://github.com/kenrori/KenroriGT/actions/runs/50514725894) thành công. [EXE thử Tauri](https://github.com/kenrori/KenroriGT/actions/runs/50514726020/artifacts/17320253322) được kiểm tra trên runner Windows với WebView2 và SQLite. SHA-256 của ZIP do Actions báo là 9cc5468124be5b5a5769db521b9933ab36c868cb2e46de8b271c2a0de819f10b. Cloud không tải lại được từ máy chủ lưu ZIP (403). Không dùng kết quả Linux để xác nhận Windows.

e9faae3 Debian 13 x64. Cùng lệnh Rust như R1, 10/0/0, Python 98/0/0. Node 24 trong apps/desktop chạy `npm ci`, `npm run typecheck`, `npm test` 3/0/0, `npm run build`. `cargo build --example fixture --locked` và `python apps/desktop/test_browser.py` đạt trên Chromium với SQLite tạm, cùng tên, nhập bản sao, tìm, ghim, lưu trữ, khôi phục, mở lại, 360/720/1280 px và đổi chủ đề. Đã so với engines.detect_engine của Python trên mẫu MV www và MZ data/www, khớp engine và hai dấu hiệu. Rust nêu thư mục nội dung, Python có thể nêu thư mục cha của www. Đã thử cả hai lệnh CLI --help, xem metadata sau python packaging/make_version.py. Ngoại lệ định danh ở [MIGRATION](MIGRATION.md).

Giới hạn R2 là xem, quét và quản lý thư viện. Chưa ghi game. Trước khi quay lại, đóng ứng dụng, sao lưu thư mục SQLite, chọn bản dự phòng v1 nếu cần, dùng nhánh tại 76e5363 cho mã trước R2.

e9faae3 [CI Windows](https://github.com/kenrori/KenroriGT/actions/runs/50515166741) đạt Rust 9/0/0 (ca liên kết Unix chỉ áp dụng Linux), UI 3/0/0 và EXE WebView2. [Artifact](https://github.com/kenrori/KenroriGT/actions/runs/50515166741/artifacts/17321051148). CI Python 50515166799 lỗi lúc thu thập vì nạp Playwright trước khi có phụ thuộc desktop. 24c8ef6 giữ kiểm thử trình duyệt ở tác vụ desktop, chạy lại trong venv sạch chỉ cài theo CI, 98/0/0. Mã ứng dụng không thay đổi so với e9faae3.

24c8ef6 chạy lại từ npm ci và đủ lệnh trên, Rust 10/0/0, UI 3/0/0, Python 98/0/0 và hai luồng Chromium đạt. [Windows desktop](https://github.com/kenrori/KenroriGT/actions/runs/50515470436) gồm EXE và Chromium trên SQLite tạm, [Windows Python](https://github.com/kenrori/KenroriGT/actions/runs/50515470387) gồm selftest và kiểm tra mở giao diện đều đạt. [Bản Tauri thử](https://github.com/kenrori/KenroriGT/actions/runs/50515470436/artifacts/17321315100) và [bản Python thử](https://github.com/kenrori/KenroriGT/actions/runs/50515470387/artifacts/17321171282) có thời hạn lưu của Actions. Không phải release.
