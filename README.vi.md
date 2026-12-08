# reverse-music

[English](README.md) | **Tiếng Việt**

Skill cho Claude Code: đưa một bài hát (link hoặc file), nó "mổ" bài đó ra xem được làm như thế nào,
rồi viết prompt cho **Suno / Udio** để tạo bài mới cùng phong cách. Làm cho **V-pop** trước hết: đếm
âm tiết, bắt vần và thanh bằng/trắc cho lời tiếng Việt.

```
reverse-music https://www.youtube.com/watch?v=<id>
```

Script đo những gì con số quyết định được, hai mô hình âm thanh mở gọi tên những gì con số không nói
được, Claude đọc kết quả và viết prompt. **Miễn phí: chạy hết trên máy của anh/chị, không tài khoản,
không API key.**

Phỏng theo cách làm của [reverse-video](https://github.com/kelano86/reverse-video) (MIT).

## Xem ví dụ

[**Bài thử có đáp án**](examples/known-answer-song/teardown.md): một bài tổng hợp biết trước tempo,
tông, hợp âm, cấu trúc, mẫu trống, chỗ đổi tông. Skill đo ra đúng hết, và đây là
[bộ prompt Suno / Udio](examples/known-answer-song/prompts.md) viết từ kết quả đo.

![Bản đồ phối khí: các đoạn, vòng hợp âm, nhạc cụ nào chơi ở đâu, độ to, giọng nằm ở nốt nào](examples/known-answer-song/img/arrangement_map.png)

## Nhận được gì

```
teardowns/<nghệ-sĩ-tên-bài>/
  teardown.md   bài phân tích: mỗi nhận định gắn nhãn đo được / nghe được / đọc được / suy luận
  prompts.md    prompt dán thẳng vào Suno / Udio: ô Style, ô Lyrics có thẻ [Verse] [Chorus], ô Exclude
  style.json    cùng nội dung ở dạng dữ liệu
  img/          bản đồ phối khí
  work/         audio, stem, lời chép, số đo thô (giữ riêng: đây là bản thu và lời của người khác)
```

| Đo gì | Bằng gì |
|---|---|
| Tempo, phách, vạch ô nhịp, loại nhịp, tempo có trôi không | librosa + kiểm tra chéo với tiếng snare |
| Tông, tông ứng viên thứ hai, chỗ đổi tông | chroma trên các stem có cao độ |
| Hợp âm từng ô, số La Mã, vòng hợp âm của từng đoạn | so khớp mẫu hợp âm + Viterbi |
| Cấu trúc bài tính theo ô nhịp, đoạn nào lặp lại, đoán tên đoạn | ma trận tự tương đồng + lời lặp lại |
| Mẫu trống kick / snare / hat trên lưới móc kép, swing, chùm ba | tách theo ba dải tần của stem trống |
| Nhạc cụ nào chơi ở đoạn nào, lúc nào vào, chỗ trống ngừng | Demucs (vocals, drums, bass, guitar, piano, other) |
| Quãng giọng, giọng nằm ở đâu trong từng đoạn, điệp khúc lên cao bao nhiêu | pYIN trên stem vocal |
| Lời: số câu, âm tiết mỗi câu, sơ đồ vần, thanh cuối câu, câu hook lặp mấy lần, tỉ lệ tiếng Anh | Whisper (faster-whisper) + phân tích âm tiết tiếng Việt |
| Độ to, dải động, cân bằng tần số, độ rộng stereo, giọng so với ban nhạc | ffmpeg EBU R128 + phổ |
| Thể loại, tâm trạng, tên nhạc cụ, kiểu giọng, kiểu sản xuất | AST (527 lớp AudioSet) + CLAP (nhãn tiếng Anh tự do) |

Đưa 3 đến 5 bài của một nghệ sĩ, nó tách **phong cách** (cái giữ nguyên) khỏi **từng bài** (cái thay đổi).
Đưa lại bản Suno vừa tạo, nó so với bài gốc xem thuộc tính nào đã trúng.

## Cài đặt

Cần [Claude Code](https://claude.com/claude-code). Khoảng 10 phút, lần chạy đầu tải thêm chừng 3 GB model.

**1. Cài các chương trình nó dùng** (bỏ qua cái đã có).

Mac (cần [Homebrew](https://brew.sh)):
```bash
brew install git uv ffmpeg node
```

Windows (PowerShell, từng dòng):
```powershell
winget install Git.Git
winget install astral-sh.uv
winget install Gyan.FFmpeg
winget install OpenJS.NodeJS.LTS
```

Đóng terminal rồi mở lại.

**2. Đặt skill vào thư mục skills của Claude Code.** Chép thư mục `reverse-music` này vào
`~/.claude/skills/reverse-music` (Windows: `%USERPROFILE%\.claude\skills\reverse-music`), rồi mở
terminal trong thư mục đó.

**3. Cài gói Python** (uv tự tải đúng bản Python):
```bash
uv venv --python 3.12 .venv
```
```bash
uv pip install -r scripts/requirements.txt --torch-backend cpu
```

**4. Kiểm tra.** Mac / Linux:
```bash
.venv/bin/python -I scripts/doctor.py
```
Windows:
```powershell
.venv\Scripts\python.exe -I scripts\doctor.py
```
Nó liệt kê thứ còn thiếu kèm lệnh sửa. Thêm `--fetch-models` để tải model ngay.

## Dùng

Mở Claude Code trong thư mục muốn lưu kết quả, rồi nói:

- `reverse-music <link>`: một bài.
- `reverse-music <link> <link> <link>`: phong cách của một nghệ sĩ qua nhiều bài.
- "Viết prompt Suno giống style bài này: <link>, chủ đề là ...".
- "Bản Suno này đã giống bài gốc chưa: <file mp3>".

Một bài 3 đến 4 phút mất khoảng 5 phút trên máy bàn đời mới (thử trên 4 nhân CPU: bài 2:42 đo hết 2,5
phút, nghe thêm 1,5 phút), lâu hơn ở lần đầu vì tải model. File trong máy luôn chạy được:
`reverse-music ~/Downloads/bai-hat.mp3`.

## Chưa làm được

- Ranh giới và tên các đoạn là phỏng đoán đầu tiên; Claude đối chiếu lại với lời. Bài phối dày, intro
  tự do hay bản live dễ lệch một hai ô.
- Tempo có thể bị nhân đôi hoặc chia đôi với bài không có snare rõ.
- Hợp âm chỉ tới hợp âm ba và hợp âm bảy đơn giản; hòa âm jazz ra hợp âm gần nhất.
- Đàn tranh, sáo trúc, synth, dàn dây đều rơi vào stem "other"; gọi tên chúng là việc của mô hình
  nghe, có khi sai.
- Whisper nghe lời hát tiếng Việt còn sai chữ. Số câu và số âm tiết đáng tin hơn từng chữ.
- Mô hình nghe đoán tâm trạng kém (bài thử vui bị chấm "buồn"). Skill dựa vào tông, tempo và lời nhiều hơn.
- Suno / Udio chỉ làm theo prompt một cách tương đối: BPM và tông là gợi ý, đổi tông theo yêu cầu
  hay trượt. Giới hạn ký tự là số người dùng báo lại, không phải số công bố chính thức.
- Mới thử trên một bài tổng hợp có đáp án và một bài country-pop tiếng Anh. **Chưa thử trên bản thu
  V-pop thật.**

## Dùng cho đúng

Học phong cách rồi làm bài của mình: tempo, vòng hợp âm, cấu trúc, cách phối, kiểu vần là thứ học
được; giai điệu, lời, tên bài, tên và giọng nghệ sĩ, sample thì không. Prompt không nêu tên nghệ sĩ,
lời viết mới hoàn toàn (`prompt.py --check` sẽ báo nếu trùng 4 chữ liền với lời gốc), và không tải
bản thu gốc lên tính năng Cover / Extend trừ khi anh/chị có quyền với nó.

## Giấy phép và nguồn

Repo này theo giấy phép MIT. Nó tải và chạy các công cụ, model mở sau; không kèm sẵn cái nào:

| Công cụ / model | Giấy phép |
|---|---|
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | Unlicense |
| [FFmpeg](https://ffmpeg.org) | LGPL / GPL |
| [librosa](https://librosa.org) | ISC |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) và trọng số Whisper medium | MIT |
| [Demucs](https://github.com/adefossez/demucs) (code) | MIT |
| Trọng số Demucs htdemucs_6s | chưa rõ, theo lời tác giả (huấn luyện một phần trên dữ liệu chỉ cho nghiên cứu); ở đây chỉ dùng để đo, trên máy |
| [AST, MIT/ast-finetuned-audioset-10-10-0.4593](https://huggingface.co/MIT/ast-finetuned-audioset-10-10-0.4593) | BSD 3-Clause |
| [CLAP, laion/larger_clap_general](https://huggingface.co/laion/larger_clap_general) | Apache 2.0 |
| PyTorch, Transformers, NumPy, SciPy, Matplotlib, SoundFile | BSD / Apache 2.0 / PSF |
