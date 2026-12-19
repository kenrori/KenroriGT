# Kiến trúc mục tiêu và hợp đồng dữ liệu

Quyết định đã chốt là Rust + Tauri 2. Bố cục dưới đây là đề xuất để triển khai từng phần. Giữ Python song song tới khi kiểm thử tương đương trên fixture và bản game được phép dùng.

## Ranh giới

- crates/localize-core chứa mô hình, quy tắc tiến độ, QA, so sánh. Không phụ thuộc WebView, runtime Python hay dịch vụ mạng.
- crates/localize-store chịu trách nhiệm SQLite, migration, snapshot và giao dịch. crates/adapters chứa các bộ đọc/ghi riêng theo engine. crates/patcher quản lý kế hoạch thay đổi và hoàn tác. Chỉ tạo crate khi có chức năng thật.
- apps/desktop dùng Tauri 2 + React + TypeScript. UI gọi lệnh hẹp bằng project_id và snapshot_id đã xác thực. Rust giữ đường dẫn gốc được cấp quyền. Chỉ cấp quyền cần cho từng cửa sổ theo [Tauri capabilities](https://v2.tauri.app/security/capabilities/), kiểm tra đầu vào trong từng lệnh. Không để trang từ xa truy cập lệnh cục bộ.
- Đề xuất Windows x64 trước. Không buộc người dùng cài Python để chạy phần mới đã chuyển. Cầu nối Python/.NET chỉ khi thật cần, khai báo phiên bản và lỗi rõ ràng. Web/Android nhận gói bản dịch có schema, ID và revision. Nhập lại khi xung đột phải cho so sánh.
- Dùng lockfile, tài liệu môi trường và CI riêng không phát hành. Đo thời gian mở, tìm kiếm, lưu, RAM và dung lượng gói trên cùng máy trước khi kết luận về hiệu năng.

## Phân biệt các loại định danh

| Đối tượng | Định danh và trách nhiệm |
|---|---|
| Project | UUID bền vững, tên hiển thị, cặp ngôn ngữ, cấu hình. Một game có thể có nhiều dự án. Di chuyển thư mục qua liên kết lại có xác minh. |
| Installation | Gốc cài đặt, nền tảng, store/app ID nếu có, engine và bằng chứng. Cho phép nhiều bản cài. |
| Snapshot | Bản ghi bất biến gồm project, mã bản dựng nếu biết, phiên bản game nếu biết, phiên bản adapter, ngày, danh sách file tương đối, kích thước và SHA-256 nội dung. Không suy phiên bản từ ngày sửa. |
| Segment | Lần xuất hiện cụ thể, snapshot, file, khóa ngữ nghĩa nếu có, vị trí, nguyên văn thô, người nói, loại, ngữ cảnh, token bắt buộc. Không hợp nhất các câu trùng văn bản. |
| Translation | Segment, đích, revision, nguồn thủ công/AI/nhập, trạng thái và lịch sử. QA là tập vấn đề riêng. |
| Release | Phiên bản Việt hóa, snapshot nguồn, nền tảng, build tương thích, checksum, ghi chú, hướng dẫn. |
| Installation journal | Mã lần cài, đường dẫn tương đối, hành động tạo/thay, hash trước/sau, nơi backup theo build và trạng thái từng bước. Lưu riêng trên máy người chơi. |

Lưu ý snapshot metadata không thể thay thế backup byte gốc. Không đóng gói backup vào bản phát hành.

## Nhập dữ liệu cũ

1. Cho xem trước số dự án và câu, báo JSON lỗi, ID trùng, khóa lạ, đường dẫn không còn tồn tại. Không tự ghi vào game dù JSON có trường root.
2. Sao lưu trước migration. Đọc JSON v0.3.1 ở chế độ chỉ đọc. Bảo toàn Unicode, thứ tự, loc, speaker, kind và bản dịch. Lưu ánh xạ legacy ID theo từng dự án. Bản dịch cũ chưa có chứng cứ duyệt chuyển thành nháp.
3. Trong giao dịch SQLite, kiểm tra số lượng và đối chiếu nội dung trước commit. Lần nhập lại cùng nguồn và nội dung phải phát hiện trùng, cho phép tạo bản sao riêng khi được chọn. Nếu lỗi thì rollback. Không xóa dữ liệu Python.
4. Tự lưu theo từng thay đổi với revision mong đợi. Bản AI trả về trễ không được ghi đè sửa tay. Không ghi khóa API vào DB dự án, log hay gói xuất. Ưu tiên kho bí mật hệ điều hành hoặc biến môi trường.

## Quy trình nhận diện và cập nhật

- Quét chỉ đọc, tìm root thực, xếp hạng nhiều engine và nêu bằng chứng. Nếu mơ hồ cho chọn thủ công. Khả năng detect, extract, write, font, patch và remove được báo độc lập. Chưa có adapter ghi thì không hiện nút cài khả dụng.
- So dữ liệu gốc sạch với snapshot trước. Nhận diện file đã bị patch theo nhật ký, không lấy bản đã dịch làm nguồn mới. Nếu chưa xác định được game hoặc trạng thái bản gốc, dừng để người dùng liên kết đúng.
- Câu trùng duy nhất và có khóa ổn định, nguyên văn, ngữ cảnh, token và cặp ngôn ngữ khớp mới được tự kế thừa. Với khóa dựa vị trí, kiểm tra thêm neo lân cận hoặc khóa sự kiện. Mọi trường hợp chưa chắc chỉ được gợi ý. Tách nhóm giữ nguyên, đổi nội dung, mới, chưa rõ và bị loại bỏ. Lưu riêng câu bị loại bỏ.
- Xem trước diff và tổng số. Bốn nhóm đầu phải cộng đúng tổng mới, nhóm loại bỏ tính riêng. Xác nhận tạo snapshot mới trong giao dịch. Cho quay về snapshot trước mà không ghi file game.

## Xuất, cài, cập nhật, gỡ

1. Adapter đọc dữ liệu, lập kế hoạch thay đổi rồi dựng bản thử trong thư mục riêng. Lần đầu chỉ RPG Maker MV/MZ với JSON xác định rõ, bỏ qua script, khóa, plugin lạ. Giữ nguyên file không sửa. Không chép nguyên plugins.js của máy dịch giả lên máy người chơi.
2. Kiểm tra cấu trúc, số và biến theo engine, dấu xuống dòng, mã màu, font, QA và phạm vi được phân phối. Lỗi cấu trúc chặn xuất. Gói có manifest phiên bản, hướng dẫn cài/gỡ theo engine và changelog. Ưu tiên patch khác biệt hoặc tài nguyên dịch riêng.
3. Patcher kiểm tra nền tảng, build, dung lượng, quyền ghi, hash file và đường dẫn. Từ chối đường dẫn tuyệt đối, đi lên thư mục cha, liên kết thoát root, tên trùng sau chuẩn hóa. Kiểm tra toàn bộ trước khi ghi. Không đụng save hay thư mục mod chung.
4. Backup đúng build, xác minh byte, ghi nhật ký bền vững trước thay đổi. Ghi tạm rồi thay nguyên tử từng file, kiểm tra sau ghi. Giả lập gián đoạn giữa các bước, cho phục hồi an toàn. Nếu file đã đổi ngoài dự kiến thì báo xung đột.
5. Cập nhật patch cùng build phải giữ gốc sạch ban đầu. Nếu game đổi build, không khôi phục backup cũ. Khi gỡ chỉ xóa file đã tạo còn khớp hash, phục hồi file đã thay còn khớp trạng thái đã cài và backup đã xác minh. Soạn hướng dẫn cho người chơi cả khi phiên bản không tương thích.
