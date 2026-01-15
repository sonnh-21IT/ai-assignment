# PHẦN 1: PHÂN TÍCH BÀI TOÁN (REQUIREMENTS ANALYSIS)

### 1.1. Mục tiêu hệ thống

Xây dựng một nền tảng (Platform) điều phối luồng công việc (Workflow Orchestration) để tự động hóa quy trình:
**Lập kế hoạch -> Sinh dữ liệu (Phân tử) -> Đánh giá & Sàng lọc.**

### 1.2. Các thành phần cốt lõi (Core Components)

Dưới góc độ Backend, ta chia hệ thống thành 3 dịch vụ logic (Agents):

* **Planner Service:** Tiếp nhận yêu cầu từ người dùng, phân tích mục tiêu và cấu hình tham số cho pipeline.
* **Generator Service:** Tương tác với LLM để chuyển đổi yêu cầu ngôn ngữ tự nhiên thành dữ liệu cấu trúc (chuỗi SMILES).
* **Ranker Service:** Sử dụng công cụ chuyên biệt (RDKit) để thực hiện tính toán số học và xếp hạng dựa trên các tiêu chí (MW, LogP, TPSA).

### 1.3. Thách thức kỹ thuật (Technical Challenges)

* **Tính bất định (Non-deterministic):** Kết quả từ LLM có thể không đồng nhất hoặc sai định dạng.
* **Hiệu năng (Performance):** Việc tính toán hóa học và gọi API LLM tốn thời gian, cần xử lý bất đồng bộ.
* **Khả năng truy vết (Traceability):** Phải lưu trữ trạng thái của từng bước để có thể kiểm tra (Audit) lại quy trình ra quyết định của AI.

---

# PHẦN 2: TÀI LIỆU PHÁT TRIỂN (DEVELOPMENT DOCUMENT)

### 2.1. Kiến trúc hệ thống (System Architecture)

Hệ thống được thiết kế theo mô hình **Producer-Consumer** để đảm bảo không nghẽn API:

* **API Layer (FastAPI):** Tiếp nhận yêu cầu, trả về `Job_ID`.
* **Task Queue (Redis/Celery):** Quản lý các job đang chờ xử lý.
* **Worker Layer:** Thực thi logic của các Agent.
* **Database (PostgreSQL):** Lưu trữ thông tin Job, danh sách phân tử và Traces.

### 2.2. Thiết kế luồng dữ liệu (Data Flow)

1. **Client** gọi `POST /v1/pipeline/run` với yêu cầu (ví dụ: "Tìm thuốc chống ung thư").
2. **Planner** khởi tạo trạng thái Job trong DB là `PENDING`.
3. **Generator** nhận lệnh, gọi LLM, nhận về danh sách SMILES, cập nhật DB.
4. **Ranker** quét các SMILES mới trong DB, dùng RDKit tính điểm, cập nhật DB và chuyển trạng thái thành `COMPLETED`.

### 2.3. Cấu trúc thư mục (Project Structure)

```text
.
├── app/
│   ├── api/                # Endpoints (Run, Status, Results)
│   ├── core/               # App configuration & LLM client setup
│   ├── engine/             # Logic chính của Multi-Agent
│   │   ├── planner.py      # Điều phối workflow
│   │   ├── generator.py    # LLM wrapper & SMILES parser
│   │   └── ranker.py       # RDKit integration & scoring logic
│   ├── models/             # Database schemas (Job, Molecule, Trace)
│   └── worker.py           # Background task processing (Celery/Asyncio)
├── docker-compose.yml      # Orchestrate Redis, DB, và App
├── Dockerfile              # Cài đặt Python và RDKit (C++ dependencies)
└── requirements.txt

```

### 2.4. Chiến lược thực thi Agent (Agent Strategy)

* **Planner:** Sử dụng **Deterministic Logic** (code cứng quy trình) thay vì LLM để đảm bảo sự ổn định cho bài test Backend.
* **Generator:** Sử dụng thư viện **[Instructor](https://python.useinstructor.com/)** kết hợp với **Pydantic** để thực thi việc trích xuất dữ liệu.
* **Ưu điểm:** Tự động ép kiểu dữ liệu, tự động retry khi LLM trả về JSON sai cấu trúc, và tích hợp sẵn validation.
* **Triển khai:**
```python
import instructor
from openai import OpenAI
from pydantic import BaseModel, Field
from typing import List

# Định nghĩa schema cho đầu ra
class MoleculeList(BaseModel):
    smiles: List[str] = Field(..., description="Danh sách các chuỗi SMILES hợp lệ")

# Khởi tạo client được "vá" bởi instructor
client = instructor.patch(OpenAI())

# Gọi LLM để lấy dữ liệu cấu trúc
response = client.chat.completions.create(
    model="gpt-4o",
    response_model=MoleculeList,
    messages=[{"role": "user", "content": "Tìm thuốc chống ung thư..."}]
)
# Truy cập dữ liệu trực tiếp: response.smiles

```
* **Ranker:** Xây dựng một hàm scoring độc lập:


 (Nếu đơn giản hơn, dùng các ngưỡng lọc MW < 500).

### 2.5. Kiểm soát lỗi (Error Handling)

* **SMILES Validation:** Luôn sử dụng `Chem.MolFromSmiles()` của RDKit để kiểm tra tính hợp lệ trước khi đưa vào Ranker.
* **Retry Logic:** Tự động gọi lại LLM nếu kết quả trả về không thể parse được JSON.
