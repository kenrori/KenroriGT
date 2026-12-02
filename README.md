# KenroriGT – Kenrori Game Translation

Công cụ dòng lệnh (Python) để:

1. **Biết game làm bằng engine gì**: gõ **tên game** (tra VNDB + PCGamingWiki) hoặc trỏ tới **thư mục game** (dò dấu hiệu file + chuỗi trong .exe). Hiện nhận diện được 30 engine.
2. **Xem cấu trúc dữ liệu**: cây thư mục, thống kê định dạng, các gói archive lớn, file script có thể chứa lời thoại, hex dump đầu file.
3. **Trích xuất → dịch → chèn lại** cho Ren'Py, RPG Maker MV/MZ, TyranoScript.
4. **Dịch màn hình cho Visual Novel**: một cửa sổ nổi để vừa chơi vừa đọc bản dịch, lấy chữ bằng hook (Textractor/LunaHook, qua clipboard) hoặc bằng OCR.

## Tải về (Windows, không cần cài Python)

1. Vào trang [Releases](https://github.com/kenrori/KenroriGT/releases/latest) và tải **`KenroriGT.exe`**.
2. Bấm đúp để mở. Lần đầu mở mất vài giây.
3. Nếu Windows SmartScreen báo "Windows protected your PC" (do file chưa được ký số), bấm **More info → Run anyway**.

Bản `.exe` đã có sẵn: dịch bằng mọi dịch vụ trong bảng bên dưới; cửa sổ dịch nổi; OCR của Windows (`winocr`) và AI đọc ảnh. Hai OCR nặng là manga-ocr và RapidOCR không có trong bản `.exe`; nếu cần, hãy dùng bản cài bằng Python bên dưới.

Có thể dùng lệnh ngay trong cmd, ví dụ `KenroriGT.exe scan "D:\Games\MyVN"`. Nhật ký lỗi được ghi ở `%USERPROFILE%\.kenrorigt\kenrorigt.log`.

## Cài bằng Python (cho người phát triển)

```bat
cd KenroriGT
pip install -e .[claude,screen,desktop]
:: OCR: chọn MỘT trong các gói sau
pip install winocr            :: dùng OCR có sẵn của Windows (cần cài gói ngôn ngữ Nhật trong Settings)
pip install manga-ocr         :: chính xác nhất cho tiếng Nhật (nặng, cần torch)
pip install rapidocr-onnxruntime
```

## Chọn dịch vụ dịch

KenroriGT dùng được nhiều AI và máy dịch. Chọn trong **Cài đặt** của giao diện, hoặc dùng `--backend` ở dòng lệnh (`kenrorigt providers` để xem danh sách).

| `--backend` | Dịch vụ | Model mặc định | Key (biến môi trường) | AI đọc ảnh |
|---|---|---|---|---|
| `claude` | Claude (Anthropic) | `claude-opus-5-5` | `ANTHROPIC_API_KEY` | có |
| `openai` | ChatGPT (OpenAI) | `gpt-5-mini` | `OPENAI_API_KEY` | có |
| `gemini` | Gemini (Google) | `gemini-2.5-flash` | `GEMINI_API_KEY` | có |
| `deepseek` | DeepSeek | `deepseek-chat` | `DEEPSEEK_API_KEY` | |
| `xai` | Grok (xAI) | `grok-4` | `XAI_API_KEY` | có |
| `mistral` | Mistral | `mistral-large-latest` | `MISTRAL_API_KEY` | |
| `qwen` | Qwen (Alibaba DashScope) | `qwen-plus` | `DASHSCOPE_API_KEY` | |
| `openrouter` | OpenRouter (hàng trăm model) | `openai/gpt-5-mini` | `OPENROUTER_API_KEY` | có |
| `groq` | Groq | `llama-3.3-70b-versatile` | `GROQ_API_KEY` | |
| `custom` | Dịch vụ khác có API kiểu OpenAI | (tự nhập) | `CUSTOM_API_KEY` (nếu cần) | |
| `deepl` | DeepL (máy dịch) | | `DEEPL_AUTH_KEY` | |
| `google` | Google Dịch (miễn phí, không chính thức) | | không cần | |
| `ollama` | Ollama (chạy trên máy) | `qwen2.5:7b` | không cần | |
| `lmstudio` | LM Studio (chạy trên máy) | (model đang mở) | không cần | |

Tên model trong bảng chỉ là gợi ý và có thể đã cũ: trong Cài đặt bấm **Tải danh sách model** để lấy danh sách mới nhất từ dịch vụ, rồi **Lưu và dịch thử một câu** để kiểm tra key và model.

```bat
kenrorigt models --backend gemini                         :: liệt kê model (cần key)
kenrorigt translate game.json --backend openai --model gpt-5
kenrorigt translate game.json --backend ollama --model qwen2.5:14b
kenrorigt translate game.json --backend custom --base-url https://example.com/v1 --model ten-model
```

Bản dịch được cache riêng theo dịch vụ + model, nên đổi model sẽ dịch lại từ đầu thay vì lấy bản cũ.
AI (Claude, GPT, Gemini…) dịch theo lô kèm tên nhân vật và vài câu trước để giữ mạch và xưng hô; máy dịch (DeepL, Google) dịch từng câu, không hiểu ngữ cảnh.

## Giao diện đồ hoạ

```bat
kenrorigt ui          :: hoặc chỉ gõ: kenrorigt
```

Giao diện mở trong cửa sổ riêng nếu đã cài `pip install pywebview` (gói `.[desktop]`), nếu không thì mở trong trình duyệt. Mọi thứ chạy trên máy bạn, không gửi lên đâu ngoài dịch vụ dịch bạn chọn.

- **1. Nhận diện**: gõ tên game hoặc bấm *Chọn thư mục…*, rồi bấm *Kiểm tra*. Bạn sẽ thấy engine, độ tin cậy, cấu trúc thư mục, và nút cho bước tiếp theo.
- **2. Dịch file**: xem từng câu gốc bên cạnh bản dịch, sửa tay (tự lưu khi rời ô), lọc theo loại hoặc chưa dịch, *Dịch thử 20 câu*, *Dịch phần còn lại*, *Chèn vào game*, *Xuất patch (.zip)*, *Gỡ bản dịch*.
- **3. Chơi & dịch**: chọn hook chữ hoặc đọc màn hình, rồi bấm *Mở cửa sổ dịch*.
- **Cài đặt**: chọn dịch vụ dịch (Claude, ChatGPT, Gemini, DeepSeek, DeepL, Ollama…), key và model riêng cho từng dịch vụ, dịch thử; ngôn ngữ; văn phong; bảng tên riêng.

Cài đặt và các game đã trích xuất được lưu trong `~/.kenrorigt/`. API key nhập trong giao diện được lưu dạng chữ thường trong `~/.kenrorigt/settings.json` (chỉ trên máy bạn, không hiện lại trong giao diện); nếu không muốn, hãy đặt biến môi trường của dịch vụ (bảng trên) thay vào đó.

## Dùng bằng dòng lệnh

### 1. Game này làm bằng engine gì?

```bat
kenrorigt scan "Steins;Gate"                 :: theo tên
kenrorigt scan "D:\Games\MyVN"               :: theo thư mục: engine + cấu trúc + gợi ý cách dịch
kenrorigt tree "D:\Games\MyVN" --depth 3     :: chỉ xem cấu trúc
kenrorigt peek "D:\Games\MyVN\data.xp3"      :: xem đầu file, đoán định dạng
kenrorigt engines                            :: danh sách engine hỗ trợ
```

Kết quả cho biết engine, bằng chứng, độ tin cậy, **cách dịch phù hợp** (sửa file / plugin / hook / OCR), công cụ nên dùng. Nếu là Visual Novel, công cụ sẽ gợi ý dùng chế độ dịch màn hình.

### 2. Dịch file game (Ren'Py, RPG Maker MV/MZ, Tyrano)

```bat
kenrorigt extract "D:\Games\MyGame" -o mygame.json --from ja --to vi
kenrorigt translate mygame.json --backend claude --glossary names.json --limit 50   :: thử 50 câu trước
kenrorigt translate mygame.json --backend claude                                     :: dịch hết (lưu sau mỗi lô)
kenrorigt export mygame.json mygame.csv      :: hiệu đính bằng Excel / Google Sheets
kenrorigt import mygame.json mygame.csv
kenrorigt inject mygame.json --wrap 50       :: RPG Maker: ngắt dòng 50 ký tự
kenrorigt patch mygame.json mygame_vi.zip    :: đóng gói bản dịch thành patch để chia sẻ
kenrorigt inject mygame.json --font C:\Windows\Fonts\arial.ttf   :: Ren'Py: thay font có dấu tiếng Việt
kenrorigt remove mygame.json                 :: gỡ bản dịch, game về đúng bản gốc
```

**Bản dịch có đè lên bản gốc không?** Không với Ren'Py và RPG Maker MV/MZ:

| Engine | Cách chèn | File gốc |
|---|---|---|
| Ren'Py | Thêm một file riêng `game/zz_kenrorigt_vi.rpy` (bảng tra gắn vào `config.say_menu_text_filter` và `config.replace_text`), và font nếu bạn chọn | Giữ nguyên |
| RPG Maker MV/MZ | Ghi các file đã dịch vào `data_vi/` cạnh `data/`, thêm plugin `js/plugins/KenroriGT_vi.js` để game đọc bản dịch từ `data_vi/`, và thêm một dòng đăng ký plugin vào `js/plugins.js` | `data/` giữ nguyên |
| TyranoScript | Ghi vào chính file `.ks` (Tyrano không nạp được kịch bản từ thư mục khác) | Sao lưu thành `.ks.bak` |

Với mọi engine, `kenrorigt remove` (hoặc nút *Gỡ bản dịch* trong giao diện) đưa game về đúng bản gốc. Bản dịch vẫn được giữ trong dự án, nên có thể chèn lại bất cứ lúc nào. `kenrorigt patch` đóng gói chỉ những file của bản dịch thành `.zip`, kèm hướng dẫn cài và gỡ, để chia sẻ cho người khác.

Nếu game Ren'Py chỉ có `.rpa`/`.rpyc`, hãy giải nén bằng unrpa và dịch ngược bằng unrpyc trước. RPG Maker có một nhược điểm nhỏ: muốn chơi bản gốc thì phải tắt plugin, chưa chuyển ngôn ngữ ngay trong game được.

- Mã điều khiển như `\C[2] \N[1] [r] [p] {b} %s` được giữ nguyên.
- `names.json` là bảng thuật ngữ, ví dụ `{"ハロルド": "Harold", "魔王": "Ma Vương"}`.
- Có cache tại `~/.kenrorigt/cache.sqlite`, nên câu đã dịch sẽ không bị dịch (và tính tiền) lại.

### 3. Vừa chơi vừa dịch (Visual Novel)

**Cách A, hook (khuyên dùng, chính xác nhất):**
1. Mở game, mở **Textractor** (hoặc LunaHook), attach vào game, chọn đúng luồng text, bật extension **Copy to Clipboard**.
2. Chạy:
   ```bat
   kenrorigt screen --mode clipboard --backend claude --from ja --to vi
   ```

**Cách B, OCR (dùng cho mọi game, không cần hook):**
```bat
kenrorigt screen --mode ocr --ocr winocr --backend claude
kenrorigt screen --mode ocr --ocr ai --backend gemini        :: AI tự đọc ảnh rồi dịch luôn (Claude, GPT, Gemini, Grok, OpenRouter)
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
kenrorigt/
  engines.py        dấu vân tay engine + hàm detect()
  lookup.py         tra theo tên (VNDB, PCGamingWiki)
  structure.py      cây thư mục, thống kê, peek
  project.py        file dự án JSON + xuất/nhập CSV
  translators.py    danh sách dịch vụ (Claude, OpenAI, Gemini, DeepL…) + cache + glossary + giữ mã điều khiển
  extractors/       renpy.py, rpgmaker_mv.py, tyrano.py
  screen/           overlay.py (Tk), pipeline.py (phát hiện đổi câu, luồng dịch), ocr.py
  ui/               server.py (API chạy trên máy) + static/ (HTML, CSS, JS)
tests/              pytest
```

Thêm engine mới: thêm một `Engine(...)` vào `engines.py`. Nếu muốn trích xuất được, viết module có `extract(root) -> Project` và `inject(project)` trong `extractors/`, rồi đăng ký vào `extractors/__init__.py`.

## Đóng gói .exe

Mỗi lần đẩy lên `main`, GitHub Actions chạy test, dựng `KenroriGT.exe` trên Windows và tự kiểm tra nó (tải file ở mục Artifacts của lần chạy). Muốn ra phiên bản mới thì tăng `__version__` trong `kenrorigt/__init__.py` (và `version` trong `pyproject.toml`) rồi đẩy lên: Actions tự tạo tag `vX.Y.Z` và trang Release kèm `KenroriGT.exe`. Muốn tự dựng trên Windows:

```bat
pip install pyinstaller . anthropic mss pywebview winocr pytesseract
python packaging/make_version.py
pyinstaller packaging/KenroriGT.spec --noconfirm --clean
```

## Chạy test

```bash
pip install pytest && python -m pytest -q
```

Chỉ dùng công cụ cho game bạn sở hữu, và tôn trọng điều khoản của nhà phát hành khi phân phối bản dịch (nên phát hành dạng patch, không phát hành kèm dữ liệu game).
