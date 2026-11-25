# Báo cáo phần Logic Agent, Vòng suy diễn, Trace, Hint và Bộ Puzzle

- **Thành viên phụ trách:** Lâm Duy Minh (MSSV: 24120091)
- **Phạm vi mã nguồn:** `Source/deduction/logic/agent.py`, `Source/puzzles/`, `Source/scripts/check_puzzles.py`, `Source/tests/test_agent.py`, `Source/tests/test_check_puzzles.py`

---

## 1. Phân loại hệ quả logic (Entailment Classification)

### 1.1. Biểu diễn cơ sở tri thức và định nghĩa hình thức

Xét bàn cờ kích thước $n \times n$ gồm $n^2$ nhân vật. Mỗi ô $i$ được gán một biến mệnh đề chính $C_i \in \{\text{True}, \text{False}\}$ với quy ước:
- $C_i = \text{True}$ nghĩa là nhân vật tại ô $i$ là **tội phạm** (`CRIMINAL`).
- $C_i = \text{False}$ nghĩa là nhân vật tại ô $i$ là **người vô tội** (`INNOCENT`).

Tại bước $t$, gọi $\text{Revealed}_t$ là tập hợp các thẻ bài đang lật ngửa (bao gồm các thẻ khởi đầu và các thẻ đã chứng minh thành công ở các bước trước). Cơ sở tri thức công khai $KB_t$ ở dạng chuẩn hội (CNF) là phép hội ($\land$) của hai thành phần:
1. Toàn bộ các mệnh đề CNF mã hóa từ nội dung manh mối (clue) của từng thẻ đang ngửa: $\text{CNF}(\text{clue}(c))$.
2. Mệnh đề đơn (unit clause) $\ell(c)$ khẳng định trạng thái đã biết của chính thẻ $c$, trong đó:
   $$\ell(c) = \begin{cases} C_c & \text{nếu thẻ } c \text{ là CRIMINAL} \\ \neg C_c & \text{nếu thẻ } c \text{ là INNOCENT} \end{cases}$$

Viết gọn lại, cơ sở tri thức công khai tại bước $t$ là:

$$KB_t = \left(\bigwedge_{c \in \text{Revealed}_t} \text{CNF}(\text{clue}(c))\right) \;\land\; \left(\bigwedge_{c \in \text{Revealed}_t} \ell(c)\right)$$

Để kiểm tra xem một ô úp $i$ có bắt buộc là `CRIMINAL` (ký hiệu $KB_t \models C_i$) hay bắt buộc là `INNOCENT` (ký hiệu $KB_t \models \neg C_i$) hay không, ta dùng **chứng minh phản chứng (refutation)**:

- **Kiểm tra $KB_t \models C_i$ (bắt buộc là `CRIMINAL`):**
  - Theo định nghĩa hệ quả logic, $KB_t \models C_i$ nghĩa là **mọi** phép gán (mô hình) làm cho $KB_t$ đúng đều phải gán $C_i = \text{True}$.
  - Điều này tương đương với: **không tồn tại** phép gán nào vừa làm $KB_t$ đúng vừa gán $C_i = \text{False}$ (tức $\neg C_i = \text{True}$).
  - Nói cách khác, công thức $KB_t \land \neg C_i$ không có nghiệm nào thỏa mãn (`UNSAT`):
    $$KB_t \models C_i \iff KB_t \land \neg C_i \text{ là UNSAT}$$

- **Kiểm tra $KB_t \models \neg C_i$ (bắt buộc là `INNOCENT`):**
  - Tương tự, $KB_t \models \neg C_i$ nghĩa là mọi phép gán làm $KB_t$ đúng đều phải gán $C_i = \text{False}$.
  - Điều này tương đương với: không tồn tại phép gán nào vừa làm $KB_t$ đúng vừa gán $C_i = \text{True}$, tức công thức $KB_t \land C_i$ là `UNSAT`:
    $$KB_t \models \neg C_i \iff KB_t \land C_i \text{ là UNSAT}$$

### 1.2. Bốn kết quả phân loại

Trong `LogicAgent.classify_cnf(cnf, var)`, với mỗi biến chính `var`, agent thực hiện đúng **2 truy vấn SAT** bằng bộ giải DPLL với hai giả định đối lập: `assumptions=(-var,)` (giả sử `INNOCENT`, tức $\neg C_i$) và `assumptions=(var,)` (giả sử `CRIMINAL`, tức $C_i$). Bốn tổ hợp kết quả tương ứng với 4 nhãn trong enum `Classification`:

| Kết quả $KB_t \land \neg C_i$ (giả định `INNOCENT`) | Kết quả $KB_t \land C_i$ (giả định `CRIMINAL`) | Nhãn phân loại (`Classification`) | Ý nghĩa logic |
| :--- | :--- | :--- | :--- |
| `UNSAT` | `SAT` | `CRIMINAL` | Không thể vô tội; mọi mô hình của $KB_t$ đều có $C_i = \text{True}$ ($KB_t \models C_i$). |
| `SAT` | `UNSAT` | `INNOCENT` | Không thể là tội phạm; mọi mô hình của $KB_t$ đều có $C_i = \text{False}$ ($KB_t \models \neg C_i$). |
| `SAT` | `SAT` | `UNKNOWN` | Cả hai giả định đều khả dĩ; $KB_t$ chưa đủ thông tin để kết luận. |
| `UNSAT` | `UNSAT` | `INCONSISTENT` | Bản thân $KB_t$ đã mâu thuẫn (`UNSAT`), không tồn tại mô hình nào thỏa mãn. |

### 1.3. Vì sao một mô hình thỏa mãn (satisfying model) không phải là bằng chứng

Một lời giải `SAT` do DPLL trả về chỉ chứng minh rằng **tồn tại ít nhất một** phép gán thỏa mãn $KB_t$, chứ **không** khẳng định giá trị của từng biến trong phép gán đó là bắt buộc. Trong trò chơi không đoán, một verdict chỉ hợp lệ khi biến $C_i$ nhận **cùng một giá trị trên tất cả các mô hình** của $KB_t$.

Xét ví dụ 2 biến $C_A, C_B$ trong đề mục 3.4:

$$KB = (C_A \lor C_B) \land (\neg C_A \lor C_B)$$

Ta xét đủ cả 4 phép gán có thể có của cặp $(C_A, C_B)$:

| $C_A$ | $C_B$ | $C_A \lor C_B$ | $\neg C_A \lor C_B$ | $KB$ đúng? |
| :---: | :---: | :---: | :---: | :---: |
| `False` | `False` | `False` | `True` | Không |
| `False` | `True` | `True` | `True` | **Có (mô hình $M_2$)** |
| `True` | `False` | `True` | `False` | Không |
| `True` | `True` | `True` | `True` | **Có (mô hình $M_1$)** |

- Nếu chỉ gọi SAT một lần, DPLL có thể trả về mô hình $M_1 = \{C_A = \text{True}, C_B = \text{True}\}$. Nếu vội kết luận $A$ là `CRIMINAL` dựa vào $M_1$ thì sẽ **sai**, vì mô hình $M_2 = \{C_A = \text{False}, C_B = \text{True}\}$ cũng thỏa mãn $KB$.
- Khi kiểm tra bằng phản chứng:
  - Với $A$: $KB \land \neg C_A$ thỏa mãn (bởi $M_2$) và $KB \land C_A$ cũng thỏa mãn (bởi $M_1$) $\Rightarrow$ `UNKNOWN`.
  - Với $B$: $KB \land \neg C_B$ là `UNSAT` (không có hàng nào $C_B = \text{False}$ mà $KB$ đúng), còn $KB \land C_B$ là `SAT` $\Rightarrow$ `CRIMINAL` (chắc chắn đúng).

Vì vậy, chỉ có kết quả `UNSAT` của nhánh phủ định mới là bằng chứng hợp lệ cho một verdict.

---

## 2. Vòng suy diễn không đoán (No-Guess Deduction Loop)

### 2.1. Cơ chế hoạt động

Vòng suy diễn được cài đặt trong `LogicAgent._attempt()`, `step_with_trace()`, `advance()` và `solve_with_trace()` (cập nhật theo đề mục 4.4 sau PR #22):

1. **Xây dựng $KB_t$ công khai:** Lấy trạng thái hiện tại `state = engine.public_state()` và mã hóa thành CNF qua `build_knowledge_base(state)`. Nếu mọi ô đã lật (`state.is_solved`), kết thúc ngay với `TraceStatus.SOLVED`.
2. **Phân loại mọi ô úp (row-major):** Duyệt toàn bộ danh sách các ô chưa mở `state.unresolved` theo thứ tự từ trái sang phải, từ trên xuống dưới (`A1, B1, ..., A2, ...`). Với mỗi ô, chạy 2 truy vấn SAT (`INNOCENT`, `CRIMINAL`), ghi vào `sat_queries` và lưu nhãn phân loại vào `classifications`.
   - Nếu gặp một ô có cả hai nhánh `UNSAT` (`INCONSISTENT`), bản thân $KB_t$ đã vô nghiệm (nên mọi ô úp còn lại cũng vô nghiệm); vòng quét dừng ngay và trả về `TraceStatus.INCONSISTENT`.
3. **Chọn nước đi xác định (deterministic):** Lọc danh sách các ô có nhãn `CRIMINAL` hoặc `INNOCENT` (thuộc tính `forced_cells`).
   - Nếu danh sách rỗng, agent **không bao giờ đoán** mà dừng với `TraceStatus.STUCK`.
   - Nếu có từ 1 ô trở lên bị ép, chọn **ô đầu tiên theo thứ tự row-major** (`forced[0]`).
4. **Gửi verdict qua `GameEngine` và cập nhật tri thức:** Gọi `engine.submit_verdict(cell, status)`.
   - Nếu `GameEngine` chấp nhận (`ACCEPTED`), thẻ bài được lật ngửa kèm clue mới; toàn bộ dữ liệu bước này được đóng gói thành `DeductionStep` và vòng lặp tiếp tục với $KB_{t+1}$.
   - Nếu `GameEngine` từ chối (chỉ xảy ra khi engine dùng một judge khác với agent), vòng lặp dừng và ghi nhận `TraceStatus.REJECTED` cùng lý do `rejected_outcome`.

Ngoài vòng lặp giải trọn (`solve` / `solve_with_trace`), phương thức `LogicAgent.advance(engine)` thực hiện đúng 1 bước suy diễn và trả về cặp `(TraceStatus, VerdictResult | None)` — được dùng trực tiếp bởi `benchmark/runner.py` (và các caller chạy từng bước) để phân biệt rõ lý do dừng (`SOLVED`, `STUCK`, `INCONSISTENT`, `REJECTED`) sau mỗi bước.

### 2.2. Mã giả (Pseudocode)

```text
FUNCTION CLASSIFY-CELL(KB, cell, board):
    v <- variable_for_cell(cell, board)
    res_I <- DPLL-SOLVE(KB, assumptions = {-v})   // Giả sử cell là INNOCENT
    res_C <- DPLL-SOLVE(KB, assumptions = {+v})   // Giả sử cell là CRIMINAL
    IF res_I = UNSAT AND res_C = UNSAT THEN
        RETURN INCONSISTENT, (res_I, res_C)
    IF res_I = UNSAT THEN
        RETURN CRIMINAL, (res_I, res_C)
    IF res_C = UNSAT THEN
        RETURN INNOCENT, (res_I, res_C)
    RETURN UNKNOWN, (res_I, res_C)

FUNCTION SOLVE-WITH-TRACE(engine):
    initial_cards <- cells of engine.public_state().revealed
    steps <- []

    LOOP FOREVER:
        state <- engine.public_state()
        IF state.is_solved THEN
            RETURN DeductionTrace(steps, initial_cards, status = SOLVED)

        active_clues <- cells of state.revealed
        KB <- BUILD-KNOWLEDGE-BASE(state)
        queries <- []
        classifications <- []

        FOR EACH cell IN state.unresolved (row-major order):
            label, (res_I, res_C) <- CLASSIFY-CELL(KB, cell, state.board)
            APPEND (cell, INNOCENT, res_I), (cell, CRIMINAL, res_C) TO queries
            APPEND (cell, label) TO classifications
            IF label = INCONSISTENT THEN
                RETURN DeductionTrace(steps, initial_cards, status = INCONSISTENT,
                                      final_queries = queries,
                                      final_classifications = classifications)

        forced <- [(cell, label) IN classifications WHERE label IN {CRIMINAL, INNOCENT}]
        IF forced IS EMPTY THEN
            RETURN DeductionTrace(steps, initial_cards, status = STUCK,
                                  final_queries = queries,
                                  final_classifications = classifications)

        (target_cell, target_status) <- forced[0]          // Ô bị ép đầu tiên (row-major)
        verdict <- engine.submit_verdict(target_cell, target_status)
        IF NOT verdict.accepted THEN
            RETURN DeductionTrace(steps, initial_cards, status = REJECTED,
                                  final_queries = queries,
                                  rejected_outcome = verdict.outcome,
                                  final_classifications = classifications)

        APPEND DeductionStep(step_number = len(steps) + 1,
                             active_clues = active_clues,
                             sat_queries = queries,
                             classifications = classifications,
                             cell = target_cell,
                             status = target_status,
                             revealed_card = verdict.card) TO steps
```

---

## 3. Deduction Trace và ví dụ chạy thực tế

### 3.1. Cấu trúc dữ liệu

Mọi thông tin suy diễn được đóng gói trong các `@dataclass(frozen=True)` có phương thức `.to_dict()` xuất JSON để Web GUI và benchmark dùng lại trực tiếp:

- **`SatQueryRecord`**: Lưu từng lời gọi SAT gồm `cell`, `assumed_status`, `result_status` (`SAT`/`UNSAT`) và `stats` (`decisions`, `propagations`, `backtracks`, `runtime_seconds`).
- **`DeductionStep`**: Lưu mỗi bước lật thẻ thành công gồm `step_number` (từ 1), `active_clues` (mã các clue đang hiệu lực — theo quy ước của nhóm, mỗi ô có đúng 1 clue nên mã clue chính là tọa độ ô chủ), `classifications` (nhãn của toàn bộ ô úp tại bước đó), `forced_cells`, `sat_queries`, `verdict`, `newly_revealed_clue` và `stats`.
- **`DeductionTrace`**: Lưu toàn bộ phiên chạy gồm `initial_cards`, danh sách `steps`, trạng thái kết thúc `status` (`SOLVED` / `STUCK` / `INCONSISTENT` / `REJECTED`), `final_queries` và `final_classifications` (làm bằng chứng khi dừng ở `STUCK` hoặc `INCONSISTENT`), cùng tổng `total_sat_calls` và `total_stats`.

### 3.2. Ví dụ thật từ `python scripts/trace.py puzzles/puzzle_3x3_04.json`

Kết quả chạy thực tế trên màn `puzzle_3x3_04.json` (*Clocktower Vault*, kích thước `3×3`, dùng cả `PARITY` và `COMPARE`; trích các bước đầu, bước 5 có nhiều ô bị ép và dòng tổng kết):

```text
Puzzle: Clocktower Vault
Initial face-up cards: A1, C2

Step 1
  Active clues   : A1, C2
  Classification : B1=UNKNOWN, C1=UNKNOWN, A2=UNKNOWN, B2=CRIMINAL, A3=UNKNOWN, B3=UNKNOWN, C3=UNKNOWN
  Forced cells   : B2
  SAT queries    : 14 (UNSAT, i.e. refuted assumptions: B2=I)
  Verdict        : B2 is CRIMINAL
  Revealed clue  : {"type": "COMPARE", "left": {"type": "ROW", "row": 1}, "relation": "MORE", "right": {"type": "ROW", "row": 2}}

Step 2
  Active clues   : A1, C2, B2
  Classification : B1=UNKNOWN, C1=UNKNOWN, A2=INNOCENT, A3=UNKNOWN, B3=UNKNOWN, C3=UNKNOWN
  Forced cells   : A2
  SAT queries    : 12 (UNSAT, i.e. refuted assumptions: A2=C)
  Verdict        : A2 is INNOCENT
  Revealed clue  : {"type": "EXACTLY", "k": 2, "region": {"type": "COLUMN", "column": "A"}}

Step 3
  Active clues   : A1, C2, B2, A2
  Classification : B1=UNKNOWN, C1=UNKNOWN, A3=CRIMINAL, B3=UNKNOWN, C3=UNKNOWN
  Forced cells   : A3
  SAT queries    : 10 (UNSAT, i.e. refuted assumptions: A3=I)
  Verdict        : A3 is CRIMINAL
  Revealed clue  : {"type": "AT_LEAST", "k": 2, "region": {"type": "CELLS", "cells": ["B1", "C1", "B3"]}}

...

Step 5
  Active clues   : A1, C2, B2, A2, A3, B3
  Classification : B1=INNOCENT, C1=CRIMINAL, C3=UNKNOWN
  Forced cells   : B1, C1
  SAT queries    : 6 (UNSAT, i.e. refuted assumptions: B1=C, C1=I)
  Verdict        : B1 is INNOCENT
  Revealed clue  : {"type": "COMPARE", "left": {"type": "ROW", "row": 3}, "relation": "MORE", "right": {"type": "COLUMN", "column": "C"}}

...

Result: SOLVED after 7 step(s)
Totals: 56 SAT calls, 26 decisions, 482 propagations, 2 backtracks, 0.0087 s in DPLL
```

Giải thích chi tiết cách suy diễn ở các bước trên (quy ước `CRIMINAL = 1`, `INNOCENT = 0`):
- **Step 1 (7 ô úp $\Rightarrow 2 \times 7 = 14$ truy vấn SAT):**
  - Thẻ `A1` (`CRIMINAL`, tức $A_1 = 1$) có clue `PARITY EVEN` trên hàng 1 $\{A_1, B_1, C_1\}$, nên tổng $A_1 + B_1 + C_1$ là số chẵn. Vì $A_1 = 1$, suy ra $B_1 + C_1$ phải là số lẻ; do chỉ có 2 ô nên bắt buộc $B_1 + C_1 = 1$ (đồng nghĩa hàng 1 có đúng $1 + 1 = 2$ tội phạm).
  - Thẻ `C2` (`INNOCENT`) có clue `PARITY EVEN` trên tập $\{B_1, C_1, B_2\}$, nên $B_1 + C_1 + B_2$ là số chẵn. Thay $B_1 + C_1 = 1$ vào, để tổng chẵn thì bắt buộc $B_2 = 1$ (`CRIMINAL`). Do đó giả định $B_2 = \text{INNOCENT}$ dẫn tới `UNSAT`, dù từng ô $B_1, C_1$ vẫn là `UNKNOWN`.
- **Step 2 (6 ô úp $\Rightarrow 12$ truy vấn SAT):**
  - Clue mới tại `B2` cho biết số tội phạm ở hàng 1 **nhiều hơn** hàng 2 ($\text{count}(\text{ROW 1}) > \text{count}(\text{ROW 2})$).
  - Từ Step 1 ta đã có $\text{count}(\text{ROW 1}) = 2$, suy ra $\text{count}(\text{ROW 2}) \le 1$. Trên hàng 2 $\{A_2, B_2, C_2\}$ đã có $B_2 = 1$ và $C_2 = 0$, nên bắt buộc $A_2 = 0$ (`INNOCENT`).
- **Step 5:** Cả `B1` (`INNOCENT`) và `C1` (`CRIMINAL`) đều bị ép cùng lúc; agent chọn `B1` trước đúng theo thứ tự row-major.

---

## 4. Chức năng gợi ý (Hint)

Chức năng `LogicAgent.hint(state: PublicState) -> Hint | None` chỉ ra một nhân vật tiếp theo có thể chứng minh được kèm **tập clue đã lộ tối thiểu** hỗ trợ cho suy luận đó:

1. **Chọn ô bị ép:** Gọi `next_forced_verdict(state)` để tìm cặp `(cell, status)` bị ép đầu tiên theo thứ tự row-major. Nếu bàn cờ đã giải xong (`is_solved`), bị kẹt (`STUCK`) hoặc mâu thuẫn (`INCONSISTENT`), hàm trả về `None` và không đưa ra gợi ý.
2. **Tìm tập clue liên quan tối thiểu (bỏ thử từng clue):**
   - Khởi tạo tập ứng viên `kept = list(state.revealed)`.
   - Duyệt lần lượt từng thẻ `candidate` trong `state.revealed`, thử bỏ clue của `candidate` khỏi `kept` để tạo tập `trial`.
   - Xây dựng cơ sở tri thức thu gọn bằng `_kb_with_clue_subset(state, trial)`: chỉ mã hóa các clue thuộc `trial`, nhưng **vẫn giữ nguyên các unit clause trạng thái** (`CRIMINAL`/`INNOCENT`) của mọi thẻ đang lật ngửa trong `state.revealed` (vì trạng thái của các thẻ đã lật là dữ kiện công khai có sẵn trên bàn cờ, tách biệt với câu clue in trên thẻ đó).
   - Gọi `classify_cnf(trial_kb, var)`: nếu `cell` vẫn bị ép đúng nhãn `status` khi thiếu clue của `candidate`, thì clue đó là dư thừa và tiếp tục bị loại (`kept = trial`); ngược lại, nếu `cell` không còn bị ép nữa thì clue đó là **cần thiết** và được giữ lại trong `kept`.
3. **Cơ sở logic và ranh giới thông tin:**
   - Do hệ quả logic mệnh đề có tính **đơn điệu** (nếu tập con $S \subseteq S'$ đã kéo theo kết luận thì tập cha $S'$ cũng kéo theo kết luận đó), sau một lượt duyệt, mọi clue còn lại trong `supporting_clues` đều cần thiết khi xét cùng các clue còn lại (tập tối thiểu 1-minimal).
   - `hint()` chỉ nhận đúng tham số `PublicState`, không đọc đáp án ẩn và không làm thay đổi trạng thái ván chơi.

---

## 5. Ranh giới thông tin (Information Boundary)

Hệ thống tách biệt nghiêm ngặt giữa dữ liệu bí mật và thành phần suy luận:

- **`GameEngine`** (`deduction/core/engine.py`) là nơi duy nhất sở hữu đối tượng `Puzzle` chứa đáp án ẩn và các clue chưa lật.
- **`LogicAgent`** và **`Hint`** (`deduction/logic/agent.py`) chỉ nhìn thấy `PublicState` (thông tin nhân vật công khai và danh sách các thẻ đã lật `revealed`). Agent chỉ nhận thêm clue mới bằng cách gửi verdict qua `engine.submit_verdict()` và nhận lại `VerdictResult.card` sau khi verdict được kiểm chứng hợp lệ.
- **Bảo vệ tự động bằng test kiến trúc:** `Source/tests/test_architecture.py` duyệt cây cú pháp (AST) của toàn bộ tệp nguồn trong `deduction/` ở mỗi lần chạy `pytest` để chặn tuyệt đối 4 vi phạm:
  1. `core/` và `logic/` không được import `flask` hay `deduction.web`.
  2. `core/` không được import `deduction.logic`.
  3. `logic/` không được import `deduction.core.puzzle` hay các tên bí mật (`Puzzle`, `Character`, `load_puzzle`, `parse_puzzle`).
  4. `logic/` và `web/` không được đọc thuộc tính riêng `engine._puzzle`.

---

## 6. Bộ puzzle và quy trình kiểm định

### 6.1. Nguyên tắc thiết kế

Bộ dữ liệu gồm **9 puzzle** đặt tại `Source/puzzles/` (4 bộ `3×3`, 3 bộ `4×4`, 2 bộ `5×5`):

- **Nội dung tự nghĩ:** Tên màn chơi, nghề nghiệp (tiếng Anh, đồng bộ với giao diện và bộ icon nghề nghiệp của Web GUI) và tên nhân vật (tiếng Việt, tăng dần theo bảng chữ cái khi đọc row-major) đều tự thiết kế, không lấy từ game gốc.
- **Độ phủ dạng clue và độ khó:** 3 bộ `3×3` đầu (`01`–`03`) chỉ dùng 6 mẫu clue lõi và giữ mức dễ (`decisions = 0`, giải xong bằng unit propagation) để tạo nhóm đối chứng trên bảng thực nghiệm. 6 bộ còn lại (`puzzle_3x3_04`, `puzzle_4x4_01..03`, `puzzle_5x5_01..02`) dùng đan xen cả hai phần mở rộng `PARITY` và `COMPARE` cùng `NEIGHBORS`, `ROW`, `COLUMN` để buộc DPLL phải rẽ nhánh và quay lui (`decisions > 0`, `backtracks > 0`).
- **Giới hạn vùng tự chọn (`CELLS`):** Mọi vùng `CELLS` đều giữ nhỏ (tối đa **5 ô**, thấp hơn ngưỡng khuyến nghị $\le 9$ ô) để phép mã hóa đếm tổ hợp không làm bùng nổ số mệnh đề CNF.

### 6.2. Hai bước kiểm định và quy ước nghiệm duy nhất

Script `Source/scripts/check_puzzles.py` (cùng test tự động trong `Source/tests/test_agent.py` và `Source/tests/test_check_puzzles.py`) kiểm định toàn bộ 9 puzzle:

1. **Định dạng & ngữ nghĩa:** `load_puzzle()` kiểm tra schema JSON, tọa độ hợp lệ, tên duy nhất và đúng thứ tự alphabet tiếng Việt; `evaluate_clue()` kiểm tra mọi clue đều đúng trên đáp án gốc; kiểm tra kích thước mọi vùng `CELLS` $\le 9$.
2. **Kiểm tra nghiệm duy nhất (`check_uniqueness`):** Kiểm tra tập toàn bộ clue kết hợp với trạng thái các thẻ ngửa ban đầu có đúng **1 nghiệm** duy nhất và khớp đáp án gốc.
   - **Ghi chú theo quy ước của nhóm:** Hai bộ **`puzzle_3x3_02.json`** và **`puzzle_4x4_03.json`** **chỉ có nghiệm duy nhất khi tính kèm trạng thái (`status`) của các thẻ ngửa ban đầu** (`B2` ở `puzzle_3x3_02`; `A2` và `D4` ở `puzzle_4x4_03`). Điều này đúng theo quy ước của nhóm (và hàm `check_uniqueness`) vì các thẻ khởi đầu luôn mở sẵn từ đầu ván; nếu bỏ các mệnh đề đơn trạng thái khởi đầu thì tập clue thuần túy cho nhiều hơn 1 nghiệm.
3. **Kiểm tra giải trọn không đoán:** Chạy `LogicAgent().solve_with_trace(GameEngine(puzzle, LogicAgent()))` (tách riêng 2 instance `LogicAgent` cho engine và agent giải để không cộng dồn thống kê) và xác nhận kết thúc ở `SOLVED` với đúng $n^2 - |\text{initial}|$ bước.

### 6.3. Bảng tổng hợp bộ puzzle (từ `python scripts/check_puzzles.py`)

| File | Kích thước | Mở rộng | Nghiệm | Trạng thái | Số bước | Biến (Chính+Phụ) | Mệnh đề (Clauses) | Số lần gọi SAT | Decisions | Propagations | Backtracks | Max `CELLS` | Thời gian DPLL (s) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `puzzle_3x3_01.json` | 3×3 | — | 1 | `SOLVED` | 8 | 9+0 | 130 | 72 | 0 | 414 | 0 | 0 | 0.0034 |
| `puzzle_3x3_02.json` | 3×3 | — | 1\* | `SOLVED` | 8 | 9+0 | 32 | 72 | 0 | 405 | 0 | 2 | 0.0026 |
| `puzzle_3x3_03.json` | 3×3 | — | 1 | `SOLVED` | 7 | 9+0 | 30 | 56 | 0 | 345 | 0 | 0 | 0.0024 |
| `puzzle_3x3_04.json` | 3×3 | P+C | 1 | `SOLVED` | 7 | 9+8 | 88 | 56 | 26 | 482 | 2 | 3 | 0.0070 |
| `puzzle_4x4_01.json` | 4×4 | P+C | 1 | `SOLVED` | 13 | 16+11 | 487 | 182 | 274 | 2605 | 9 | 3 | 0.1156 |
| `puzzle_4x4_02.json` | 4×4 | P+C | 1 | `SOLVED` | 13 | 16+9 | 516 | 182 | 606 | 3295 | 60 | 5 | 0.1808 |
| `puzzle_4x4_03.json` | 4×4 | P+C | 1\* | `SOLVED` | 14 | 16+12 | 657 | 210 | 325 | 3971 | 16 | 5 | 0.3560 |
| `puzzle_5x5_01.json` | 5×5 | P+C | 1 | `SOLVED` | 22 | 25+12 | 1652 | 506 | 2135 | 10630 | 121 | 4 | 1.4315 |
| `puzzle_5x5_02.json` | 5×5 | P+C | 1 | `SOLVED` | 22 | 25+3 | 2332 | 506 | 1816 | 10156 | 88 | 2 | 4.6486 |

*\*Chú thích:* `P = PARITY`, `C = COMPARE`; dấu `1*` đánh dấu hai puzzle chỉ có nghiệm duy nhất khi tính kèm trạng thái các thẻ ngửa ban đầu.

---

## 7. Trường hợp lỗi và hạn chế

### 7.1. Các trường hợp dừng / lỗi đã xử lý

1. **Puzzle bị kẹt (`STUCK`):** Một puzzle có thể có nghiệm duy nhất khi xét toàn bộ clue, nhưng ở chế độ lật dần từng bước, tập clue đang mở $KB_t$ chưa đủ mạnh để ép bất kỳ ô úp nào (mọi ô úp đều `UNKNOWN`). Agent dừng ngay lập tức (không đoán), trả về `TraceStatus.STUCK` kèm `final_queries` và `final_classifications` làm bằng chứng, còn `hint()` trả về `None`.
2. **Tri thức mâu thuẫn (`INCONSISTENT`):** Nếu các clue đã lộ mâu thuẫn nhau khiến $KB_t$ là `UNSAT`, ngay tại ô úp đầu tiên cả hai truy vấn đều trả về `UNSAT`. Agent dừng ngay với `TraceStatus.INCONSISTENT`, không gửi verdict nào lên engine và `hint()` trả về `None`.
3. **Engine từ chối verdict (`REJECTED`):** Khi `GameEngine` dùng một `VerdictJudge` khác với agent và từ chối verdict (`NOT_PROVABLE` hoặc `CONTRADICTED`), `DeductionTrace` tách riêng thành `TraceStatus.REJECTED` kèm `rejected_outcome` thật của engine thay vì gán nhầm vào `INCONSISTENT`.

### 7.2. Hạn chế về chi phí và thuật toán

1. **Chi phí 2 lần gọi SAT cho mỗi ô úp ở mỗi bước:**
   - Gọi $n$ là kích thước cạnh bàn cờ (tổng $n^2$ ô), $k$ là số thẻ lật sẵn ban đầu, và $m = n^2 - k$ là số ô úp ban đầu cần giải.
   - Theo đề mục 4.4, ở mỗi bước agent phân loại **toàn bộ** $u$ ô úp hiện có, mỗi ô tốn đúng $2$ lần gọi SAT (tức $2u$ lần gọi SAT tại bước đó). Sau mỗi bước lật được đúng 1 ô nên số ô úp giảm dần từ $m$ xuống $1$:
     - Bước 1 (còn $m$ ô úp): $2m$ lần gọi SAT.
     - Bước 2 (còn $m - 1$ ô úp): $2(m - 1)$ lần gọi SAT.
     - ...
     - Bước $m$ (còn $1$ ô úp): $2 \times 1 = 2$ lần gọi SAT.
   - Cộng toàn bộ $m$ bước lại theo công thức tổng cấp số cộng $1 + 2 + \dots + m = \dfrac{m(m + 1)}{2}$:
     $$\text{Tổng số lần gọi SAT} = 2m + 2(m - 1) + \dots + 2 = 2 \cdot \frac{m(m + 1)}{2} = m(m + 1)$$
   - Vì $m = n^2 - k \approx n^2$, số lần gọi SAT tăng theo bậc 4 của cạnh bàn cờ: $m(m + 1) = O(n^4)$.
   - Ví dụ thực tế trên bàn `5×5` với $n = 5, k = 3 \Rightarrow m = 25 - 3 = 22$ ô úp:
     $$\text{Tổng số lần gọi SAT} = 22 \times 23 = 506 \text{ lần}$$
     Do phải gọi SAT đủ 506 lần, `puzzle_5x5_02.json` mất khoảng $4.65\text{s}$ trong DPLL (so với $138$ lần gọi SAT và $\sim 0.81\text{s}$ nếu dừng sớm ngay khi gặp ô bị ép đầu tiên). Với bàn cờ lớn hơn ($6\times 6$ trở lên), chi phí này tăng nhanh vì DPLL thuần chưa có CDCL (học mệnh đề xung đột), watched literals hay tái sử dụng mô hình (model caching: một mô hình thỏa $KB_t$ có thể loại ngay nhánh `SAT` cho nhiều ô úp khác).

2. **Chi phí và tính tối thiểu của `Hint`:**
   - Tại trạng thái có $u$ ô úp và $r$ thẻ đã ngửa ($u + r = n^2$), một lần gọi `hint()` gồm 2 pha:
     - Pha 1 (`next_forced_verdict`): quét tối đa $u$ ô úp $\Rightarrow$ tối đa $2u$ lần gọi SAT.
     - Pha 2 (bỏ thử từng clue đã lộ): duyệt đúng $r$ thẻ ngửa, mỗi thẻ gọi `classify_cnf` ($2$ lần gọi SAT) $\Rightarrow$ đúng $2r$ lần gọi SAT.
     - Cộng hai pha lại, mỗi lần gọi `hint()` tốn tối đa:
       $$2u + 2r = 2(u + r) = 2n^2 \text{ lần gọi SAT}$$
     Trên bàn `5×5`, chi phí tối đa là $2 \times 5^2 = 50$ lần gọi SAT (đo thực tế trên `puzzle_5x5_02.json` đạt đúng `50` lần ở bước cuối).
   - Ngoài ra, cách bỏ thử tuần tự từng clue chỉ đảm bảo trả về **tập tối thiểu cục bộ** (1-minimal — không thể bỏ thêm clue nào mà ô mục tiêu vẫn bị ép), chứ chưa chắc là tập có ít clue nhất toàn cục (minimum-cardinality) nếu tồn tại nhiều tập clue độc lập cùng chứng minh được ô đó.

---

## 8. Phụ lục: Sử dụng AI tạo sinh (Generative AI)

Trong quá trình thực hiện phần việc được phân công, mình sử dụng **Antigravity IDE** (với các mô hình **Gemini** và **Claude**) để hỗ trợ viết mã, phản biện thiết kế, kiểm tra lỗi ẩn và rà soát tài liệu. Toàn bộ mã nguồn, bộ puzzle và số liệu đều được kiểm chứng tự động qua `pytest` (**692 test** trên nhánh `main`, bao gồm `test_architecture.py`), `scripts/check_puzzles.py`, `scripts/trace.py`, `benchmark` và review chéo qua Pull Request.

### Các nhóm prompt chính đã sử dụng

1. **Cài đặt `LogicAgent` và tuân thủ hợp đồng lõi:**
   - *"Cài đặt LogicAgent trong `deduction/logic/agent.py`: phân loại entailment 4 nhãn, chọn ô bị ép đầu tiên theo row-major, vòng lặp giải không đoán và bộ test tương ứng."*
2. **Cài đặt Deduction Trace, Hint và kiểm tra lỗi ẩn:**
   - *"Cài đặt Deduction Trace (ghi từng bước, active clues, truy vấn SAT, trạng thái kết thúc SOLVED/STUCK/INCONSISTENT, có `to_dict()`) và Hint tìm tập clue tối thiểu bằng cách bỏ thử từng clue trên `PublicState` (`hint()` chỉ nhận `PublicState`)."*
3. **Thiết kế bộ puzzle 3×3, 4×4, 5×5 và script kiểm định:**
   - *"Thiết kế thêm các bộ puzzle 3×3, 4×4, 5×5 dùng cả `PARITY` và `COMPARE`, tên tiếng Việt sắp xếp row-major, giữ vùng `CELLS <= 9`, có độ khó buộc DPLL rẽ nhánh (`decisions > 0`), kèm script `scripts/check_puzzles.py` kiểm tra nghiệm duy nhất và giải không đoán."*
