# gametrans — nhận diện engine & dịch game

Công cụ dòng lệnh (Python) để:

1. **Biết game làm bằng engine gì**: gõ **tên game** (tra VNDB + PCGamingWiki) hoặc trỏ tới **thư mục game** (dò dấu hiệu file + chuỗi trong .exe). Hiện nhận diện được 30 engine.
2. **Xem cấu trúc dữ liệu**: cây thư mục, thống kê định dạng, các gói archive lớn, file script có thể chứa lời thoại, hex dump đầu file.
3. **Trích xuất → dịch → chèn lại** cho Ren'Py, RPG Maker MV/MZ, TyranoScript.
4. **Dịch màn hình cho Visual Novel**: một cửa sổ nổi để vừa chơi vừa đọc bản dịch, lấy chữ bằng hook (Textractor/LunaHook, qua clipboard) hoặc bằng OCR.

## Cài đặt (Windows)

```bat
cd gametrans
pip install -e .[claude,screen,desktop]
:: OCR: chọn MỘT trong các gói sau
pip install winocr            :: dùng OCR có sẵn của Windows (cần cài gói ngôn ngữ Nhật trong Settings)
pip install manga-ocr         :: chính xác nhất cho tiếng Nhật (nặng, cần torch)
pip install rapidocr-onnxruntime
```

Nếu dịch bằng Claude: đặt biến môi trường `ANTHROPIC_API_KEY` (hoặc chạy `ant auth login`).
Không có key thì dùng `--backend google` (miễn phí, không chính thức) hoặc `--backend ollama` (model chạy trên máy).

## Giao diện đồ hoạ

```bat
gametrans ui          :: hoặc chỉ gõ: gametrans
```

Giao diện mở trong cửa sổ riêng nếu đã cài `pip install pywebview` (gói `.[desktop]`), nếu không thì mở trong trình duyệt. Mọi thứ chạy trên máy bạn, không gửi lên đâu ngoài dịch vụ dịch bạn chọn.

- **1. Nhận diện**: gõ tên game hoặc bấm *Chọn thư mục…*, rồi bấm *Kiểm tra*. Bạn sẽ thấy engine, độ tin cậy, cấu trúc thư mục, và nút cho bước tiếp theo.
- **2. Dịch file**: xem từng câu gốc bên cạnh bản dịch, sửa tay (tự lưu khi rời ô), lọc theo loại hoặc chưa dịch, *Dịch thử 20 câu*, *Dịch phần còn lại*, *Chèn vào game*.
- **3. Chơi & dịch**: chọn hook chữ hoặc đọc màn hình, rồi bấm *Mở cửa sổ dịch*.
- **Cài đặt**: chọn Claude, Google Dịch hoặc Ollama; ngôn ngữ; API key; văn phong; bảng tên riêng.

Cài đặt và các game đã trích xuất được lưu trong `~/.gametrans/`. API key nhập trong giao diện được lưu dạng chữ thường trong `~/.gametrans/settings.json`; nếu không muốn, hãy đặt biến môi trường `ANTHROPIC_API_KEY` thay vào đó.

## Dùng bằng dòng lệnh

### 1. Game này làm bằng engine gì?

```bat
gametrans scan "Steins;Gate"                 :: theo tên
gametrans scan "D:\Games\MyVN"               :: theo thư mục: engine + cấu trúc + gợi ý cách dịch
gametrans tree "D:\Games\MyVN" --depth 3     :: chỉ xem cấu trúc
gametrans peek "D:\Games\MyVN\data.xp3"      :: xem đầu file, đoán định dạng
gametrans engines                            :: danh sách engine hỗ trợ
```

Kết quả cho biết engine, bằng chứng, độ tin cậy, **cách dịch phù hợp** (sửa file / plugin / hook / OCR), công cụ nên dùng. Nếu là Visual Novel, công cụ sẽ gợi ý dùng chế độ dịch màn hình.

### 2. Dịch file game (Ren'Py, RPG Maker MV/MZ, Tyrano)

```bat
gametrans extract "D:\Games\MyGame" -o mygame.json --from ja --to vi
gametrans translate mygame.json --backend claude --glossary names.json --limit 50   :: thử 50 câu trước
gametrans translate mygame.json --backend claude                                     :: dịch hết (lưu sau mỗi lô)
gametrans export mygame.json mygame.csv      :: hiệu đính bằng Excel / Google Sheets
gametrans import mygame.json mygame.csv
gametrans inject mygame.json --wrap 50       :: RPG Maker: ngắt dòng 50 ký tự
gametrans inject mygame.json --font C:\Windows\Fonts\arial.ttf   :: Ren'Py: thay font có dấu tiếng Việt
```

- **Ren'Py**: không sửa file gốc. Bản dịch nằm trong `game/zz_gametrans_vi.rpy` (một bảng tra gắn vào `config.say_menu_text_filter` và `config.replace_text`); xoá file đó là về bản gốc. Nếu game chỉ có `.rpa`/`.rpyc`, giải nén bằng unrpa, dịch ngược bằng unrpyc trước.
- **RPG Maker MV/MZ**: các dòng thoại liền nhau được gom thành một câu để dịch có ngữ cảnh, rồi chia lại vào đúng số dòng gốc. File gốc được sao lưu thành `.json.bak` và lần `inject` sau luôn dựa trên bản `.bak`.
- **Tyrano**: sửa trực tiếp `.ks` (đọc được cả Shift-JIS), sao lưu `.ks.bak`.
- Mã điều khiển như `\C[2] \N[1] [r] [p] {b} %s` được giữ nguyên.
- `names.json` là bảng thuật ngữ, ví dụ `{"ハロルド": "Harold", "魔王": "Ma Vương"}`.
- Có cache tại `~/.gametrans/cache.sqlite`, nên câu đã dịch sẽ không bị dịch (và tính tiền) lại.

### 3. Vừa chơi vừa dịch (Visual Novel)

**Cách A, hook (khuyên dùng, chính xác nhất):**
1. Mở game, mở **Textractor** (hoặc LunaHook), attach vào game, chọn đúng luồng text, bật extension **Copy to Clipboard**.
2. Chạy:
   ```bat
   gametrans screen --mode clipboard --backend claude --from ja --to vi
   ```

**Cách B, OCR (dùng cho mọi game, không cần hook):**
```bat
gametrans screen --mode ocr --ocr winocr --backend claude
gametrans screen --mode ocr --ocr claude --backend claude     :: Claude tự đọc ảnh rồi dịch luôn
```
Lần đầu chạy, bạn kéo chuột quanh **khung thoại** của game. Công cụ chỉ OCR khi câu đã chạy chữ xong và khác câu trước, nên không gọi dịch liên tục.

Trên overlay có các nút Chọn vùng, Dịch ngay, Tạm dừng, Gốc (bật/tắt câu gốc), A+/A- (cỡ chữ), ✕. Kéo để di chuyển, Esc để thoát. Vị trí, cỡ chữ và vùng chọn được nhớ cho lần sau. Thêm `--log history.txt` để lưu lịch sử thoại.

Lưu ý: đặt overlay **ngoài** vùng khung thoại để nó không bị OCR luôn. Chế độ màn hình mặc định dùng `--effort low` để dịch nhanh.

## Engine hỗ trợ

| Nhóm | Engine |
|---|---|
| Nhận diện + trích xuất/chèn | Ren'Py, RPG Maker MV, RPG Maker MZ, TyranoScript |
| Nhận diện + gợi ý công cụ | RPG Maker XP/VX/VX Ace, WOLF RPG, KiriKiri/krkrZ, SiglusEngine, RealLive, NScripter, BGI/Ethornell, CatSystem2, YU-RIS, Artemis, Majiro, QLIE, Softpal, AdvHD, LiveMaker, Light.vn, Unity, Unreal, Godot, GameMaker, NW.js/Electron, Construct, Pixel Game Maker MV, SRPG Studio, Smile Game Builder |

Với engine chưa có bộ trích xuất, hãy dùng chế độ dịch màn hình, hoặc công cụ chuyên dụng được gợi ý (ví dụ Unity thì dùng BepInEx + XUnity.AutoTranslator).

## Cấu trúc mã

```
gametrans/
  engines.py        dấu vân tay engine + hàm detect()
  lookup.py         tra theo tên (VNDB, PCGamingWiki)
  structure.py      cây thư mục, thống kê, peek
  project.py        file dự án JSON + xuất/nhập CSV
  translators.py    Claude / Google / Ollama + cache + glossary + giữ mã điều khiển
  extractors/       renpy.py, rpgmaker_mv.py, tyrano.py
  screen/           overlay.py (Tk), pipeline.py (phát hiện đổi câu, luồng dịch), ocr.py
  ui/               server.py (API chạy trên máy) + static/ (HTML, CSS, JS)
tests/              pytest
```

Thêm engine mới: thêm một `Engine(...)` vào `engines.py`. Nếu muốn trích xuất được, viết module có `extract(root) -> Project` và `inject(project)` trong `extractors/`, rồi đăng ký vào `extractors/__init__.py`.

## Chạy test

```bash
pip install pytest && python -m pytest -q
```

Chỉ dùng công cụ cho game bạn sở hữu, và tôn trọng điều khoản của nhà phát hành khi phân phối bản dịch (nên phát hành dạng patch, không phát hành kèm dữ liệu game).
