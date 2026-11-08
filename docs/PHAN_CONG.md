# Phân công & Lịch làm việc — Griductive Solver

**Deadline:** 23:59 CN 29/11/2026 · **Mục tiêu nộp:** T7 28/11/2026 · **Dự phòng:** CN 29/11

## Phân công

| Thành viên | Code | Báo cáo / Video |
|---|---|---|
| **Phan Chí Cao** (24120026, leader) | Kiến trúc tổng; định dạng JSON của puzzle, kiểu `Clue`/`Region`, trạng thái công khai; `GameEngine` và giao thức lật thẻ; tích hợp, review | Phát biểu bài toán (biến, ngữ nghĩa clue, KB, reveal protocol); phân công + % đóng góp; ghép báo cáo; đóng gói nộp bài |
| **Võ Phùng Nhật Long** (24120088) | Encoder: ánh xạ biến, kiểm tra tham số clue và vùng, CNF cho 6 loại clue và 2 extension (parity, so sánh số criminal giữa hai vùng); evaluator độc lập với CNF | Dẫn xuất CNF cho clue nhị phân và clue đếm; mô tả 2 extension |
| **Hoàng Trọng Nghĩa** (24120103) | DPLL (unit propagation, phát hiện xung đột, backtracking, thống kê); kiểm tra nghiệm duy nhất; `benchmark` xuất CSV | Mô tả DPLL và kiểm tra nghiệm duy nhất; bảng, biểu đồ, nhận xét thực nghiệm |
| **Lâm Duy Minh** (24120091) | `LogicAgent`: phân loại, vòng suy diễn, trace, Hint; bộ puzzle 3×3, 4×4, 5×5 và script kiểm tra puzzle | Mô tả entailment và vòng suy diễn; trường hợp lỗi và hạn chế |
| **Trần Văn Đức** (24120042) | Web GUI: API Flask, giao diện thẻ tự thiết kế, gọi verdict, highlight clue, Load/Restart/Hint/Auto Solve; `main.py`, `README.md` | Quay + dựng video (phụ đề/thuyết minh), upload Google Drive |

## Lịch

### Giai đoạn 1 — Nền móng (09/11 – 14/11)

| Hạn | Ai | Việc |
|---|---|---|
| **T3 10/11** | **Cao** | Chốt JSON, kiểu dữ liệu, định dạng CNF, API của solver (**mốc chặn**) |
| T5 12/11 | Nghĩa | DPLL chạy đúng, có thống kê và test |
| T5 12/11 | Long | CNF cho 6 loại clue, evaluator, kiểm tra tham số |
| T7 14/11 | Cao | `GameEngine` hoàn chỉnh |
| T7 14/11 | Minh | Vòng suy diễn chạy trên vài puzzle 3×3 viết tay |
| T7 14/11 | Đức | Khung web: hiện lưới và thẻ từ puzzle mẫu |

### Giai đoạn 2 — Hoàn thiện tính năng (15/11 – 22/11)

| Hạn | Ai | Việc |
|---|---|---|
| T3 17/11 | Long | 2 extension |
| T3 17/11 | Nghĩa | Kiểm tra nghiệm duy nhất, khung benchmark |
| T4 18/11 | Minh | Trace và Hint |
| T6 20/11 | Minh | Đủ bộ puzzle, tất cả qua kiểm tra nghiệm duy nhất và chạy thử không đoán |
| T6 20/11 | Đức | Đủ tính năng GUI |
| **CN 22/11** | **Cả nhóm** | **Đóng băng tính năng**: sau mốc này chỉ sửa lỗi |

### Giai đoạn 3 — Thực nghiệm, báo cáo, video (23/11 – 29/11)

| Hạn | Ai | Việc |
|---|---|---|
| T3 24/11 | Nghĩa | Chạy benchmark, xong bảng và biểu đồ |
| T4 25/11 | Mọi người | Nộp phần báo cáo của mình cho Cao |
| T4 25/11 | Đức | Quay video thô |
| T5 26/11 | Cao | Ghép báo cáo hoàn chỉnh |
| T5 26/11 | Đức | Dựng video, phụ đề, upload Google Drive |
| T6 27/11 | Cả nhóm | Đọc chéo báo cáo, chạy thử từ máy sạch, mở link Drive bằng tab ẩn danh |
| **T7 28/11** | **Cao** | Đóng gói + **nộp bài** |
| CN 29/11 | | Dự phòng, hạn cuối 23:59 |

## % đóng góp

Điểm cá nhân = điểm nhóm × % đóng góp, nên % phải công bằng và chính xác. Nhóm chốt % dựa trên PR và commit thực tế, ghi vào báo cáo.

## Nộp bài

`24120026_24120042_24120088_24120103_24120091.zip`

```
24120026_24120042_24120088_24120103_24120091/
├── Source/       (main.py, README.md, requirements.txt, ...)
└── Report.pdf    (có link video Google Drive)
```

Video 5–10 phút, có thuyết minh hoặc phụ đề. Đề **không** nhận link YouTube. Nếu file nén lớn hơn 20MB thì upload Google Drive và gửi link.

Mỗi người phải hiểu toàn bộ dự án, vì giảng viên có thể gọi vấn đáp ngẫu nhiên.
