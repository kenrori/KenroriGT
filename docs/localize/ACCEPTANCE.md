# Ma trận nghiệm thu

Mỗi test dùng thư mục tạm mới và KENRORIGT_HOME riêng đặt trước khi import module. Không cần API key, mạng hoặc game thương mại. Các lỗi P0 từng được quan sát trên dữ liệu giả ở mốc Python. Tái hiện lại trên HEAD, không giả định đã sửa. Mỗi lỗi cần cả trường hợp chặn và trường hợp hợp lệ.

| ID | Dữ liệu và thao tác | Điều kiện đạt |
|---|---|---|
| P0-01 | A/Game và B/Game đều có data/scenario/start.ks dòng 1. A dịch Heal 100 HP thành Hồi 100 HP. B có Exit. Trích xuất B rồi mở lại A. | Dự án độc lập, B trống, A còn nguyên, nhập lại A không nhân đôi. Thêm trường hợp hai tên khác nhau cho cùng slug. |
| P0-02 | Cùng dự án, đổi Heal 100 HP thành Heal 150 HP tại cùng ID. Thử nhập CSV cũ, chèn thêm dòng trước, đổi người nói và đổi ngôn ngữ đích. | Không tự áp bản dịch sai. Giữ bản cũ để tham khảo. Câu khớp chắc chắn vẫn giữ. CSV xung đột có báo cáo. |
| P0-03 | TyranoScript, chèn .ks rồi thay file bằng build có Heal 200 HP. Thử chèn lại và gỡ. Thử .bak có sẵn trước lần cài. | Không ghi đè build mới hay dùng .bak không xác định. Cài rồi gỡ bình thường khôi phục đúng byte kể cả BOM, CRLF. |
| P0-04 | RPG Maker với data/System.json, js/plugins.js, data_vi/foreign.json và data/Items.json.bak do nguồn khác tạo. Cài, xuất ZIP, gỡ, gỡ lần nữa. | File bên ngoài và đăng ký plugin khác nguyên vẹn, không lẫn ZIP. Không phục hồi .bak lạ. Gỡ lần hai không làm thay đổi gì. |
| P0-05 | Unity đã có plugin khác, xuất ZIP và đọc hướng dẫn gỡ. | Không hướng dẫn xóa BepInEx dùng chung. Chỉ xử lý file thuộc lần cài đã xác minh. |
| M01 | Import JSON cũ có Unicode, speaker, loc lồng nhau, ID trùng hoặc mất root. Thử lỗi giữa giao dịch. | Có báo cáo, không mất nguồn, không tự sửa game, không tạo dự án nửa chừng. |
| M02 | Hai file 1/1 và 0/99 câu đã dịch, thêm câu bỏ qua. | Tổng 1%, không phải 50%. Duyệt riêng. Không chia cho 0. |
| M03 | Chèn một câu vào giữa hai câu giống nhau ở các nhánh hội thoại khác nhau. | Không tự ghép khi ngữ cảnh mơ hồ. Duyệt diff rồi có thể quay về snapshot trước. |
| M04 | Đưa bản dịch thiếu %s, {0}, mã màu, thay đổi con số hoặc sai cặp thẻ. Chạy vòng nhập/xuất không sửa. | Bắt lỗi theo cú pháp engine, phân biệt cảnh báo và lỗi chặn. Không thay đổi logic, ID hay trường không dịch. |
| M05 | Hai font với tập ký tự khác nhau, cùng câu, cỡ và chiều rộng. Thử chữ hoa, dấu tổ hợp NFC/NFD, câu dài. | Báo ký tự thiếu theo cmap và tràn khung riêng mỗi font. Kết quả mô phỏng tách khỏi xác nhận trong game. |
| M06 | Cài P1, nâng P2 cùng build, sửa ngoài, gỡ, mất điện giả lập, thiếu dung lượng, backup hỏng, sai build. | Không ghi khi xung đột. Khi an toàn gỡ về đúng gốc trước P1. Không thay save hoặc mod. |
| M07 | 10k, 50k, 100k câu. Mở, lọc, sửa, đóng mở, dịch nền trả chậm. | Đo máy/OS, thời gian mở, RAM, độ trễ lưu và tìm. Không mất sửa tay, không tải toàn bộ danh sách vào DOM. |

Mẫu ghi kết quả PR gồm commit, hệ điều hành, fixture, lệnh, số đạt/trượt/bỏ qua, lỗi đã tái hiện trước sửa, kết quả sau sửa, rủi ro còn lại và cách rollback. Không coi mock hoặc kiểm thử Linux là xác nhận đã chạy EXE Windows.
