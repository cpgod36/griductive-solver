# Lõi game (`deduction.core`): hướng dẫn dùng

Tài liệu dành cho cả nhóm. Người chịu trách nhiệm: **Cao**. Code nằm ở `Source/deduction/core/`. Muốn đổi bất kỳ interface nào ở đây thì **báo cả nhóm trước**.

```python
from deduction.core import load_puzzle, GameEngine, Status

puzzle = load_puzzle("tests/fixtures/sample_3x3.json")
engine = GameEngine(puzzle, judge)                # judge: LogicAgent của Minh
state = engine.public_state()                     # thứ duy nhất Agent và GUI được xem
result = engine.submit_verdict("A1", Status.INNOCENT)
```

Hai puzzle mẫu 3×3 trong `Source/tests/fixtures/`, cả hai đều đúng 1 nghiệm và giải được không cần đoán (`tests/test_fixtures.py` kiểm tra bằng vét cạn):

| File | Clue | Dùng khi |
|---|---|---|
| `sample_core_3x3.json` | Chỉ 6 loại cơ bản | Dùng ngay, vì encoder đã hỗ trợ đủ |
| `sample_3x3.json` | Đủ 8 loại, có `PARITY` và `COMPARE` | Sau khi có 2 extension (mốc 17/11). Trước đó, lật tới A2 sẽ báo `NotImplementedError` |

---

## 1. Ô và thứ tự

- Mã ô là **chữ cột + số hàng**: `C2` là cột C, hàng 2. Hàng đánh số từ trên xuống, cột từ trái sang.
- Mọi hàm trả về nhiều ô đều theo **row-major**: `A1, B1, C1, A2, ...`
- `Board(size)` có: `cells`, `index(cell)`, `contains(cell)`, `row(n)`, `column("B")`, `neighbors(cell)`, `sort_cells(cells)`.
- Hàng xóm gồm ô kề cạnh và kề góc, không tính chính nó: ô giữa có 8, ô biên có 5, ô góc có 3.

---

## 2. Định dạng puzzle (JSON)

```json
{
  "name": "Sample 3x3",
  "size": 3,
  "initial": ["B2"],
  "characters": [
    {
      "cell": "A1",
      "name": "An",
      "occupation": "Cook",
      "status": "INNOCENT",
      "clue": {"type": "EXACTLY", "k": 1, "region": {"type": "ROW", "row": 1}}
    }
  ]
}
```

| Trường | Ý nghĩa |
|---|---|
| `size` | N của lưới N×N |
| `initial` | Các ô ngửa từ đầu, ít nhất 1 ô |
| `characters` | Đúng N² nhân vật, mỗi ô một người, thứ tự trong file không quan trọng |
| `status` | `CRIMINAL` hoặc `INNOCENT` |

Bộ đọc kiểm tra: thiếu hoặc thừa trường, ô trùng hoặc ngoài bàn, tên trùng, tên phải **tăng dần theo bảng chữ cái khi đọc row-major** (đề yêu cầu), và mọi ô/vùng mà clue nhắc tới phải nằm trên bàn. Sai định dạng sẽ báo `PuzzleFormatError` kèm vị trí, ví dụ `characters[4].status: ...`.

File phải là UTF-8 (có BOM cũng được). Khi so thứ tự tên, dấu tiếng Việt được bỏ qua và `Đ` tính như `D`, nên `Hà` đứng trước `Hai`, `Đức` đứng trước `Dũng`.

### Region

| JSON | Lớp | Ý nghĩa |
|---|---|---|
| `{"type": "ROW", "row": 2}` | `RowRegion` | Cả hàng 2 |
| `{"type": "COLUMN", "column": "B"}` | `ColumnRegion` | Cả cột B |
| `{"type": "NEIGHBORS", "of": "B2"}` | `NeighborsRegion` | Hàng xóm của B2 |
| `{"type": "CELLS", "cells": ["A1", "C3"]}` | `ExplicitRegion` | Danh sách ô phân biệt, không rỗng |

`region.resolve(board)` trả về các ô theo row-major, báo lỗi nếu vùng không hợp lệ.

### Clue

| JSON | Lớp | Nội dung logic |
|---|---|---|
| `{"type": "FACT", "cell": "A1", "status": "CRIMINAL"}` | `FactClue` | $C_{A1}$ hoặc $\neg C_{A1}$ |
| `{"type": "SAME", "a": "A1", "b": "B2"}` | `SameClue` | $C_a \leftrightarrow C_b$ |
| `{"type": "DIFFERENT", "a": "A1", "b": "B2"}` | `DifferentClue` | $C_a \oplus C_b$ |
| `{"type": "EXACTLY", "k": 1, "region": ...}` | `CountClue` | $\sum_{i \in R} C_i = k$ |
| `{"type": "AT_LEAST", "k": 1, "region": ...}` | `CountClue` | $\sum_{i \in R} C_i \ge k$ |
| `{"type": "AT_MOST", "k": 1, "region": ...}` | `CountClue` | $\sum_{i \in R} C_i \le k$ |
| `{"type": "PARITY", "parity": "ODD", "region": ...}` | `ParityClue` | Extension: số criminal trong vùng là chẵn (`EVEN`) hoặc lẻ (`ODD`) |
| `{"type": "COMPARE", "left": ..., "relation": "MORE", "right": ...}` | `CompareClue` | Extension: số criminal ở `left` nhiều hơn (`MORE`), ít hơn (`FEWER`) hoặc bằng (`EQUAL`) ở `right` |

- `CountClue` dùng chung một lớp, phân biệt bằng `clue.kind` (`CountKind`). "Không có ai" viết là `EXACTLY` với `k = 0`.
- Hai vùng của `COMPARE` được phép giao nhau.
- Mọi clue đều bất biến, hash được, có `referenced_cells(board)` và `to_dict()`.
- **Clue không có mã riêng.** Mỗi ô có đúng một clue, nên mã clue chính là **ô chủ của nó** (dùng cho "active clue identifiers" trong trace).
- `parse_clue` chỉ kiểm tra hình dạng JSON. Các điều kiện như $0 \le k \le |R|$ hay `a != b` là phần **validate của encoder** (Long), theo đúng đề mục 4.2.

---

## 3. Trạng thái công khai (`PublicState`)

Agent và GUI chỉ được nhìn đối tượng này. Nó không chứa đáp án ẩn hay clue chưa lộ.

| Thành phần | Ý nghĩa |
|---|---|
| `size`, `board` | Kích thước và hình học bàn |
| `characters` | `CharacterInfo(cell, name, occupation)` của mọi người, kể cả thẻ úp |
| `revealed` | Các `RevealedCard(cell, status, clue)`: ô ban đầu trước, rồi theo thứ tự lật |
| `card(cell)` | Thẻ ngửa tại ô, hoặc `None` nếu đang úp |
| `unresolved` | Các ô còn úp, row-major |
| `is_solved` | Đã lật hết chưa |
| `to_dict()` | JSON gửi cho trình duyệt |

Vì thẻ được lật đúng lúc verdict được chấp nhận, `revealed` vừa là clue đã lộ, vừa là verdict đã chứng minh:

$$KB_t = \text{CNF}(\text{clue trong } revealed) \land \text{unit clause cho status trong } revealed$$

---

## 4. CNF và SAT solver (`cnf.py`)

```python
CNF(num_primary=9, num_auxiliary=0, clauses=((1, -2), (3,)))
```

- Literal theo kiểu DIMACS: `+v` là biến `v` đúng, `-v` là biến `v` sai, `v >= 1`.
- **Biến `1..num_primary` là $C_i$ theo row-major**, tức biến của ô `cell` là `board.index(cell) + 1`. Đúng nghĩa là Criminal.
- Biến phụ nằm **sau** biến chính, từ `num_primary + 1` trở đi.

```python
class SatSolver(Protocol):
    def solve(self, cnf: CNF, assumptions: Sequence[Literal] = ()) -> SatResult: ...
```

`assumptions` là các literal giả định tạm thời, solver không được sửa `cnf`.

`SatResult(status, model, stats)`:
- `status`: `SatStatus.SAT` hoặc `UNSAT`.
- `model`: `dict[int, bool]` đầy đủ mọi biến khi SAT, `None` khi UNSAT.
- `stats`: `SolverStats(decisions, propagations, backtracks, runtime_seconds)`, cộng được bằng `+` để tổng hợp nhiều lần gọi.

---

## 5. `GameEngine`

| Thành phần | Ý nghĩa |
|---|---|
| `GameEngine(puzzle, judge)` | Tạo ván mới. `judge` là đối tượng có `classify(state, cell)` |
| `public_state()` | Ảnh chụp trạng thái công khai |
| `submit_verdict(cell, status)` | **Cửa duy nhất** để lật thẻ, trả về `VerdictResult` |
| `restart()` | Về lại các thẻ ban đầu |
| `is_solved` | Đã lật hết chưa |

`judge.classify` trả về `Classification`: `CRIMINAL`, `INNOCENT`, `UNKNOWN` hoặc `INCONSISTENT`.

| Tình huống | `result.outcome` | `result.card` |
|---|---|---|
| Judge chứng minh đúng verdict đã gọi | `ACCEPTED` | Thẻ vừa lật |
| Judge trả `UNKNOWN` | `NOT_PROVABLE` | `None` |
| Judge chứng minh verdict ngược lại | `CONTRADICTED` | `None` |
| Judge trả `INCONSISTENT` | `INCONSISTENT` | `None` |
| Thẻ đã ngửa | `ALREADY_RESOLVED` | `None` |

- Mọi trường hợp bị từ chối đều **không làm đổi trạng thái** và không để lộ gì.
- Ô ngoài bàn báo `InvalidCellError`, verdict không phải `CRIMINAL`/`INNOCENT` báo `InvalidVerdictError`.
- Chứng minh được một verdict trái với đáp án sẽ báo `PuzzleIntegrityError`. Clue đúng không thể chứng minh điều sai, nên đây là puzzle hỏng hoặc logic có lỗi.

---

## 6. Ranh giới và ghi chú cho từng người

`tests/test_architecture.py` kiểm tra tự động: `core` không import `logic`/`web`, `logic` không import `flask`/`web`, và `logic` **không được import `Puzzle`, `Character`, `load_puzzle`, `parse_puzzle`**.

Các tên hàm dưới đây là đề xuất để ghép cho khớp. Muốn đổi thì trao đổi với người dùng phần đó.

- **Long (`logic/encoder.py`, `logic/evaluator.py`):**
  - `validate_clue(clue, board)`: kiểm tra `k`, `a != b`, vùng hợp lệ.
  - `encode_clue(clue, board, ...)` và `build_knowledge_base(state: PublicState) -> CNF`.
  - `evaluate_clue(clue, board, assignment: Mapping[CellId, Status]) -> bool`: **không** gọi encoder.
  - Duyệt clue theo `isinstance`, `CountClue` thì xét thêm `clue.kind`.
  - Biến phụ (nếu có) cấp từ `num_primary + 1`.
- **Nghĩa (`logic/dpll.py`, `logic/uniqueness.py`):**
  - `class DpllSolver` cài `SatSolver`. Chỉ cần `CNF`, không phụ thuộc gì khác, có thể bắt đầu ngay.
  - Kiểm tra nghiệm duy nhất nhận **danh sách clue, board và status của các thẻ ngửa ban đầu** (thêm thành unit clause, vì đó là dữ kiện công khai), không nhận `Puzzle`.
  - Ghi rõ cách đếm `decisions`, `propagations`, `backtracks` để báo cáo thống nhất.
- **Minh (`logic/agent.py`, `scripts/`):**
  - `class LogicAgent` cài `classify(state, cell)`, cùng Hint và vòng tự giải dùng `engine.submit_verdict`.
  - Hint chỉ dùng `PublicState`.
  - `scripts/` được phép dùng `Puzzle` để kiểm tra bộ puzzle.
  - Khi đo số lần gọi SAT: `submit_verdict` gọi judge thêm một lần. Tạo judge **riêng** cho engine, để thống kê của Agent không bị tính gấp đôi.
- **Đức (`web/`):**
  - Mỗi phiên chơi giữ một `GameEngine` ở **server**.
  - Chỉ gửi xuống trình duyệt `public_state().to_dict()` và `result.to_dict()`. Không gửi `Puzzle`.
  - Bắt `CoreError` ở tầng API để báo lỗi cho người chơi, không để server trả về stack trace.
  - Test tự động cấm `web/` đọc `engine._puzzle`.
  - `to_dict()["referenced"]` cho sẵn danh sách ô cần highlight theo từng clue đã lộ.
  - Câu chữ hiển thị của clue do web tự dựng từ `clue` trong JSON.
  - Giao diện, nhân vật tự thiết kế, không sao chép game gốc.
