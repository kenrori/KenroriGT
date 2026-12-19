# Kenrori Localize

Bản thử nghiệm thư viện Windows x64 dùng Rust, SQLite và Tauri 2. Xem [hướng dẫn chạy](apps/desktop/README.md) và [kết quả kiểm thử](docs/localize/STATUS.md). Chưa phát hành bản mới. Bộ cài bản dịch **Kenrori Localize Patcher** nằm trong lộ trình R7.

## Công cụ Python tương thích

1. **Biết game làm bằng engine gì**: gõ **tên game** (tra VNDB + PCGamingWiki) hoặc trỏ tới **thư mục game** (dò dấu hiệu file + chuỗi trong .exe). Hiện nhận diện được 30 engine.
2. **Xem cấu trúc dữ liệu**: cây thư mục, thống kê định dạng, các gói archive lớn, file script có thể chứa lời thoại, hex dump đầu file.
3. **Trích xuất → dịch → chèn lại** cho Ren'Py, RPG Maker MV/MZ, TyranoScript.
4. **Dịch màn hình cho Visual Novel**: một cửa sổ nổi để vừa chơi vừa đọc bản dịch, lấy chữ bằng hook (Textractor/LunaHook, qua clipboard) hoặc bằng OCR.

### Chạy bản thử Python trên Windows

Dùng `kenrori-localize.exe` từ bản dựng thử đã kiểm tra. Các bản phát hành cũ giữ nguyên tên và dữ liệu.

Bản `.exe` hỗ trợ dịch bằng mọi dịch vụ trong bảng bên dưới; cửa sổ dịch nổi; OCR của Windows (`winocr`) và AI đọc ảnh. Hai OCR nặng là manga-ocr và RapidOCR không có trong bản `.exe`; nếu cần, hãy dùng bản cài bằng Python bên dưới.

Có thể dùng lệnh ngay trong cmd, ví dụ `kenrori-localize.exe scan "D:\Games\MyVN"`. Nhật ký lỗi được ghi ở `%USERPROFILE%\.kenrorigt\kenrori-localize.log`.

## Cài bằng Python (cho người phát triển)

```bat
:: Mở thư mục chứa pyproject.toml
pip install -e .[claude,screen,desktop]
:: OCR: chọn MỘT trong các gói sau
pip install winocr            :: dùng OCR có sẵn của Windows (cần cài gói ngôn ngữ Nhật trong Settings)
pip install manga-ocr         :: chính xác nhất cho tiếng Nhật (nặng, cần torch)
pip install rapidocr-onnxruntime
```

## Chọn dịch vụ dịch

Kenrori Localize dùng được nhiều AI và máy dịch. Chọn trong **Cài đặt** của giao diện, hoặc dùng `--backend` ở dòng lệnh (`kenrori-localize providers` để xem danh sách).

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
kenrori-localize models --backend gemini                         :: liệt kê model (cần key)
kenrori-localize translate game.json --backend openai --model gpt-5
kenrori-localize translate game.json --backend ollama --model qwen2.5:14b
kenrori-localize translate game.json --backend custom --base-url https://example.com/v1 --model ten-model
```

Bản dịch được cache riêng theo dịch vụ + model, nên đổi model sẽ dịch lại từ đầu thay vì lấy bản cũ.
AI (Claude, GPT, Gemini…) dịch theo lô kèm tên nhân vật và vài câu trước để giữ mạch và xưng hô; máy dịch (DeepL, Google) dịch từng câu, không hiểu ngữ cảnh.

## Giao diện đồ hoạ

```bat
kenrori-localize ui          :: hoặc chỉ gõ: kenrori-localize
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
kenrori-localize scan "Steins;Gate"                 :: theo tên
kenrori-localize scan "D:\Games\MyVN"               :: theo thư mục: engine + cấu trúc + gợi ý cách dịch
kenrori-localize tree "D:\Games\MyVN" --depth 3     :: chỉ xem cấu trúc
kenrori-localize peek "D:\Games\MyVN\data.xp3"      :: xem đầu file, đoán định dạng
kenrori-localize engines                            :: danh sách engine hỗ trợ
```

Kết quả cho biết engine, bằng chứng, độ tin cậy, **cách dịch phù hợp** (sửa file / plugin / hook / OCR), công cụ nên dùng. Nếu là Visual Novel, công cụ sẽ gợi ý dùng chế độ dịch màn hình.

### 2. Dịch file game (Ren'Py, RPG Maker MV/MZ, Tyrano, Unity)

```bat
kenrori-localize extract "D:\Games\MyGame" -o mygame.json --from ja --to vi
kenrori-localize translate mygame.json --backend claude --glossary names.json --limit 50   :: thử 50 câu trước
kenrori-localize translate mygame.json --backend claude                                     :: dịch hết (lưu sau mỗi lô)
kenrori-localize export mygame.json mygame.csv      :: hiệu đính bằng Excel / Google Sheets
kenrori-localize import mygame.json mygame.csv
kenrori-localize inject mygame.json --wrap 50       :: RPG Maker: ngắt dòng 50 ký tự
kenrori-localize patch mygame.json mygame_vi.zip    :: đóng gói bản dịch thành patch để chia sẻ
kenrori-localize inject mygame.json --font C:\Windows\Fonts\arial.ttf   :: Ren'Py: thay font có dấu tiếng Việt
kenrori-localize remove mygame.json                 :: gỡ bản dịch, game về đúng bản gốc
```

**Bản dịch có đè lên bản gốc không?** Không với Ren'Py, RPG Maker MV/MZ và Unity:

| Engine | Cách chèn | File gốc |
|---|---|---|
| Ren'Py | Thêm một file riêng `game/zz_kenrorigt_vi.rpy` (bảng tra gắn vào `config.say_menu_text_filter` và `config.replace_text`), và font nếu bạn chọn | Giữ nguyên |
| RPG Maker MV/MZ | Ghi các file đã dịch vào `data_vi/` cạnh `data/`, thêm plugin `js/plugins/KenroriGT_vi.js` để game đọc bản dịch từ `data_vi/`, và thêm một dòng đăng ký plugin vào `js/plugins.js` | `data/` giữ nguyên |
| Unity | Ghi `BepInEx/Translation/vi/Text/KenroriGT.txt`; plugin XUnity.AutoTranslator thay chữ khi game hiển thị | Giữ nguyên |
| TyranoScript | Ghi vào chính file `.ks` (Tyrano không nạp được kịch bản từ thư mục khác) | Sao lưu theo bản game, kiểm tra SHA-256 |

Đóng game trước khi cài, cập nhật hoặc gỡ. Giữ cả dự án JSON và thư mục `~/.kenrorigt/installs` trên máy đã cài. Khi gặp xung đột hoặc mất nhật ký, dừng thao tác, sao lưu save và mod, đối chiếu với bản game sạch cùng phiên bản. Tránh dùng lại tệp .bak cũ. Gỡ bản Tyrano trước khi trích xuất lại. ZIP RPG Maker có hướng dẫn thêm riêng mục plugin vào danh sách hiện tại.

Với mọi engine, `kenrori-localize remove` (hoặc nút *Gỡ bản dịch* trong giao diện) đưa game về đúng bản gốc. Bản dịch vẫn được giữ trong dự án, nên có thể chèn lại bất cứ lúc nào. `kenrori-localize patch` đóng gói chỉ những file của bản dịch thành `.zip`, kèm hướng dẫn cài và gỡ, để chia sẻ cho người khác.

Nếu game Ren'Py chỉ có `.rpa`/`.rpyc`, hãy giải nén bằng unrpa và dịch ngược bằng unrpyc trước. RPG Maker có một nhược điểm nhỏ: muốn chơi bản gốc thì phải tắt plugin, chưa chuyển ngôn ngữ ngay trong game được.

- Mã điều khiển như `\C[2] \N[1] [r] [p] {b} %s` được giữ nguyên.
- `names.json` là bảng thuật ngữ, ví dụ `{"ハロルド": "Harold", "魔王": "Ma Vương"}`.
- Có cache tại `~/.kenrorigt/cache.sqlite`, nên câu đã dịch sẽ không bị dịch (và tính tiền) lại.

### Game Unity: dịch, sửa, soát lỗi rồi ra patch

Unity đóng gói chữ trong file asset nhị phân, nên Kenrori Localize không sửa asset mà dùng plugin [XUnity.AutoTranslator](https://github.com/bbepis/XUnity.AutoTranslator) (chạy trên BepInEx) để thay chữ lúc game hiển thị. Trong giao diện, mở game Unity ở bước *Dịch file* sẽ thấy ba bước:

1. **Cài plugin vào game**: Kenrori Localize tự nhận game là Mono hay IL2CPP, 64 hay 32 bit, rồi tải đúng bản BepInEx (5 cho Mono, 6 bleeding edge cho IL2CPP) và XUnity.AutoTranslator. Chỉ thêm file mới, không đè file nào của game.
2. **Ghi chữ khi chơi**: bật lên rồi chơi game. Mỗi câu hiện trên màn hình được gửi về Kenrori Localize, dịch bằng dịch vụ bạn chọn, hiện luôn trong game và thêm vào danh sách để soát. Câu bạn đã sửa sẽ được dùng ngay cho những lần sau.
3. **Soát lỗi rồi bấm *Chèn vào game***: bản đã soát được ghi vào `KenroriGT.txt` và thay cho bản dịch tự động. Trong game, <kbd>Alt</kbd>+<kbd>R</kbd> nạp lại bản dịch, <kbd>Alt</kbd>+<kbd>T</kbd> chuyển qua lại câu gốc để so.

Ngoài chữ ghi được khi chơi, bước *Trích xuất* còn dò sẵn các câu tiếng Nhật/Trung/Hàn trong asset (file `.assets`, TextAsset như kịch bản Naninovel, CSV, JSON, và `StreamingAssets`), nên bạn có thể dịch trước khi chơi. Bundle nén (`data.unity3d`, AssetBundle) cần gói UnityPy (đã có trong bản `.exe`; bản pip: `pip install -e .[unity]`). Việc dò asset là phỏng đoán: có thể sót câu được ghép lúc chạy, hoặc lẫn vài chuỗi không phải lời thoại; câu nào không hiện trong game thì cũng không ảnh hưởng gì.

*Xuất patch (.zip)* gồm file dịch, cấu hình XUnity chỉ dùng file dịch (không gọi dịch vụ nào), và plugin nếu Kenrori Localize đã cài, kèm SHA256SUMS.txt. Giải nén ra thư mục tạm và đối chiếu trước khi chép từng tệp. Giữ nguyên thư mục BepInEx dùng chung. *Gỡ bản dịch* xoá file dịch, trả lại cấu hình XUnity cũ và gỡ plugin nếu Kenrori Localize đã cài.

```bat
kenrori-localize extract "D:\Games\UnityVN" -o unityvn.json
kenrori-localize unity-plugin "D:\Games\UnityVN"            :: cài BepInEx + XUnity (hoặc --zip a.zip --zip b.zip nếu đã tải sẵn)
kenrori-localize translate unityvn.json --backend gemini
kenrori-localize inject unityvn.json
kenrori-localize patch unityvn.json unityvn_vi.zip
```

### 3. Vừa chơi vừa dịch (Visual Novel)

**Cách A, hook (khuyên dùng, chính xác nhất):**
1. Mở game, mở **Textractor** (hoặc LunaHook), attach vào game, chọn đúng luồng text, bật extension **Copy to Clipboard**.
2. Chạy:
   ```bat
   kenrori-localize screen --mode clipboard --backend claude --from ja --to vi
   ```

**Cách B, OCR (dùng cho mọi game, không cần hook):**
```bat
kenrori-localize screen --mode ocr --ocr winocr --backend claude
kenrori-localize screen --mode ocr --ocr ai --backend gemini        :: AI tự đọc ảnh rồi dịch luôn (Claude, GPT, Gemini, Grok, OpenRouter)
```
Lần đầu chạy, bạn kéo chuột quanh **khung thoại** của game. Công cụ chỉ OCR khi câu đã chạy chữ xong và khác câu trước, nên không gọi dịch liên tục.

Trên overlay có các nút Chọn vùng, Dịch ngay, Tạm dừng, Gốc (bật/tắt câu gốc), A+/A- (cỡ chữ), ✕. Kéo để di chuyển, Esc để thoát. Vị trí, cỡ chữ và vùng chọn được nhớ cho lần sau. Thêm `--log history.txt` để lưu lịch sử thoại.

Lưu ý: đặt overlay **ngoài** vùng khung thoại để nó không bị OCR luôn. Chế độ màn hình mặc định dùng `--effort low` để dịch nhanh.

## Engine hỗ trợ

| Nhóm | Engine |
|---|---|
| Nhận diện + trích xuất/chèn | Ren'Py, RPG Maker MV, RPG Maker MZ, TyranoScript, Unity (qua XUnity.AutoTranslator) |
| Nhận diện + gợi ý công cụ | RPG Maker XP/VX/VX Ace, WOLF RPG, KiriKiri/krkrZ, SiglusEngine, RealLive, NScripter, BGI/Ethornell, CatSystem2, YU-RIS, Artemis, Majiro, QLIE, Softpal, AdvHD, LiveMaker, Light.vn, Unreal, Godot, GameMaker, NW.js/Electron, Construct, Pixel Game Maker MV, SRPG Studio, Smile Game Builder |

Với engine chưa có bộ trích xuất, hãy dùng chế độ dịch màn hình, hoặc công cụ chuyên dụng được gợi ý.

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

Mỗi lần đẩy lên `main`, GitHub Actions chạy test, dựng `kenrori-localize.exe` trên Windows và tự kiểm tra nó (tải file ở mục Artifacts của lần chạy). Muốn ra phiên bản mới thì tăng `__version__` trong `kenrorigt/__init__.py` (và `version` trong `pyproject.toml`) rồi đẩy lên: Actions tự tạo tag `vX.Y.Z` và trang Release kèm `kenrori-localize.exe`. Muốn tự dựng trên Windows:

```bat
pip install pyinstaller . anthropic mss pywebview winocr pytesseract
python packaging/make_version.py
pyinstaller packaging/kenrori-localize.spec --noconfirm --clean
```

## Chạy test

```bash
pip install pytest && python -m pytest -q
```

Chỉ dùng công cụ cho game bạn sở hữu, và tôn trọng điều khoản của nhà phát hành khi phân phối bản dịch (nên phát hành dạng patch, không phát hành kèm dữ liệu game).

### Quản lý nhiều dự án (bản phát triển v0.4)

Dự án dùng UUID riêng, đường dẫn thực, dấu hiệu game, engine và cặp ngôn ngữ. Các bản dịch chưa chắc khớp được lưu trong history. Khi nhập CSV cũ, chỉ thêm --confirm-legacy nếu đã kiểm tra đúng dự án, ngữ cảnh và cặp ngôn ngữ. Hai thư mục cùng tên không còn dùng chung file dự án; nếu tên đã tồn tại, Kenrori Localize tạo ID có hậu tố riêng. Dự án cũ vẫn đọc được và trích xuất lại sẽ giữ bản dịch khi nội dung/người nói không thay đổi. Không tự khôi phục dữ liệu đã bị ghi đè bởi các bản cũ.

Mở **Dịch file → Cấu hình dịch riêng cho game này** để chỉnh văn phong, từ điển, backend và model. Dự án mới lấy văn phong/từ điển từ mặc định lúc tạo. Backend/model bỏ trống sẽ theo cài đặt chung. API key không được sao chép vào dự án. Cache phân biệt dự án, người nói, ngôn ngữ, model và cấu hình; lần đầu sau nâng cấp có thể cần dịch lại các câu chưa lưu vào dự án. Dự án cũ sẽ chụp mặc định hiện tại khi trích xuất lại hoặc bắt đầu dịch lần đầu.

Giao diện hiện vẫn có một tác vụ dịch file và một cầu nối Unity tại một thời điểm; bạn có thể chuyển dự án mà không ghi nhầm các ô dịch sang game khác. Không chạy đồng thời nhiều bản Kenrori Localize trên cùng thư mục dữ liệu. Các tính năng sao lưu, nhân bản dự án, lịch sử chỉnh sửa và hàng đợi song song đầy đủ thuộc các bước tiếp theo.
