# Bài thử có đáp án: bài hát được "mổ" ra sao

Nguồn: bài nhạc tổng hợp từ `tests/make_known_song.py` (không lấy mẫu từ bản thu nào; giọng là máy đọc
tiếng Việt) · 2:42 · đo tháng 12/2026. Vì mọi thông số của bài đều biết trước, ví dụ này cho thấy
skill đo đúng tới đâu. File đáp án: [truth.json](truth.json). Prompt: [prompts.md](prompts.md).

## 1. Đo được so với đáp án

| | Đáp án | Đo được | |
|---|---|---|---|
| Tempo | 96 BPM | 95,7 BPM, đều | đúng |
| Nhịp | 4/4 | 4/4, chia thẳng | đúng |
| Tông | C major | C major (điểm 0,83; cách ứng viên thứ hai 0,10) | đúng |
| Đổi tông | điệp khúc 3 lên một cung (+2 semitone) | chorus 3 tại 2:10, +2, khớp 0,98 | đúng |
| Hợp âm | 64 ô, mỗi ô một hợp âm | 63/63 ô đúng hợp âm ba (4 ô báo F thành Fmaj7) | đúng |
| Cấu trúc | 10 đoạn: I4 V8 P4 C8 V8 P4 C8 B8 C8 O4 | đúng cả 10 ranh giới và 10 tên; outro đo 3 ô thay vì 4 | đúng |
| Trống verse | kick 1-3, snare 2-4, hat móc đơn | `x.......x.......` / `....x.......x...` / `x.x.x.x.x.x.x.x.` | đúng |
| Trống chorus | kick bốn phách, hat móc kép | `x...x...x...x...` / `xxxxxxxxxxxxxxxx` | đúng |
| Trống bridge | half-time, snare phách 3 | `x...............` / `........x.......` | đúng |
| Trống ngừng 1 ô trước chorus | ô 16 và ô 36 | ô 16 và ô 36 | đúng |
| Lời | 26 câu tiếng Việt | 26 câu, độ tin cậy 0,93; sai vài chữ ("phố vắng" nghe thành "phủ phắng") | số câu và số âm tiết đúng |

![Bản đồ phối khí](img/arrangement_map.png)

## 2. Bài này làm từ gì

- **Nhịp độ:** 96 BPM, 4/4, đều suốt bài (đo).
- **Hòa âm:** vòng bốn hợp âm, mỗi ô một hợp âm. Verse I-V-vi-IV, pre-chorus ii-V, chorus IV-V-I-vi,
  bridge vi-iii-IV-V (đo). Điệp khúc cuối lên một cung (đo).
- **Cấu trúc:** vào điệp khúc đầu ở 0:40; điệp khúc chiếm 24/63 ô (đo).
- **Động lực:** chorus to hơn verse 4,5 dB; bridge hạ xuống dưới mức verse (đo).
- **Trống:** verse thưa (kick 1 và 3), chorus dày (kick bốn phách, hat móc kép), bridge half-time;
  cả ban nhạc ngừng một ô trước mỗi chorus (đo).
- **Nhạc cụ:** stem trống, bass và "other" có mặt; guitar, piano gần như trống (đo). Mô hình nghe gọi
  phần "other" là Electric piano 0,26 / Synthesizer 0,12 (AST) và "an organ" 0,24 (CLAP): đúng hướng
  (đàn phím điện tử), không đúng tên.
- **Giọng:** G3 đến Eb4, trung vị C4, "cao (có thể là nữ)" (đo). AST gọi đúng là "Speech 0,72, Speech
  synthesizer 0,18": đây là giọng máy đọc, không phải hát.
- **Lời (hình dạng):** verse 4 câu 7-6-6-5 âm tiết, vần AABB; pre-chorus 2 câu 6-4; chorus 4 câu
  6-6-7-5, hát lại nguyên văn 3 lần; bridge 2 câu 7-7 (đo trên bản chép lời).

## 3. Chỗ mô hình nghe sai

- **Tâm trạng:** CLAP chấm "melancholic and lonely" 0,20 ngang "hopeful and uplifting" 0,20 cho một
  bài giọng trưởng 96 BPM: không dùng được. Tâm trạng trong prompt là suy luận từ tông trưởng, tempo
  và lời.
- **Thể loại:** AST chỉ ra "Music for children" 0,07 (âm thanh tổng hợp đơn giản). CLAP chấm "a
  Vietnamese pop ballad" 0,26 cao nhất nhưng sát các nhãn khác: coi như gợi ý.
