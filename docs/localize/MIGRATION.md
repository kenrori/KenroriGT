# Định danh giữ lại trong giai đoạn chuyển đổi

| Tên kỹ thuật | Lý do |
|---|---|
| kenrorigt, kenrorigt.cli, kenrorigt.ui và namespace module | Tương thích pip, import, alias CLI, lệnh con của overlay và PyInstaller. CLI mới dùng kenrori-localize. |
| .kenrorigt, KENRORIGT_HOME, KENRORIGT_LOG, tiền tố .kenrorigt- | Giữ dự án, cấu hình, cache, cài đặt, vị trí log và tệp ghi tạm. Log mặc định mới là kenrori-localize.log. |
| zz_kenrorigt_*, _kenrorigt_* | Nhận diện và duy trì mã Ren’Py đã tạo. |
| KenroriGT_<lang> | Mã đăng ký và tên tệp plugin MV/MZ. Không tạo đăng ký thứ hai. |
| KenroriGT.txt, _KenroriGT_live.txt, kenrorigt_unity.json, .kenrorigt.bak | XUnity và phát hiện bản cài cũ. Chỉ phục hồi khi có nhật ký hiện hành. |
| GT_TOKEN | Tên biến phiên nội bộ của UI Python, không dùng làm nhãn. |
| kenrori/KenroriGT | Remote và URL bằng chứng GitHub đến khi đổi tên cùng ID 1480103059. |

Các kiểm thử giữ nguyên tên tệp tương thích. Tài liệu bàn giao, mốc Git, nội dung lịch sử và các release cũ ghi đúng tên tại thời điểm tạo. Chưa có phiên bản Patcher phát hành.

## Phụ thuộc desktop

Đã xem metadata của phiên bản khóa trong Cargo.lock và package-lock.json. Tauri 2.13.1, tauri-build 2.8.1 và @tauri-apps/api 2.13.0 có lựa chọn MIT hoặc Apache-2.0. rfd 0.15.4, React và React DOM 19.3.1, Vite 7.3.8, Vitest 4.1.12, jsdom 27.4.0 và Testing Library React 16.3.3 dùng MIT. TypeScript 5.9.3 dùng Apache-2.0. lucide-react 0.545.0 dùng ISC và có thông báo MIT cho phần Feather. Cần giữ thông báo khi phân phối, kiểm tra riêng phụ thuộc chuyển tiếp và quyền đối với game. Không cấp giấy phép mới cho repo.
