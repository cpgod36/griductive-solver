# Báo cáo phần mã hóa CNF và hai extension

- **Thành viên:** Võ Phùng Nhật Long — **MSSV:** 24120088
- **Phần việc:** encoder, evaluator và kiểm thử ngữ nghĩa
- **Ngày đối chiếu:** 23/11/2026 — **Mã nguồn tham chiếu:** `main` tại commit `6f4b846`
- **Yêu cầu bàn giao:** [issue #24](https://github.com/cpgod36/griductive-solver/issues/24)

## 1. Biến mệnh đề và biểu diễn CNF

### 1.1. Ánh xạ từ ô sang biến

Mỗi ô chứa một nhân vật và được biểu diễn bằng một biến mệnh đề $C_i$: giá trị đúng tương ứng với `CRIMINAL`, giá trị sai tương ứng với `INNOCENT`. Trên bàn $N \times N$, có đúng $N^2$ biến chính, kể cả khi một số ô chưa xuất hiện trong clue đang xét.

Hàm `variable_for_cell(cell, board)` sử dụng ánh xạ $v(cell)=board.index(cell)+1$. Các ô được đánh số theo từng hàng, từ trái sang phải rồi từ trên xuống dưới (row-major). Nếu hàng $r$ và cột $c$ đều bắt đầu từ 1 thì $v=(r-1)N+c$.

Ví dụ bàn $3 \times 3$:

| Hàng | Cột A | Cột B | Cột C |
|---|---|---|---|
| 1 | A1 → 1 | B1 → 2 | C1 → 3 |
| 2 | A2 → 4 | B2 → 5 | C2 → 6 |
| 3 | A3 → 7 | B3 → 8 | C3 → 9 |

Ánh xạ phụ thuộc vào vị trí ô, không phụ thuộc tên, nghề nghiệp hoặc thứ tự khai báo nhân vật trong JSON. Tên và nghề nghiệp không tạo ra ràng buộc logic.

### 1.2. Literal, clause và biến phụ

CNF là phép hội của các clause; mỗi clause là phép tuyển của các literal. Theo quy ước DIMACS, số nguyên dương $i$ biểu diễn $C_i$, còn $-i$ biểu diễn $\neg C_i$. Ví dụ, `((1, -2), (3,))` biểu diễn $(C_1 \lor \neg C_2)\land C_3$.

Hai trường hợp biên có ý nghĩa khác nhau:

- `clauses=()`: không có clause, tức phép hội rỗng, luôn đúng.
- `clauses=((),)`: có một clause rỗng, luôn sai.

Các biến phụ bắt đầu từ $N^2+1$. Trong phiên bản hiện tại, chỉ `PARITY` cần biến phụ; các clue còn lại dùng biến chính. Mỗi clue parity trong cùng KB nhận một dải biến phụ riêng, không trùng biến chính hoặc dải của clue khác.

`encode_clue(clue, board)` tạo CNF cho một clue độc lập, với biến phụ bắt đầu từ $N^2+1$. Khi ghép nhiều clue công khai, `build_knowledge_base` truyền bộ đếm biến phụ xuyên suốt lần xây dựng. Không được nối trực tiếp các CNF độc lập có biến phụ mà chưa đổi chỉ số, vì các CNF đó có thể cùng sử dụng một mã biến phụ.

## 2. Clue FACT và dẫn xuất clue nhị phân

### 2.1. FACT

Clue `FACT(a, CRIMINAL)` được mã hóa thành unit clause $(C_a)$. Với `INNOCENT`, unit clause là $(\neg C_a)$. Mỗi FACT sinh một clause và không có biến phụ.

### 2.2. SAME

Đặt $a=C_a$ và $b=C_b$. Hai nhân vật cùng trạng thái tương ứng với tương đương hai chiều:

$a \leftrightarrow b \equiv (a \rightarrow b)\land(b \rightarrow a)$.

Thay mỗi phép kéo theo bằng phép tuyển:

$(a \rightarrow b)\equiv(\neg a\lor b)$ và $(b \rightarrow a)\equiv(\neg b\lor a)$.

Do đó:

$\operatorname{SAME}(a,b)\equiv(\neg a\lor b)\land(a\lor\neg b)$.

Hai clause loại trừ các trường hợp $a=1,b=0$ và $a=0,b=1$; chỉ còn hai trường hợp cùng đúng hoặc cùng sai. Với A1 và B1 trên bàn 3×3, encoder sinh `((-1, 2), (1, -2))`.

### 2.3. DIFFERENT

Hai nhân vật khác trạng thái tương ứng với XOR:

$a\oplus b\equiv(a\lor b)\land\neg(a\land b)$.

Áp dụng luật De Morgan:

$\operatorname{DIFFERENT}(a,b)\equiv(a\lor b)\land(\neg a\lor\neg b)$.

Clause đầu yêu cầu ít nhất một biến đúng; clause sau yêu cầu không đồng thời đúng. Kết hợp lại, đúng một biến phải đúng. Với A1 và B1, encoder sinh `((1, 2), (-1, -2))`.

Cả SAME và DIFFERENT sinh hai clause, không có biến phụ. Contract yêu cầu hai ô phân biệt; `validate_clue` từ chối $a=b$, kể cả khi biểu thức SAME trên cùng một ô là hằng đúng về mặt logic.

## 3. Dẫn xuất ba loại clue đếm

Cho vùng hợp lệ $R$ gồm $n$ ô phân biệt. Đặt $x_i=C_i$ với $i\in R$ và xem Boolean đúng là 1, sai là 0. Clue đếm ràng buộc tổng $s=\sum_{i\in R}x_i$.

Encoder sử dụng cách tổ hợp trực tiếp, được đề bài cho phép với vùng nhỏ. Mỗi clause được sinh từ clue và vùng đầu vào, không viết sẵn công thức cho từng puzzle.

### 3.1. AT_MOST k

Muốn $s\le k$, mọi nhóm $k+1$ ô phải có ít nhất một biến sai. Với mỗi tập con $S\subseteq R$, $\lvert S\rvert=k+1$, tạo clause $\bigvee_{i\in S}\neg x_i$:

$\operatorname{AT\_MOST}(k,R)=\bigwedge_{\substack{S\subseteq R\\\lvert S\rvert=k+1}}\left(\bigvee_{i\in S}\neg x_i\right)$.

Nếu có hơn $k$ biến đúng thì chọn được một nhóm $k+1$ biến đều đúng, làm clause tương ứng sai. Ngược lại, khi có nhiều nhất $k$ biến đúng, mọi nhóm $k+1$ đều chứa biến sai, nên tất cả clause đều đúng.

Với $0\le k\le n$, số clause là $\binom{n}{k+1}$. Khi $k=n$, không có nhóm phù hợp và không cần clause nào.

### 3.2. AT_LEAST k

Muốn $s\ge k$, mọi nhóm $n-k+1$ ô phải có ít nhất một biến đúng. Với mỗi nhóm như vậy, tạo clause dương:

$\operatorname{AT\_LEAST}(k,R)=\bigwedge_{\substack{S\subseteq R\\\lvert S\rvert=n-k+1}}\left(\bigvee_{i\in S}x_i\right)$.

Nếu có ít hơn $k$ biến đúng thì có ít nhất $n-k+1$ biến sai, tạo ra một clause sai. Nếu có ít nhất $k$ biến đúng thì chỉ có nhiều nhất $n-k$ biến sai; mọi nhóm $n-k+1$ đều chứa biến đúng.

Số clause là $\binom{n}{n-k+1}$. Với $k=0$, điều kiện luôn đúng và không sinh clause.

### 3.3. EXACTLY k

Đúng $k$ criminal nghĩa là đồng thời ít nhất $k$ và nhiều nhất $k$:

$\operatorname{EXACTLY}(k,R)=\operatorname{AT\_LEAST}(k,R)\land\operatorname{AT\_MOST}(k,R)$.

Tổng số clause được sinh là $\binom{n}{n-k+1}+\binom{n}{k+1}$.

Trong các công thức đếm này, quy ước $\binom{n}{r}=0$ nếu $r<0$ hoặc $r>n$. Nhờ đó công thức vẫn áp dụng cho các biên $k=0$ và $k=n$. Cả ba encoding không cần biến phụ.

### 3.4. Ví dụ EXACTLY 1 trên hàng ba ô

Với $R=\{A1,B1,C1\}$ của bàn 3×3, đặt $a=C_1$, $b=C_2$, $c=C_3$.

AT_LEAST 1 sinh $(a\lor b\lor c)$. AT_MOST 1 xét ba cặp ô, sinh $(\neg a\lor\neg b)$, $(\neg a\lor\neg c)$ và $(\neg b\lor\neg c)$.

CNF đầy đủ là:

$(a\lor b\lor c)\land(\neg a\lor\neg b)\land(\neg a\lor\neg c)\land(\neg b\lor\neg c)$.

Kết quả encoder:

```python
((1, 2, 3), (-1, -2), (-1, -3), (-2, -3))
```

Số clause là $\binom{3}{3}+\binom{3}{2}=1+3=4$. Chẳng hạn $(a,b,c)=(1,0,0)$ thỏa công thức; $(0,0,0)$ vi phạm clause dương, còn $(1,1,0)$ vi phạm clause của cặp $a,b$.

## 4. Extension PARITY: số criminal chẵn hoặc lẻ

### 4.1. Chuỗi XOR và phép biến đổi sang CNF

XOR của các biến trong vùng cho biết tổng số biến đúng là lẻ hay chẵn. Với $n\ge2$, encoder tạo các giá trị XOR tiền tố cho $x_1,\ldots,x_{n-1}$, sau đó ràng buộc tiền tố cuối với $x_n$.

Để biểu diễn $z\leftrightarrow(u\oplus v)$, dùng bốn clause:

$(u\lor v\lor\neg z)\land(\neg u\lor\neg v\lor\neg z)\land(u\lor\neg v\lor z)\land(\neg u\lor v\lor z)$.

Khi $u=v=0$, clause đầu buộc $z=0$; khi $u=v=1$, clause thứ hai buộc $z=0$. Hai clause còn lại lần lượt buộc $z=1$ cho các trường hợp $(u,v)=(0,1)$ và $(1,0)$. Vì vậy đây là tương đương hai chiều, không chỉ là một phép kéo theo.

Với $n\ge3$, đặt $z_2\leftrightarrow(x_1\oplus x_2)$ và tiếp tục $z_j\leftrightarrow(z_{j-1}\oplus x_j)$ cho $j=3,\ldots,n-1$.

Gọi $p$ là XOR tiền tố cuối; nếu $n=2$ thì $p=x_1$:

- ODD yêu cầu $p\ne x_n$, dùng $(p\lor x_n)\land(\neg p\lor\neg x_n)$.
- EVEN yêu cầu $p=x_n$, dùng $(\neg p\lor x_n)\land(p\lor\neg x_n)$.

Có $n-2$ biến phụ và $4(n-2)+2$ clause với $n\ge2$. Kích thước công thức tăng tuyến tính theo số ô trong vùng.

### 4.2. Biến phụ không làm thay đổi các nghiệm trên nhân vật

Khi cố định các biến chính, $z_2$ được xác định duy nhất bởi $x_1,x_2$. Theo quy nạp, mỗi $z_j$ tiếp theo được xác định duy nhất bởi tiền tố trước và $x_j$.

Do đó, một assignment chính **thỏa clue parity** có đúng một cách mở rộng sang các biến phụ để thỏa toàn bộ CNF. Assignment chính không thỏa clue có **không** cách mở rộng nào: các tiền tố vẫn bị xác định, nhưng ràng buộc chẵn/lẻ cuối bị vi phạm.

Điều này bảo đảm phép biến đổi giữ đúng các nghiệm khi chiếu về biến nhân vật. Khi kiểm tra nghiệm duy nhất của puzzle, chương trình vẫn phải phân biệt nghiệm theo biến chính; `uniqueness.py` hiện tạo blocking clause chỉ trên nhóm biến đó.

### 4.3. Ví dụ và trường hợp biên

Với ODD trên hàng A1, B1, C1 của bàn 3×3, có một biến phụ $z=C_{10}$ biểu diễn $C_1\oplus C_2$. Hai clause cuối yêu cầu $z\ne C_3$. Encoder sinh:

```python
(
    (1, 2, -10), (-1, -2, -10),
    (1, -2, 10), (-1, 2, 10),
    (10, 3), (-10, -3),
)
```

Kết quả có 9 biến chính, 1 biến phụ và 6 clause. Nếu KB có thêm một clue parity ba ô khác, clue tiếp theo nhận biến phụ 11.

| Số ô trong vùng | EVEN | ODD |
|---|---|---|
| 0 | Luôn đúng, không clause | Luôn sai, một clause rỗng |
| 1 | Unit clause âm | Unit clause dương |
| 2 | Hai clause tương đương | Hai clause DIFFERENT |
| Từ 3 trở lên | Chuỗi XOR rồi ràng buộc bằng nhau | Chuỗi XOR rồi ràng buộc khác nhau |

Vùng rỗng ở đây phải xuất phát từ một loại vùng hợp lệ, ví dụ hàng xóm của A1 trên bàn 1×1; danh sách `ExplicitRegion` rỗng vẫn bị từ chối.

## 5. Extension COMPARE: so sánh số criminal giữa hai vùng

### 5.1. Khử phần giao và chuyển sang literal có dấu

Hai vùng $L$ và $R$ được phép giao nhau. Đặt $A=L\setminus R$, $B=R\setminus L$. Các ô chung đóng góp như nhau ở hai vế nên được khử:

$\operatorname{count}(L)-\operatorname{count}(R)=\operatorname{count}(A)-\operatorname{count}(B)$.

Tạo danh sách literal $T$ gồm các $C_i$ với $i\in A$ và các $\neg C_j$ với $j\in B$. Đặt $b=\lvert B\rvert$ và gọi $s_T$ là số literal đúng trong danh sách này. Khi đó:

$s_T=\operatorname{count}(A)+(b-\operatorname{count}(B))$.

Suy ra $\operatorname{count}(L)-\operatorname{count}(R)=s_T-b$. Ba quan hệ trở thành:

| Quan hệ | Ràng buộc trên số literal đúng |
|---|---|
| MORE | $s_T\ge b+1$ |
| FEWER | $s_T\le b-1$ |
| EQUAL | $s_T=b$ |

Encoder tái sử dụng các hàm đếm trên danh sách literal có dấu. Với AT_MOST, thao tác lấy phủ định của literal âm tạo ra literal dương. Sau khi khử phần giao, mỗi biến chỉ xuất hiện một lần trong danh sách đếm này. COMPARE không tạo biến phụ.

### 5.2. Ví dụ có hai vùng giao nhau

Xét $L=\{A1,B1,C1\}$ và $R=\{B1,A2\}$ trên bàn 3×3. Khử ô chung B1, còn $A=\{A1,C1\}$ và $B=\{A2\}$. Danh sách literal là $(C_1,C_3,\neg C_4)$, với $b=1$.

MORE yêu cầu ít nhất 2 literal đúng, nên mọi nhóm 2 literal phải có một literal đúng:

$(C_1\lor C_3)\land(C_1\lor\neg C_4)\land(C_3\lor\neg C_4)$.

Encoder sinh `((1, 3), (1, -4), (3, -4))`.

FEWER yêu cầu nhiều nhất 0 literal đúng, nên cả ba literal phải sai. Công thức là $\neg C_1\land\neg C_3\land C_4$, tương ứng `((-1,), (-3,), (4,))`.

EQUAL yêu cầu đúng 1 literal đúng, cho kết quả:

```python
((1, 3, -4), (-1, -3), (-1, 4), (-3, 4))
```

Cả ba công thức đều không chứa biến của B1, vì giá trị của ô chung không ảnh hưởng chênh lệch số criminal giữa hai vùng.

### 5.3. Các quan hệ hằng đúng hoặc hằng sai

Nếu $L=R$, danh sách literal sau khử là rỗng: EQUAL luôn đúng, MORE và FEWER luôn sai. Đây là clue hợp lệ về tham số, không phải lỗi định dạng.

Các ngưỡng suy ra trong COMPARE có thể nằm ngoài khoảng đếm. Hàm nội bộ xử lý AT_LEAST với ngưỡng không dương là đúng, ngưỡng lớn hơn số literal là sai; AT_MOST với ngưỡng âm là sai, ngưỡng ít nhất bằng số literal là đúng. Điều này khác với việc nhập `CountClue` có $k$ ngoài $[0,n]$, vốn bị từ chối theo contract.

## 6. Xây dựng knowledge base và thống kê CNF

Với $V_t=state.revealed$, knowledge base tại bước $t$ là:

$KB_t=\left(\bigwedge_{q\in V_t}\operatorname{CNF}(q.clue)\right)\land\left(\bigwedge_{q\in V_t}\ell(q.cell,q.status)\right)$.

Trong đó $\ell$ là unit literal dương cho CRIMINAL, âm cho INNOCENT. Status công khai bao gồm các thẻ ngửa ban đầu và các verdict được chấp nhận sau đó. Clue đã lộ luôn được xem là đúng, kể cả khi chủ thẻ là criminal; không thêm điều kiện phụ thuộc status chủ thẻ.

`build_knowledge_base(state: PublicState)` chỉ duyệt các thẻ đã lộ. Hàm không nhận `Puzzle`, không đọc đáp án hoặc clue của thẻ đang úp. Ví dụ, ở trạng thái ban đầu của `sample_3x3.json`, B2 là thẻ ngửa Innocent và cho biết A1, C1 có đúng 0 criminal. KB chỉ có `((-1,), (-3,), (-5,))`; clue parity còn ẩn ở A2 chưa được mã hóa.

Đối tượng `CNF` cung cấp:

- `num_primary`: luôn bằng $N^2$.
- `num_auxiliary`: tổng số biến phụ đã cấp cho các clue parity công khai, tức $\sum_q\max(n_q-2,0)$ với $n_q$ là kích thước vùng của mỗi clue parity.
- `num_vars`: tổng biến chính và phụ.
- `num_clauses`: số clause thật sự trong `clauses`.

Số clause của KB bằng tổng clause các clue đã lộ cộng số thẻ đã lộ, vì mỗi status thêm một unit clause. Đây là số clause được sinh trước khi solver đơn giản hóa; clause trùng vẫn được tính, và clause rỗng cũng được tính là một clause.

## 7. Kiểm tra tham số và giới hạn tài nguyên

### 7.1. Validation

Parser của core kiểm tra cấu trúc JSON. `validate_clue` tiếp tục kiểm tra các điều kiện ngữ nghĩa và bảo vệ cả trường hợp đối tượng clue được tạo trực tiếp bằng Python:

| Đầu vào | Điều kiện kiểm tra |
|---|---|
| FACT | Ô thuộc bàn, status là enum `Status` |
| SAME, DIFFERENT | Hai ô thuộc bàn và khác nhau |
| CountClue | Kind là `CountKind`; $k$ là số nguyên, không phải Boolean; $0\le k\le n$ |
| PARITY | Parity là `EVEN` hoặc `ODD` theo enum; region hợp lệ |
| COMPARE | Relation hợp lệ; cả hai region hợp lệ, được phép giao nhau hoặc trùng nhau |
| Row, column, neighbors | Hàng, cột hoặc ô trung tâm thuộc bàn; tham số có kiểu phù hợp |
| ExplicitRegion | Danh sách ô không rỗng, không trùng và mọi ô thuộc bàn |

Hàng xóm gồm cả kề cạnh lẫn kề góc và loại trừ chính ô trung tâm. Hàng xóm của ô duy nhất trên bàn 1×1 là một vùng rỗng hợp lệ. Với vùng này, CountClue chỉ chấp nhận $k=0$.

Tham số clue sai gây `PuzzleFormatError`; lỗi ô hoặc vùng được giữ dưới dạng `InvalidCellError` hoặc `InvalidRegionError`. Trường hợp clue đúng định dạng nhưng bất khả thi, chẳng hạn MORE giữa hai vùng trùng nhau, được mã hóa thành mâu thuẫn để solver xử lý.

### 7.2. Giới hạn 100.000 clause mỗi clue

[PR #22](https://github.com/cpgod36/griductive-solver/pull/22) bổ sung `MAX_CLAUSES_PER_CLUE = 100_000` vào encoder. Trước khi cấp phát các tổ hợp, validation tính trước số clause của CountClue và COMPARE. Nếu số dự kiến **lớn hơn** 100.000, hàm báo `PuzzleFormatError`; đúng 100.000 không bị từ chối chỉ vì ngưỡng này.

Ước lượng của CountClue dùng các công thức ở mục 3. Với COMPARE, đặt $m=\lvert L\mathbin{\triangle}R\rvert$ và $b=\lvert R\setminus L\rvert$, rồi tính kích thước AT_LEAST/AT_MOST tương ứng với quan hệ trong mục 5. Các ngưỡng hằng đúng cho 0 clause, ngưỡng hằng sai cho 1 clause rỗng.

Ví dụ EXACTLY 12 trên 25 ô cần $\binom{25}{13}+\binom{25}{14}=5.200.300+4.457.400=9.657.700$ clause. Encoder từ chối trước khi sinh gần mười triệu tuple, tránh tiêu tốn bộ nhớ và làm treo xử lý puzzle hoặc máy chủ web.

Giới hạn này bảo vệ encoding tổ hợp; PARITY có kích thước tuyến tính, FACT và hai clue nhị phân có kích thước hằng. Đây là giới hạn **mỗi clue**, không phải giới hạn tổng số clause trong KB hoặc bảo đảm về thời gian chạy SAT. Việc vượt ngưỡng là lỗi tài nguyên đầu vào, không phải kết luận UNSAT. Chương trình không cắt bớt clause để cố chấp nhận clue lớn.

## 8. Evaluator độc lập và bằng chứng kiểm thử

### 8.1. Ngữ nghĩa trực tiếp

`evaluate_clue(clue, board, assignment)` nhận clue hợp lệ và phép gán đầy đủ các ô sang enum `Status`. Hàm kiểm tra assignment thiếu ô hoặc chứa status sai, sau đó:

- FACT so sánh status tại ô.
- SAME/DIFFERENT so sánh hai status.
- Các clue đếm cộng số ô CRIMINAL trong vùng rồi so với $k$.
- PARITY kiểm tra phần dư của số criminal khi chia 2.
- COMPARE đếm riêng hai vùng gốc rồi so sánh trực tiếp.

Evaluator không import hoặc gọi encoder, không xây CNF và không gọi SAT solver. Đặc biệt, evaluator của COMPARE đếm hai vùng gốc thay vì lặp lại phép khử vùng của encoder, giúp hai cách tính kiểm tra chéo nhau.

### 8.2. So khớp mọi assignment trên bàn nhỏ

Với clue $\varphi$, gọi $\alpha$ là assignment biến chính, $\beta$ là assignment biến phụ và $F_\varphi$ là CNF được sinh. Điều kiện kiểm tra là:

$\operatorname{evaluate}(\varphi,\alpha)=\operatorname{True}\iff\exists\beta:F_\varphi(\alpha,\beta)=\operatorname{True}$.

Khi không có biến phụ, test đánh giá trực tiếp CNF dưới $\alpha$. Với PARITY trên bàn nhỏ, test duyệt mọi $\beta$ và kiểm tra số cách mở rộng bằng 1 nếu evaluator đúng, bằng 0 nếu evaluator sai. Không cố định tùy ý biến phụ khi so sánh.

| File test | Nội dung kiểm tra |
|---|---|
| `test_encoder.py` | Sáu loại cơ bản trên mọi assignment của bàn 3×3 cho các trường hợp clue được chọn; tham số sai; KB công khai |
| `test_encoder_extensions.py` | Parity trên mọi assignment chính và phụ cho các vùng được chọn; compare trên các cặp vùng 3×3; mọi cặp tập ô không rỗng của bàn 2×2 và cả ba quan hệ |
| `test_evaluator.py` | Ví dụ tính tay, assignment thiếu/sai, và evaluator vẫn hoạt động khi các hàm encoder bị thay bằng hàm báo lỗi |
| `test_hardening.py` | Ước lượng số clause khớp kết quả sinh; từ chối clue quá lớn; chấp nhận vùng thông thường |
| `test_architecture.py` | Chặn phụ thuộc sai tầng, truy cập dữ liệu puzzle ẩn và thư viện SAT/logic bị cấm |

Một bàn 3×3 có $2^9=512$ assignment chính. Bộ test extension còn kiểm tra vùng rỗng hợp lệ, vùng một/hai ô, hai vùng trùng hoặc chứa nhau, các dải biến phụ tách biệt, tính xác định qua nhiều lần gọi và parity trên 25 ô.

Test thay đổi status/clue còn ẩn rồi xác nhận KB không đổi. Test tích hợp encoder, DPLL và GameEngine giải cả `sample_core_3x3.json` và `sample_3x3.json` bằng các verdict được chứng minh, không đoán. Việc vét cạn mọi assignment được giới hạn ở bàn nhỏ; kiểm tra parity 5×5 chỉ dùng một số assignment, không duyệt đủ $2^{25}$ trường hợp.

### 8.3. Kết quả đối chiếu hiện tại

Ngày 23/11/2026, chạy trong `Source/` bằng Python 3.12.10 của môi trường `.venv`:

```powershell
.\.venv\Scripts\python.exe -m pytest tests
```

Kết quả: **692 passed**, không có test bị bỏ qua. Đây là tổng test của toàn dự án tại mã nguồn tham chiếu, không phải tất cả đều do Long viết.

Ngoài bộ test, các ví dụ EXACTLY 1, PARITY ODD và ba quan hệ COMPARE trong báo cáo đã được đối chiếu trực tiếp với output encoder. Ví dụ 9.657.700 clause cũng được kiểm tra bằng phép tính tổ hợp và thông báo từ chối của validation, không cấp phát công thức quá lớn.

## 9. Phụ lục sử dụng AI

### 9.1. Công cụ và phạm vi hỗ trợ

Trong phần việc này, OpenAI Codex được sử dụng để đọc yêu cầu và contract, lập kế hoạch, hỗ trợ sinh/chỉnh sửa encoder, evaluator và test, thực thi kiểm tra, cũng như soạn bản thảo báo cáo này. Các phép biến đổi CNF và kết quả được đối chiếu với mã nguồn, ngữ nghĩa trực tiếp và kiểm thử.

AI được dùng trong quá trình phát triển. Khi chương trình chạy, clue được chuyển tự động thành CNF và giải bằng DPLL của dự án; thuật toán chính không gọi mô hình ngôn ngữ hoặc thư viện SAT/SMT có sẵn.

Giới hạn clause mô tả tại mục 7 là thay đổi tích hợp do Cao bổ sung trong PR #22; báo cáo ghi nhận thay đổi đó để phản ánh đúng phiên bản hiện tại.

### 9.2. Các prompt chính

Các câu dưới đây được trích từ hội thoại thực tế. Những prompt ngắn được hiểu trong ngữ cảnh phân công và kế hoạch đã trao đổi trước đó.

| Giai đoạn | Prompt của người dùng | Mục đích sử dụng |
|---|---|---|
| Đọc yêu cầu | “rồi, đọc các tài liệu trong này, xem công việc của nhân vật Long, và cho biết cần chuẩn bị gì, kế hoạch làm việc cụ thể là gì” | Xác định trách nhiệm và các mốc bàn giao |
| Mốc 12/11 | “okay giờ có thể bắt đầu làm phần việc 12/11 của long chưa” | Triển khai sáu loại clue, evaluator và test theo kế hoạch |
| Lập kế hoạch 17/11 | “phân tích công việc của long vào ngày 17 cho tôi, hình thành kế hoạch hoàn thiện công việc ngày 17 cho tôi” | Phân tích parity, compare và quản lý biến phụ |
| Thực hiện extension | “bắt đầu thực hiện được chưa” | Bắt đầu triển khai phần 17/11 đã thống nhất |
| Kiểm tra extension | “công việc ngày 17 thật sự chuẩn chưa” | Review contract và chạy thêm kiểm tra độc lập |
| Báo cáo | “okay làm đi” | Soạn `docs/BAO_CAO_LONG.md` theo issue #24 sau khi thống nhất phần việc kế tiếp |

Các prompt và phản hồi cần được lưu cùng lịch sử làm việc để phục vụ phụ lục chung của nhóm. Nội dung báo cáo phải tiếp tục được thành viên phụ trách và người review đối chiếu trước khi ghép vào Report.pdf.

## 10. Tài liệu và mã nguồn đối chiếu

1. [Đề bài dạng Markdown, mục 3.2, 3.3, 4.2 và 4.6](AI%20-%20Project%202.md).
2. [Contract core: vùng, clue, CNF và ghi chú tích hợp](CORE.md).
3. [Phân công và lịch bàn giao](PHAN_CONG.md).
4. [Encoder hiện thực các công thức và giới hạn clause](../Source/deduction/logic/encoder.py).
5. [Evaluator ngữ nghĩa trực tiếp](../Source/deduction/logic/evaluator.py).
6. [CNF và quy ước literal](../Source/deduction/core/cnf.py).
7. [Kiểm thử encoder cơ bản](../Source/tests/test_encoder.py), [extension](../Source/tests/test_encoder_extensions.py), [evaluator](../Source/tests/test_evaluator.py) và [giới hạn tài nguyên](../Source/tests/test_hardening.py).
8. [PR #7: encoder cơ bản](https://github.com/cpgod36/griductive-solver/pull/7), [PR #12: hai extension](https://github.com/cpgod36/griductive-solver/pull/12), [PR #22: kiểm tra chéo và bảo vệ tài nguyên](https://github.com/cpgod36/griductive-solver/pull/22).
