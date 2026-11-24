# DPLL, kiểm tra nghiệm duy nhất và thực nghiệm

**Người phụ trách:** Hoàng Trọng Nghĩa — 24120103. Phần báo cáo theo issue #23.

## 1. Thuật toán DPLL

Solver nhận `CNF(num_primary, num_auxiliary, clauses)` theo quy ước DIMACS:
literal $v$ biểu diễn biến đúng, $-v$ biểu diễn biến sai. Biến chính
$1..N^2$ là trạng thái nhân vật theo row-major; biến phụ đứng sau biến chính.
Solver không biết puzzle, thẻ, clue hay đáp án ẩn.

`DpllSolver.solve(cnf, assumptions)` thực hiện các bước sau:

1. Kiểm tra assumptions là literal khác 0, thuộc miền biến của CNF. Tạo các
   unit clause tạm thời cho assumptions, không sửa CNF đầu vào. Trong mỗi
   clause, bỏ literal trùng; bỏ cả clause nếu chứa một literal và phủ định nó.
2. **Unit propagation:** bỏ clause đã đúng; bỏ literal đã sai trong clause còn
   lại. Nếu xuất hiện clause rỗng thì nhánh hiện tại mâu thuẫn. Nếu có clause
   chỉ còn một literal, gán biến theo literal đó và tiếp tục đến điểm cố định.
3. Nếu không còn clause chưa thỏa mãn, trả về SAT. Các biến chưa cần gán được
   điền `False` để model chứa đầy đủ cả biến chính lẫn biến phụ.
4. Nếu vẫn còn clause, chọn biến có mã nhỏ nhất trong các literal còn lại.
   Thử `True` trước rồi `False`. Mỗi nhánh sao chép bảng gán để việc quay lui
   không làm thay đổi bảng gán của nhánh khác.
5. Nếu cả hai nhánh thất bại, trả về UNSAT. Mọi bộ đếm được tạo riêng cho mỗi
   lần `solve`; không dùng trạng thái toàn cục.

Mã giả của phần tìm kiếm, lược bỏ bước chuẩn hóa và thống kê:

```text
SEARCH(clauses, assignment):
    remaining = UNIT_PROPAGATE(clauses, assignment)
    if conflict: return UNSAT
    if remaining is empty: return assignment
    variable = smallest variable in remaining
    for value in [True, False]:
        branch = copy(assignment)
        branch[variable] = value
        result = SEARCH(remaining, branch)
        if result is SAT: return result
    return UNSAT
```

Không dùng thư viện SAT/SMT. Kết quả SAT chỉ cho biết tồn tại một model; nó
không phải bằng chứng để gọi verdict. Agent chứng minh verdict bằng truy vấn
UNSAT với giả định ngược trên KB công khai, rồi gửi verdict qua `GameEngine`.

### Cách đếm thống kê

| Đại lượng | Quy ước trong mã |
|---|---|
| `decisions` | Mỗi lần thử một phép gán do rẽ nhánh; thử cả hai cực thì tính hai lần. |
| `propagations` | Mỗi phép gán mới bị ép bởi unit clause, gồm assumption nếu nó được lan truyền. Không tính unit trùng đã thỏa mãn hay bước điền các biến không dùng. |
| `backtracks` | Mỗi nút có phép gán rẽ nhánh mà unit propagation phát hiện xung đột ngay tại nút đó. Xung đột ở gốc tính 0; không cộng thêm một lần khi hai nhánh con đều UNSAT. |
| `SolverStats.runtime_seconds` | Thời gian một lần `solve`, từ lúc kiểm tra assumptions đến khi có model/UNSAT; dùng `perf_counter`. |

Agent cộng các `SolverStats` do solver trả về. Benchmark không tự định nghĩa
lại bộ đếm và không cộng các lần gọi SAT của judge riêng trong `GameEngine`.
Thống kê này đo công việc tìm kiếm bên trong các truy vấn SAT, không phải số
lần Agent đoán trạng thái: Agent không đoán.

## 2. Kiểm tra nghiệm duy nhất

Đây là công cụ kiểm tra ngoại tuyến, tách biệt với Hint và vòng chơi. Hàm
`check_uniqueness` nhận danh sách `(ô chủ, clue)`, board và trạng thái của
**các thẻ ngửa ban đầu**; không nhận `Puzzle` hay toàn bộ đáp án ẩn.

Encoder chuyển từng clue thành CNF. Clue được xét theo row-major; các dải
biến phụ được dịch để không trùng nhau. Trạng thái ban đầu được thêm thành
unit clause vì người chơi đã nhìn thấy chúng, nên chúng là dữ kiện hợp lệ.
Quy ước này cần thiết cho `puzzle_3x3_02` và `puzzle_4x4_03`: không khẳng định
riêng tập clue đã duy nhất khi bỏ trạng thái các thẻ ngửa ban đầu.

Gọi CNF hoàn chỉnh đó là $F$. Thuật toán gọi DPLL tối đa hai lần:

1. Nếu $F$ UNSAT thì có 0 nghiệm.
2. Nếu $F$ SAT với model $m$, tạo blocking clause chỉ trên biến chính:

   $$B_m = \bigvee_{i=1}^{N^2}
   \begin{cases}
   \neg C_i, & m(C_i)=\mathrm{True},\\
   C_i, & m(C_i)=\mathrm{False}.
   \end{cases}$$

3. Giải $F \land B_m$. Nếu UNSAT thì nghiệm trạng thái nhân vật là duy nhất;
   nếu SAT thì có ít nhất hai nghiệm. `solution_count = 2` nghĩa là ít nhất
   hai, không phải đếm hết toàn bộ nghiệm.

Blocking clause loại đúng phép gán trạng thái đầu tiên. Không chặn theo biến
phụ, vì hai model khác nhau chỉ ở biến phụ vẫn có thể là cùng một lời giải
của puzzle. Hai lần gọi cộng thống kê bằng `SolverStats.__add__`.

Nghiệm duy nhất khi biết tất cả clue chưa đủ chứng minh chơi được từ đầu.
Script `scripts/check_puzzles.py` kiểm tra thêm mọi clue đúng theo evaluator,
nghiệm khớp dữ liệu puzzle và một lượt giải không đoán bằng progressive reveal.
Đáp án ẩn chỉ được dùng trong kiểm tra ngoại tuyến, không đi vào KB của Agent.

## 3. Phương pháp thực nghiệm

Số liệu bên dưới được chạy lại trên `main` tại commit
`6f4b846` (PR #22), sau khi Agent đổi sang **phân loại mọi ô úp ở mỗi bước**.
Mọi bảng và biểu đồ dùng cùng bộ 9 puzzle: 4 bài 3×3, 3 bài 4×4, 2 bài 5×5.
Không trộn số liệu cũ của Agent chỉ tìm ô bị ép đầu tiên với số liệu mới.

Môi trường đo: Intel Core i3-1115G4 @ 3.00 GHz, Linux
`7.2.8-arch1-2` x86_64, glibc 2.44, Python 3.14.7. Phiên bản matplotlib và
thời điểm chính xác được lưu trong metadata của lần chạy.

Mỗi puzzle chạy 10 lần, tuần tự, với timeout 30 giây/lượt; mỗi lượt tạo worker,
Agent và judge mới. Không bỏ lượt khởi động đầu. Các bộ đếm cố định giữa các
lần lặp; thời gian báo trung vị cùng min–max. Đây là 9 puzzle độc lập, không
phải 90 puzzle; min–max không phải khoảng tin cậy.

Số biến và clause đo trên KB công khai được encode cuối cùng, gồm unit cho
mọi trạng thái đã lộ, không gồm assumptions tạm thời. Với lượt SOLVED, tất cả
clue đã lộ. Không đưa số liệu kiểm tra uniqueness vào bộ đếm của vòng giải.

- `worker_seconds`: đọc puzzle, encode, suy diễn và judge, không tính khởi tạo
  tiến trình. Đây là thời gian thực thi hệ thống dùng để so sánh.
- `solver_runtime_seconds`: tổng thời gian các lần gọi DPLL của Agent, không
  tính judge. Đây là thời gian solver dùng để so sánh.
- `runtime_seconds`: thời gian từ phía tiến trình cha, có khởi tạo worker;
  giữ trong CSV thô nhưng **không dùng trong bảng/biểu đồ so sánh**.

Lệnh tái lập, chạy từ `Source/` sau khi kích hoạt venv:

```bash
python scripts/check_puzzles.py
python -m benchmark.report --puzzles puzzles --repeats 10 --timeout 30 --output benchmark/results/final-experiment
python -m benchmark --timeout 0.3 --output benchmark/results/timeout-demo.csv
python -m pytest tests
```

Thư mục output của `benchmark.report` phải mới. CSV thô và metadata được giữ
cục bộ trong `benchmark/results/`, không commit. Metadata lưu phiên bản
Python/OS/Matplotlib, thời điểm, Git HEAD và SHA-256 đầu vào/mã nguồn thực tế.
Ảnh SVG dùng cho báo cáo nằm trong `docs/experiments/` và được tái tạo bằng
script `benchmark/report.py`.

### 3.1. Bảng bộ đếm

Đo lúc 00:02–00:04 ngày **24/11/2026**, UTC+7, matplotlib **3.11.2**.
**90/90 lượt SOLVED**, không lỗi/timeout với ngân sách 30 giây. Script kiểm
tra puzzle báo **9/9 passed**: clue đúng, một nghiệm khớp dữ liệu và giải
được không đoán; 6 puzzle cần rẽ nhánh. Các bộ đếm dưới đây giống nhau trong
cả 10 lượt của mỗi puzzle.

| Puzzle | N | Biến chính | Biến phụ | Clause | SAT calls | Decisions | Propagations | Backtracks | Bước |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| puzzle_3x3_01 | 3 | 9 | 0 | 130 | 72 | 0 | 414 | 0 | 8 |
| puzzle_3x3_02 | 3 | 9 | 0 | 32 | 72 | 0 | 405 | 0 | 8 |
| puzzle_3x3_03 | 3 | 9 | 0 | 30 | 56 | 0 | 345 | 0 | 7 |
| puzzle_3x3_04 | 3 | 9 | 8 | 88 | 56 | 26 | 482 | 2 | 7 |
| puzzle_4x4_01 | 4 | 16 | 11 | 487 | 182 | 274 | 2605 | 9 | 13 |
| puzzle_4x4_02 | 4 | 16 | 9 | 516 | 182 | 606 | 3295 | 60 | 13 |
| puzzle_4x4_03 | 4 | 16 | 12 | 657 | 210 | 325 | 3971 | 16 | 14 |
| puzzle_5x5_01 | 5 | 25 | 12 | 1652 | 506 | 2135 | 10630 | 121 | 22 |
| puzzle_5x5_02 | 5 | 25 | 3 | 2332 | 506 | 1816 | 10156 | 88 | 22 |

Số bước không tính thẻ ngửa ban đầu. Sau PR #22, mỗi bước phân loại tất cả
ô úp bằng hai lần gọi SAT/ô. Nếu ban đầu còn $d$ ô úp và mỗi bước lật đúng
một ô đến khi xong, tổng SAT calls của Agent là
$2(d+(d-1)+\cdots+1)=d(d+1)$. Ví dụ $d=8$ cho 72 calls, $d=22$ cho
506 calls. Vì vậy nhiều calls hơn không tự nó chứng minh mỗi truy vấn khó hơn.

### 3.2. Bảng thời gian

Đơn vị **ms**, dạng **trung vị [min–max]**, mỗi hàng có 10 lượt SOLVED.

| Puzzle | Worker ms | Agent DPLL ms |
|---|---:|---:|
| puzzle_3x3_01 | 11.299 [9.884–21.716] | 4.097 [3.719–7.402] |
| puzzle_3x3_02 | 10.350 [9.276–16.101] | 6.379 [5.554–11.056] |
| puzzle_3x3_03 | 11.246 [8.519–16.209] | 3.215 [2.933–4.363] |
| puzzle_3x3_04 | 20.333 [16.644–31.399] | 13.116 [10.765–21.063] |
| puzzle_4x4_01 | 209.209 [195.867–269.399] | 157.775 [148.095–198.418] |
| puzzle_4x4_02 | 305.350 [292.132–346.564] | 236.610 [224.621–263.379] |
| puzzle_4x4_03 | 560.228 [524.994–868.301] | 442.931 [416.537–702.429] |
| puzzle_5x5_01 | 2259.964 [2030.165–2750.388] | 1891.758 [1737.691–2279.306] |
| puzzle_5x5_02 | 4394.143 [4218.626–5567.261] | 3810.246 [3655.712–4788.444] |

### 3.3. Biểu đồ và nhận xét

![Worker time và thời gian DPLL](experiments/nghia-runtime.svg)

Hình 1. Trung vị thời gian theo từng puzzle, nhóm 3×3, 4×4 và 5×5 theo thứ
tự trên trục ngang. Thanh sai số biểu diễn min–max của 10 lượt.

![Số lần gọi SAT và bộ đếm DPLL](experiments/nghia-search.svg)

Hình 2. SAT calls, decisions, propagations và backtracks; chỉ tính Agent,
không cộng judge. Những bộ đếm bằng 0 không có cột cao hơn đường gốc.

![Clause và biến phụ của KB cuối](experiments/nghia-encoding.svg)

Hình 3. Số clause và biến phụ sau khi giải xong. Biến chính lần lượt là
9, 16 và 25 theo kích thước bàn.

Trong bộ đo này, thời gian worker trung vị tăng từ khoảng **10–20 ms** ở
3×3 lên **209–560 ms** ở 4×4 và **2,26–4,39 giây** ở 5×5. Bàn lớn hơn
có nhiều lượt truy vấn hơn và các KB cuối lớn hơn; đây là quan sát trên
bộ puzzle hiện có, không phải bằng chứng quan hệ nhân quả chỉ theo kích thước.

Ba bài 3×3 đầu có **decisions = backtracks = 0**, nên các truy vấn Agent
được giải bằng unit propagation. Bài 3×3 thứ tư có `PARITY`/`COMPARE`, 8 biến
phụ và cần 26 decisions, 2 backtracks. Ba bài 4×4 và hai bài 5×5 đều dùng
hai extension và cần tìm kiếm. Không tắt extension trên cùng bài để so sánh,
vì làm vậy thay đổi nội dung logic; chưa thể quy toàn bộ chênh lệch thời gian
cho riêng `PARITY` hay `COMPARE`.

`puzzle_5x5_02` ít decisions hơn `puzzle_5x5_01` (1816 so với 2135) nhưng
thời gian DPLL trung vị cao hơn (3810 so với 1892 ms); KB cuối cũng có nhiều
clause hơn (2332 so với 1652). Vì thế chỉ nhìn số decisions không đủ giải
thích thời gian. Chênh lệch worker time và DPLL time còn gồm đọc/encode,
judge và công việc điều phối; không xem chênh lệch đó là riêng thời gian encoder.

### 3.4. Lượt minh họa timeout

Chạy riêng cùng 9 puzzle với **`--timeout 0.3`**, không gộp vào 10 lượt có
ngân sách 30 giây. Kết quả: **5 SOLVED, 4 TIMEOUT**, CSV vẫn có đủ **9 hàng**
và chương trình trả exit code **1** như thiết kế.

| Puzzle | Kết quả | Thẻ đã lộ ở checkpoint | SAT calls ở checkpoint | Bước ở checkpoint |
|---|---|---:|---:|---:|
| puzzle_3x3_01 | SOLVED | 9 | 72 | 8 |
| puzzle_3x3_02 | SOLVED | 9 | 72 | 8 |
| puzzle_3x3_03 | SOLVED | 9 | 56 | 7 |
| puzzle_3x3_04 | SOLVED | 9 | 56 | 7 |
| puzzle_4x4_01 | SOLVED | 16 | 182 | 13 |
| puzzle_4x4_02 | TIMEOUT | 14 | 176 | 11 |
| puzzle_4x4_03 | TIMEOUT | 9 | 154 | 7 |
| puzzle_5x5_01 | TIMEOUT | 6 | 126 | 3 |
| puzzle_5x5_02 | TIMEOUT | 4 | 44 | 1 |

Ngân sách timeout tính từ phía tiến trình cha, **gồm khởi tạo worker**. Thời
gian quan sát của bốn lượt timeout khoảng 0,301–0,302 giây, có thêm chi phí
dừng/dọn tiến trình. Đây không phải runtime giải xong. Những bộ đếm trong
hàng TIMEOUT là cận dưới tại checkpoint hoàn chỉnh cuối; không bao gồm công
việc phát sinh sau checkpoint hoặc truy vấn SAT đang bị ngắt. Không diễn
giải SAT calls ít hơn trong hàng TIMEOUT thành solver nhanh hơn.

Lượt timeout chỉ minh họa cách giữ kết quả không hoàn tất; số bài quá giờ
có thể thay đổi theo máy và tải hệ thống. Không có STUCK/INCONSISTENT/ERROR
trên bộ puzzle hợp lệ trong lần thực nghiệm này; các tình huống đó được
kiểm tra riêng bằng pytest, không gán số liệu thực nghiệm giả cho chúng.

## 4. Giới hạn và phạm vi kết luận

Mã hóa đếm trực tiếp sinh clause theo tổ hợp: AT_MOST $k$ trên $n$ ô dùng
$\binom{n}{k+1}$ clause; AT_LEAST $k$ dùng $\binom{n}{n-k+1}$ clause trong
các trường hợp không tầm thường; EXACTLY kết hợp hai phía. Encoder xử lý
riêng các biên hiển nhiên như AT_LEAST 0 và AT_MOST $n$. Vùng lớn và $k$ ở
giữa có thể tạo rất nhiều clause. Encoder giới hạn **100.000 clause mỗi clue**
và từ chối vượt ngưỡng, thay vì âm thầm tạo công thức quá lớn.

DPLL duyệt đệ quy và sao chép bảng gán; không có watched literals, clause
learning hay heuristic nâng cao. Kết quả của 9 puzzle không xác định độ phức
tạp thực nghiệm cho mọi đầu vào cùng kích thước. Số clause, thứ tự reveal,
vị trí thẻ ngửa và loại clue đều ảnh hưởng chi phí, bên cạnh kích thước bàn.

## 5. Tài liệu đối chiếu và phụ lục dùng AI

- [Đề bài, mục 4.3–4.6](AI%20-%20Project%202.md).
- [Hợp đồng CNF và SAT solver](CORE.md).
- [Cài đặt DPLL](../Source/deduction/logic/dpll.py),
  [uniqueness](../Source/deduction/logic/uniqueness.py),
  [benchmark runner](../Source/benchmark/runner.py),
  [script xuất báo cáo](../Source/benchmark/report.py).

Công cụ AI sử dụng trong phần việc này: Codex, hỗ trợ kiểm tra lịch, xây dựng
script tổng hợp/vẽ biểu đồ bằng matplotlib, viết test, soạn bản nháp nhận xét,
đối chiếu mã nguồn và thực hiện thao tác GitHub theo yêu cầu. Bảng số liệu lấy
từ chương trình chạy thật; không dùng số liệu do mô hình tự suy đoán.

Các prompt chính trong phiên làm việc:

- “check hôm nay Nghĩa có task gì ko”
- “làm task hôm nay cho tôi”
- “tạo PR và merge, rep issue của cpgod36 nx”
- “chuyển sang acc gh pumpowhat”

Việc kiểm tra gồm pytest, script kiểm tra puzzle, lặp benchmark trên bộ hiện
có và lượt timeout nhỏ. Nội dung thuật toán được đối chiếu với mã DPLL và
uniqueness, không thay đổi thuật toán để tạo số liệu thuận lợi.
