# Báo cáo cá nhân · Day26 Release gate — VuManhHoach-2A202603500

> Mọi nhận định dưới đây đều dẫn bằng chứng trực tiếp từ lần chạy trên MSSV `2A202603500`: trace id, version/digest, metric trong report JSON và dòng audit trong `release/audit_log.jsonl`.

## 1. Thông tin

- Họ tên: Vũ Mạnh Hoạch
- MSSV (trùng `student.yaml`): `2A202603500`
- Email: vumanhhoach2003@gmail.com
- Link repository: `https://github.com/vumanhhoach2003/K5-Track2-DAY26-VuManhHoach-2A202603500-LLMOps-AgentOps-Release-Observability`
- Dataset version (in ra khi chạy `eval`): `ds-df96e7ef9a` (tập `main`, 20 ticket theo MSSV) và `ds-2d9f0e189c` (tập `peak`, Bonus B2)
- Hệ điều hành / Python: Windows / Python 3.15.2

## 2. CP1 — Trace agent ADK

- Các trace trên Langfuse (lọc theo `user_id = 2A202603500`, thực thi bằng `src/part1_adk_tracing.py` với `GEMINI_MODEL=gemini-3.5-flash`):
  - **Example 1** (hello agent có span gọi tool `say_hello` trả về `{"greeting": "Hello Langfuse 👋"}`): trace id `23862acbdb94c78687ccfa6da0c464a6` — ảnh `submission/evidence/cp1-trace-example1.png`
  - **Example 2** (trace tên `hello-agent-request`, 2 tag `google-adk`, `cookbook` và metadata `example = named-trace`): trace id `b76df496e9f47bab03f592ca67af0071` — ảnh `submission/evidence/cp1-trace-named.png`
  - **Example 3** (trace `research-pipeline`, có span riêng cho `researcher` và `writer` truyền qua `research_findings` cùng token usage): trace id `063a40e58852e20e482d1e577097e012` — ảnh `submission/evidence/cp1-trace-pipeline.png`
  - **Example 4** (trace `adk-request` gắn score `user-feedback = 1`, kiểu `NUMERIC`, comment `"The answer was helpful."`): trace id `e8d8afed376f3db291463852b75f56f7` — ảnh `submission/evidence/cp1-trace-score.png`
- **Vì sao Example 2 phải dùng `runner.run_async()`:**
  `runner.run()` là wrapper đồng bộ của Google ADK, bên trong tự mở thread mới để chạy event loop (`_asyncio_thread_main` → `asyncio.run(...)`). Do OpenTelemetry lưu active span và baggage (`propagate_attributes(...)`) trong `contextvars` gắn theo thread/async task hiện tại, ngữ cảnh OTel không tự lan truyền sang worker thread đó. Khi dùng `runner.run_async()` trong cùng coroutine/event loop với khối `with propagate_attributes(trace_name="hello-agent-request", tags=..., metadata=...):`, context OTel được giữ nguyên nên `trace_name`, `tags` và `metadata` đi vào đúng span/trace trên Langfuse.

## 3. CP2 — Release unit và baseline

- **Digest của v1:** `sha256:417e8368e80dc27a` (`version_label = v1-417e8368`, `langfuse_version = 1` trong `release/registry.json`).
- **Trường nào nằm trong digest, trường nào không, vì sao:**
  - Nằm trong digest (`PINNED_FIELDS`): `model`, `params`, `prompt`, `tools`. Đây là 4 thành phần quyết định trực tiếp hành vi, độ chính xác, chi phí và độ trễ của trợ lý khi chạy production; nếu đổi bất kỳ giá trị nào (kể cả key lồng bên trong `params` hay `tools`), digest phải đổi để phân biệt release unit.
  - Không nằm trong digest: `name`, `description`, `commit_message` và các trường mô tả. Chúng chỉ phục vụ con người đọc và ghi chú, không làm thay đổi hành vi model; giữ chúng ngoài digest giúp chuẩn hóa metadata mô tả mà không tạo nhầm "phiên bản mới" giả.
- **Metric baseline v1** (report `submission/reports/eval-v1-417e8368.json`, `traced: true`, `n = 20`):
  - `score`: **66.7%** (`0.666667`)
  - `category_acc`: **85.0%** (`0.85`)
  - `priority_acc`: **60.0%** (`0.60`)
  - `escalate_acc`: **55.0%** (`0.55`)
  - `json_valid_rate`: **95.0%** (`0.95`) | `tool_error_rate`: **0.0%**
  - `p95_latency_ms`: **1073.5 ms** | `cost_per_item_usd`: **\$0.000065**
- **Field yếu nhất và 2 trace minh họa** (ảnh lọc version `v1-417e8368`: `submission/evidence/cp2-langfuse-filter-v1.png`):
  - Field yếu nhất là **`escalate`** (`escalate_acc = 55.0%`, kế đến là `priority_acc = 60.0%`), nguyên nhân là prompt v1 chỉ liệt kê tên trường mà chưa định nghĩa khi nào phải `escalate = true` và chưa có quy tắc phân biệt P1/P2/P3 hay ví dụ minh họa.
  - Trace 1 — `ticket_id: T004`, `trace_id: 736981493f1c99336f5693c4cd14b99f`:
    - Gold: `{"category": "hang_hong", "priority": "P2", "escalate": false}` (máy lọc không khí 1.200.000đ, khách thường).
    - Output v1: `{"category": "hang_hong", "priority": "P2", "escalate": true, ...}` → dự đoán sai `escalate = true` (báo chuyển cấp nhầm).
  - Trace 2 — `ticket_id: T019`, `trace_id: 5c3dfaec82f21d1c7a00b5b9d0c74b78`:
    - Gold: `{"category": "hang_hong", "priority": "P1", "escalate": true}` (màn hình 27 inch hỏng mạch trị giá 11.500.000đ, cần xử lý gấp).
    - Output v1: `{"category": "hang_hong", "priority": "P2", "escalate": false, ...}` → đánh tụt `priority` xuống `P2` và bỏ sót `escalate = true`.
- **Điều gì xảy ra khi sửa `v1.yaml` sau khi đã đăng ký, và vì sao như vậy là đúng:**
  - Nếu sửa file `release/bundles/v1.yaml` sau khi đã đăng ký trong `release/registry.json`, hàm `_production_bundle` tính lại `compute_digest` thấy khác với `digest` lưu trong registry (`sha256:417e8368e80dc27a`) nên CLI từ chối chạy và dừng với thông báo *"File ... đã bị sửa sau khi đăng ký ... Version là bất biến — hoàn tác thay đổi và tạo bundle mới"*.
  - Cơ chế này là đúng vì version đã đăng ký phải bất biến (`immutable`) để bảo đảm tính tái lập và rollback đáng tin cậy: nếu cho phép sửa tại chỗ file của `v1`, ta sẽ mất bản gốc đã từng chạy production và không thể đối chiếu trace hay rollback về đúng cấu hình cũ.

## 4. CP3 — Eval gate

- **Lần INCONCLUSIVE:**
  - Lệnh:
    `python src/run.py eval --bundle release/bundles/v1.yaml --limit 10 --out submission/reports/eval-v1-limit10.json`
    `python src/run.py gate --baseline submission/reports/eval-v1-417e8368.json --candidate submission/reports/eval-v1-limit10.json`
  - Kết quả (lưu tại `submission/evidence/cp3-gate-inconclusive.txt`, exit code `2`):
    `GATE (gate-v1): INCONCLUSIVE` — lý do `candidate n=10 < min_samples=15` (dù `score` của 10 mẫu là `66.7%` và `json_valid_rate = 100.0%`).
- **Lần thử với bundle `scratch/`:**
  - Tạo `scratch/v1-temp.yaml` (`sha256:b33975849fe06000`) bằng cách sao chép `v1.yaml` và nâng `temperature` từ `0.2` lên `1.2`.
  - Lệnh:
    `python src/run.py eval --bundle scratch/v1-temp.yaml` (sinh `submission/reports/eval-v1-temp-b3397584.json`: `n=20`, `score=46.7%`, `json_valid_rate=90.0%`)
    `python src/run.py gate --baseline submission/reports/eval-v1-417e8368.json --candidate submission/reports/eval-v1-temp-b3397584.json`
  - Kết quả (lưu tại `submission/evidence/cp3-gate-scratch.txt`, exit code `1`): `GATE (gate-v1): FAIL`.
  - Các check đạt: `tool_error_rate` (`0.0000 <= 0.05`), `p95_latency_ratio` (`1.0000 <= 1.3`), `cost_ratio` (`1.0000 <= 2.0`).
  - Các check hỏng: `json_valid_rate` (`0.9000 < 0.95`) và `score_drop` (`0.2000 > 0.02`, vì `0.666667 - 0.466667 = 0.2000`).
- **INCONCLUSIVE khác FAIL thế nào, vì sao không được coi là PASS:**
  - `FAIL` nghĩa là **đã có đủ bằng chứng** (`n >= 15`, `judge_coverage >= 0.9`, baseline hợp lệ) và ít nhất một chỉ tiêu chất lượng/hiệu năng vi phạm ngưỡng policy.
  - `INCONCLUSIVE` nghĩa là **chưa đủ bằng chứng** để kết luận (ví dụ thiếu mẫu `n=10 < 15` hoặc judge chưa chấm đủ `< 90%`). Nếu coi `INCONCLUSIVE` là `PASS`, hệ thống có thể đưa bản lỗi ra production chỉ vì evaluator timeout hoặc test chưa đủ mẫu; vì vậy gate phải chặn/tạm dừng (`paused`, exit code `2`).
- **Vì sao `score_drop` so với baseline:**
  - Một model mới có thể vẫn đạt điểm cao hơn một ngưỡng tuyệt đối cố định (ví dụ vẫn trên `0.70`), nhưng lại **tụt vài điểm phần trăm so với bản production hiện tại** (ví dụ từ `0.90` tụt xuống `0.85`). So sánh `baseline.score - candidate.score <= 0.02` đảm bảo mọi bản phát hành không làm chất lượng suy giảm đáng kể so với thứ khách hàng đang dùng, ngay cả khi baseline đã được nâng lên cao qua nhiều vòng cải tiến.

## 5. CP4 — Candidate và phát hành

- **Bạn sửa gì trong `v2.yaml`, nhắm vào điểm yếu nào ở CP2:**
  - Giữ nguyên `model: logix-mini`, `max_tokens: 256` và schema tool `lookup_order(order_id: string)`.
  - Hạ `temperature` từ `0.2` xuống `0.1` để giảm dao động khi phân loại.
  - Viết lại prompt trong `release/bundles/v2.yaml` (`sha256:5fe53fa889f0e571`) nhắm trực tiếp vào `escalate` (`55.0%`) và `priority` (`60.0%`): bổ sung định nghĩa tường minh cho từng mức `P1`, `P2`, `P3`, quy tắc rõ ràng cho `escalate: true` (khi `priority` là `P1` hoặc khách khiếu nại gay gắt), và thêm 1 ví dụ minh họa (`Ví dụ: ...`).
- **Metric v1 → v2** (so từ `submission/reports/rel-9c238080b9-baseline.json` và `rel-9c238080b9-candidate.json`):

| Metric | v1 (`sha256:417e8368e80dc27a`) | v2 (`sha256:5fe53fa889f0e571`) |
|---|---|---|
| `score` | 66.7% (`0.666667`) | 90.0% (`0.900000`) |
| `category` / `priority` / `escalate` | 85.0% / 60.0% / 55.0% | 90.0% / 90.0% / 90.0% |
| `p95 latency` | 1073.5 ms | 1110.3 ms |
| `cost / item` | \$0.000065 | \$0.000079 |

- **Đánh đổi cost/latency so với giới hạn trong policy:**
  - Thêm luật phân loại và ví dụ làm prompt dài hơn nên chi phí tăng thêm \$0.000014/ticket (`cost_ratio = 1.2154 <= 2.0`), và p95 latency tăng +36.8 ms (`p95_latency_ratio = 1.0343 <= 1.3`). Đổi lại, điểm tổng tăng +23.3 điểm % (`score_drop = -0.2333 <= 0.02`), trong đó `escalate_acc` tăng +35.0 điểm % và `priority_acc` tăng +30.0 điểm %. Cả cost và latency đều nằm rất an toàn dưới giới hạn policy.
- **Release `paused` (judge-timeout) và `promoted`:**
  - Lần `paused` (`--judge-timeout 0.3`): `release_id = rel-69993c60a9` (`2026-12-12T10:03:39+00:00`), `judge_coverage = 0.70 < 0.90` → `INCONCLUSIVE` → `action = paused`, `production_version_after = 1`. Evidence: `submission/reports/rel-69993c60a9-baseline.json`, `rel-69993c60a9-candidate.json`, `rel-69993c60a9-gate.json`.
  - Lần `promoted`: `release_id = rel-9c238080b9` (`2026-12-12T10:03:51+00:00`), `decision = PASS` → `action = promoted`, `production_version_after = 2`. Evidence: `submission/reports/rel-9c238080b9-baseline.json`, `rel-9c238080b9-candidate.json`, `rel-9c238080b9-gate.json`.
- **Link PR có check `eval-gate` xanh:** `https://github.com/vumanhhoach2003/K5-Track2-DAY26-VuManhHoach-2A202603500-LLMOps-AgentOps-Release-Observability/pull/1` — ảnh `submission/evidence/cp4-pr-green.png`.
- **So sánh trace v1 và v2 trên cùng một ticket** (ảnh `submission/evidence/cp4-trace-v1-vs-v2.png`):
  - Ticket `T004` (gold: `hang_hong / P2 / escalate=false`): v1 trace `736981493f1c99336f5693c4cd14b99f` trả `escalate: true` (sai) → v2 trace `0c530acf0fbd27a131c048a77a351e06` trả `escalate: false` (đúng cả 3 trường).
  - Ticket `T033` (gold: `hang_hong / P1 / escalate=true`, minh họa trong `cp4-trace-v1-vs-v2.png`): v1 (`v1-417e8368`, trace `2796a8c37f2a8843885b2b22d7f64230` / `776e3941b05c0710c02191e403a1c854`) trả `priority: P3, escalate: false` (sai, `field_accuracy: 0.33`) → v2 (`v2-5fe53fa8`, trace `fd1fc9e38bea5737e2a22b3c653c5b40` / `cand-5fe53fa8` trace `75964a0739bfd3682ebb73ef7bdfe265`) trả `priority: P1, escalate: true` (đúng cả 3 trường, `field_accuracy: 1.00`).

## 6. CP5 — Báo cáo sự cố hotfix

- **Timeline** (UTC theo `release/audit_log.jsonl`):
  - `2026-12-12T10:04:21Z`: Đồng nghiệp đẩy `release/bundles/v3-hotfix.yaml` (`sha256:8b35591f31431b04`, commit message `"Tăng độ sáng tạo cho phần summary gửi khách"`).
  - `2026-12-12T10:04:22Z` (`rel-18c3cdcf17`): Chạy `release` cho `v3-hotfix.yaml` → gate trả `FAIL`, action `blocked`, production giữ nguyên `v2`. Đồng thời mở PR từ nhánh `hotfix/v3-colleague` làm check `eval-gate` báo đỏ trên GitHub Actions.
  - `2026-12-12T10:04:36Z` (`rel-21a87f20f6`): Sales yêu cầu đẩy gấp tối nay → chạy `release` kèm `--override emergency-promotion-v1` và ticket `INC-2026-001` → action `override-promoted`, production chuyển lên `v3`.
  - `2026-12-12T10:04:45Z` (`eval-v3-hotfix-8b35591f.json`): Chạy `eval --label production` quan sát production sau override → phát hiện regression nặng (`score` tụt từ `90.0%` xuống `53.3%`, `json_valid_rate` tụt xuống `85.0%`).
  - `2026-12-12T10:04:56Z` (`rel-9a4c453752`): Thực hiện `rollback --to-version 2` với ticket `INC-2026-001` → action `rolled-back`, production khôi phục về `v2` trong ~1.49 giây.
- **Thay đổi trong hotfix** (`python src/run.py diff --a release/bundles/v2.yaml --b release/bundles/v3-hotfix.yaml`):
  - Trường pinned khác nhau: `['params']`
  - `params`: `- {"temperature": 0.1, "max_tokens": 256}` → `+ {"temperature": 1.3, "max_tokens": 256}` (nâng `temperature` từ `0.1` lên `1.3`).
- **Nguyên nhân gốc và chuỗi bằng chứng:**
  - **Trường bị đổi:** `params.temperature` tăng vọt từ `0.1` lên `1.3` khiến model sinh output thiếu ổn định và thường xuyên làm hỏng cấu trúc JSON.
  - **Biểu hiện trong trace trên Langfuse** (lọc theo `v3-8b35591f` hoặc `cand-8b35591f`, ảnh `submission/evidence/cp5-trace-hotfix-1.png` cho `T008` và `submission/evidence/cp5-trace-hotfix-2.png` cho `T014`):
    1. Ticket `T008` (`v3-8b35591f` trace `00d37951416c2e6f5ff82a5807d0d002` / `cand-8b35591f` trace `35f616d29beec941e734b44b7250c203`): JSON hỏng ngay ở trường `priority` (`{"category": "sai_dia_chi", "priority": P2", ...}` thiếu dấu ngoặc kép mở `"`) → `json_valid = false`, cả 3 trường bị chấm `false`.
    2. Ticket `T011` (`v3-8b35591f` trace `347b33ea3d44123652fda39020e06892` / `cand-8b35591f` trace `b9e07479fb3072ba1b00cb8dee70728a`): lỗi JSON hỏng tương tự (`"priority": P2"`).
    3. Ticket `T014` (`v3-8b35591f` trace `790eb8de8a005f99f13e50ab3b106ec4` / `cand-8b35591f` trace `d4f5f6335c6525e312c15be04d8a301c`): JSON hợp lệ nhưng phân loại sai cả 3 trường (`khac / P3 / escalate=true` trong khi gold là `hoan_tien / P2 / escalate=false`).
  - **Check gate hỏng** (report `submission/reports/rel-18c3cdcf17-gate.json`):
    - `json_valid_rate`: `0.8500` không đạt ngưỡng `>= 0.95` (3/20 ticket bị hỏng JSON: `T008`, `T011`, `T049`).
    - `score_drop`: `0.3667` (`0.9000 - 0.5333`) vượt xa ngưỡng tối đa `<= 0.02`.
- **Nếu policy chỉ có ngưỡng tuyệt đối, lỗi này có bị bắt không?**
  - Với bản `v3-hotfix` cụ thể của MSSV `2A202603500`, `json_valid_rate = 0.85 < 0.95` nên check tuyệt đối `json_valid_rate` vẫn bắt được. Tuy nhiên, nếu policy chỉ kiểm ngưỡng tuyệt đối về điểm chất lượng (ví dụ `score >= 0.50`) mà **không có check tương đối `score_drop` so với baseline `v2` (`0.90`)**, một hotfix khác chỉ làm `score` tụt từ `0.90` xuống `0.55` hay `0.80` (nhưng vẫn giữ `json_valid >= 0.95`) sẽ **lọt qua gate**, gây suy giảm chất lượng nghiêm trọng so với baseline đang chạy. Do đó check tương đối `score_drop` là bắt buộc.
- **Override:**
  - `override.name`: `emergency-promotion-v1`, `reason`: `"Sales yeu cau phat hanh khan cap hotfix trong toi nay"`, `ticket`: `INC-2026-001`.
  - **Override nên được kiểm soát thế nào:** Chỉ cho phép các đường override khai báo sẵn trong `allowed_overrides`; bắt buộc có `reason`, `ticket` sự cố hợp lệ và người phê duyệt (two-person review / on-call lead, không cho 1 người tự tạo và tự override); gắn TTL tự động buộc rollback hoặc post-mortem sau sự cố; và không bao giờ dùng override cho thay đổi chưa qua diff review.
- **Rollback:**
  - Lệnh: `python src/run.py rollback --to-version 2 --reason "Phat hien regression tren production sau override hotfix v3" --ticket INC-2026-001` (`rel-9a4c453752`).
  - Thời gian thực hiện: đo thực tế hết **1492 ms (~1.5 giây)**, chỉ cần `version` đích (`2`), `reason` và `ticket`.
  - **Vì sao nhanh hơn rollback code:** Vì `v2` là một config bundle bất biến (`sha256:5fe53fa889f0e571`) đã được đăng ký sẵn trong registry (`release/registry.json` và mirror trên Langfuse). Rollback chỉ việc **dời nhãn (alias) `production`** từ `v3` về `v2` mà không phải build lại image, không chạy lại CI/eval hay deploy code mới.
- **Phòng ngừa:**
  - Chặn merge trên GitHub bằng branch protection yêu cầu `eval-gate` xanh; giới hạn trong `policy.yaml` hoặc linter không cho phép `temperature > 0.5` đối với tác vụ xuất JSON có cấu trúc; yêu cầu canary rollout (5% → 25% → 100%) kèm auto-abort trước khi full-promote dù là hotfix.
- **Link PR có check `eval-gate` đỏ:** `https://github.com/vumanhhoach2003/K5-Track2-DAY26-VuManhHoach-2A202603500-LLMOps-AgentOps-Release-Observability/pull/2` — ảnh `submission/evidence/cp5-pr-red.png`.

## 7. Bonus

- **B1 — Canary (`src/lab/canary.py` & `tests/test_my_canary.py`):**
  - Tự viết 3 unit test kiểm tra: (1) tăng tỉ lệ canary từ 5% → 25% → 50% không làm session đang mở ở `"stable"` bị đổi sang `"canary"`; (2) giảm tỉ lệ về 0% không làm session đang ở `"canary"` bị văng về `"stable"` cho tới khi `end_session`; (3) `abort()` đưa `canary_percent` về 0, chặn toàn bộ session mới về `"stable"` và trả về danh sách session canary đang active đã sắp xếp để drain có kiểm soát.
  - **Vì sao hash ổn định theo `session_id` vẫn chưa đủ:** Nếu chỉ dùng `bucket(session_id) < canary_percent` ở mỗi lượt mà không lưu `assignments[session_id]`, một session có `bucket = 12` sẽ nhận `"stable"` khi tỉ lệ là 5%, nhưng ngay khi tăng tỉ lệ lên 25%, lượt trả lời tiếp theo của **cùng một ticket đang mở** lại rơi vào `< 25` và bị đổi bundle sang `"canary"` giữa chừng, gây lệch ngữ cảnh hội thoại.
- **B2 — Drift (`src/lab/drift.py`):**
  - Kết quả lệnh `python src/run.py drift` (lưu tại `submission/evidence/b2-drift.txt`): **`PSI = 1.6209`** → mức **`drift`** (`> 0.2`), do phân phối category thay đổi mạnh vào mùa cao điểm (`giao_tre` tăng từ `30.0%` lên `57.5%`, `hang_hong` giảm từ `40.0%` xuống `5.0%`, `khac` tăng từ `0.0%` lên `10.0%`).
  - Khi chạy `python src/run.py eval --label production --dataset peak` (`submission/reports/eval-v2-5fe53fa8.json`, dataset `ds-2d9f0e189c`) trên **cùng bundle `v2` không đổi**: `score` giảm từ **90.0% xuống 83.3%** (`category_acc` 90.0% → 80.0%, `priority_acc` 90.0% → 85.0%, `escalate_acc` 90.0% → 85.0%) và `json_valid_rate` giảm từ **95.0% xuống 90.0%**. Như vậy drift đầu vào trực tiếp làm giảm metric production dù model/prompt không hề thay đổi.
  - **Đề xuất ngưỡng cảnh báo để tránh báo động giả:** Dùng cửa sổ trượt theo ngày/tuần với cỡ mẫu tối thiểu (ví dụ `n >= 100` ticket), kết hợp 2 tầng ngưỡng: `PSI >= 0.10` liên tiếp 2 cửa sổ → mức `watch` (cảnh báo nhẹ trên Slack, chưa page on-call), `PSI > 0.20` hoặc `PSI >= 0.15` đi kèm `score` / `json_valid_rate` tụt → mức `drift` (kích hoạt kiểm tra và cập nhật tập eval theo phân phối mới).

## 8. Khó khăn và cách xử lý

- **Không có runtime `py -3.11` khi tạo venv:** Lệnh mẫu `py -3.11 -m venv .venv` báo lỗi `[ERROR] No runtime installed that matches 3.11`; máy cài sẵn Python 3.15.2 nên đã tạo `.venv` bằng Python 3.15.2 và cài thành công toàn bộ `requirements.txt`.
- **Lỗi YAML trong `student.yaml`:** Ghi thiếu dấu cách sau dấu hai chấm (`student_id:2A202603500`) gây `AttributeError: 'str' object has no attribute 'get'` khi chạy `part1_adk_tracing.py`; đã sửa thành `student_id: 2A202603500`.
- **Gemini API báo `503 UNAVAILABLE` ở CP1:** Model mặc định `gemini-3.5-flash` bị quá tải tạm thời trên free tier (`google.genai.errors.ServerError: 503 UNAVAILABLE`); đã đổi biến `GEMINI_MODEL` trong `.env` sang `gemini-2.5-flash` và chạy lại thành công đủ 4 Example.

## 9. Tự đánh giá

- **Điểm tự chấm theo `RUBRIC.md`:**
  - C1 (CP1 — Trace agent ADK): 10/10 (đã hoàn thành đủ 4 trace ID và 4 ảnh chụp trong `submission/evidence/`)
  - C2 (CP2 — Release unit & baseline): 15/15
  - C3 (CP3 — Eval gate): 25/25
  - C4 (CP4 — Candidate & phát hành): 20/20 (đã hoàn thành PR #1 check xanh `cp4-pr-green.png` và ảnh so trace `cp4-trace-v1-vs-v2.png`)
  - C5 (CP5 — Sự cố hotfix): 20/20 (đã hoàn thành PR #2 check đỏ `cp5-pr-red.png` và 2 ảnh trace hotfix)
  - C6 (Báo cáo & nộp bài): 10/10
  - Bonus B1 + B2: 5 + 5 = 10/10 (ghi riêng)
- **Điều học được nhiều nhất:** Hiểu rõ sự khác biệt giữa phát hành LLM với phần mềm truyền thống: release unit phải đóng gói cả prompt, tham số, model và tool schema kèm content digest bất biến; mọi thay đổi nhỏ như tăng `temperature` đều phải đi qua eval gate so với baseline (không chỉ ngưỡng tuyệt đối) và tách biệt `INCONCLUSIVE` khỏi `PASS`; nhờ đó rollback chỉ là thao tác dời alias trong vài giây thay vì deploy lại hệ thống.

## 10. Tài liệu tham khảo

- Tài liệu bài giảng Day26 (LLMOps & AgentOps — Release gate & Observability), `README.md`, `CHECKPOINTS.md`, `RUBRIC.md`, `RULES.md`.
- Langfuse Documentation (Python SDK v4 & Google ADK OpenTelemetry integration).
- **Công cụ AI đã dùng:** Trợ lý AI Antigravity (hỗ trợ hoàn thiện code các hàm TODO ở CP1–CP4 và Bonus B1–B2, thiết kế `v2.yaml`, chạy kiểm thử CLI và tổng hợp số liệu báo cáo từ các file report/audit sinh ra trên MSSV `2A202603500`).
