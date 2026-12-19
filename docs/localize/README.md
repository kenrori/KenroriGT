# Kenrori Localize · Hồ sơ tiếp quản

Mốc khảo sát [Python 0.3.1](../../). Đối chiếu lại khi nhánh cơ sở thay đổi. Đây là kế hoạch chuyển đổi, chưa có ứng dụng Rust hay bộ cài mới trong thay đổi tài liệu này.

**Bắt đầu** bằng [AGENTS.md](../../AGENTS.md), sau đó dùng một prompt chạy tuần tự P0a đến R8 trong [PROMPTS.md](PROMPTS.md). Xem [ROADMAP.md](ROADMAP.md) để biết thứ tự, [ARCHITECTURE.md](ARCHITECTURE.md) cho hợp đồng dữ liệu và [ACCEPTANCE.md](ACCEPTANCE.md) cho điều kiện nghiệm thu.

## Người dùng và mục tiêu

Một dịch giả Việt Nam quản lý nhiều game. Mở lại đúng file và câu đang sửa, kiểm tra thuật ngữ và font, chuyển bản dịch sang build mới, phát hành patch có thể gỡ an toàn. Ưu tiên Windows. Web/Android dùng để biên tập gói dự án trao đổi sau này. Dùng miễn phí khi dịch thủ công. Không bắt buộc API hay máy chủ.

## Bản đồ mã nguồn ở mốc khảo sát

| Phần đang có | Việc cần giữ hoặc kiểm tra |
|---|---|
| [engines.py](../../kenrorigt/engines.py) và [structure.py](../../kenrorigt/structure.py) | Dấu hiệu, bằng chứng, độ tin cậy, root thực. Phân biệt nhận diện với khả năng xuất patch. |
| [project.py](../../kenrorigt/project.py) | Project JSON và Entry có id/file/text/translation/speaker/kind/loc. Giữ khả năng nhập CSV cũ có kiểm tra nguyên văn. |
| [ui/server.py](../../kenrorigt/ui/server.py) | api_extract, api_projects, api_save_entry, tác vụ dịch nền. Tách identity khỏi slug và ngăn ghi đè bản sửa tay. |
| [extractors](../../kenrorigt/extractors/) | RPG Maker MV/MZ, Ren’Py, TyranoScript, Unity. Kiểm tra từng đường extract/inject/remove/patch_files riêng. |
| [translators.py](../../kenrorigt/translators.py) | Mask/unmask, cache, glossary, nhà cung cấp. Cách ly theo dự án, ngữ cảnh, model và phiên bản từ điển. |
| [cli.py](../../kenrorigt/cli.py) và screen/ | Duy trì CLI, OCR và overlay cũ. Hoãn chuyển các tiện ích này cho đến khi quy trình dịch file ổn định. |
| [build.yml](../../.github/workflows/build.yml) | Test Python, build Windows, kiểm tra giao diện theo thương hiệu Python cũ. Push main có thể phát hành nếu chưa có release tương ứng. Tách CI thử nghiệm khỏi release. |

## Quy ước giao diện

Thư viện dự án là màn hình đầu. Tìm, ghim, mở tiếp, lưu trữ, hiển thị tên, engine, bản game, bản Việt hóa, lần mở và cảnh báo. Trong dự án có cây file, biên tập, thuật ngữ, font, QA, cập nhật và phát hành. Không có thành viên hay phân công. Dùng chủ đề tối mặc định, tùy chọn sáng. Tím cho dịch, xanh cho duyệt, luôn kèm số và nhãn.

Tính theo số câu cần dịch, loại câu bỏ qua. Cộng tử số và mẫu số trước khi tính % ở cấp thư mục và dự án. Không lấy trung bình % file. Mẫu số 0 hiển thị “Không có câu cần dịch”. Bản nháp AI hợp lệ có thể tính đã dịch nhưng chưa duyệt. Bản dịch cũ cần kiểm tra không tính đã dịch cho build mới. Hiển thị QA độc lập với tiến độ.

Bản demo UI trước đây dùng dữ liệu mẫu. Không đưa địa chỉ demo riêng, tên người dùng thật hay dữ liệu game vào repo. Tạo fixture tự viết cho ảnh chụp và kiểm thử.
