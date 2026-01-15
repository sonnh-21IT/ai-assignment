# Multi-Agent Molecule Design System

Hệ thống Multi-Agent để tự động hóa quy trình thiết kế và sàng lọc các phân tử hóa học (Molecules) sử dụng LLM và RDKit.

## Tổng quan

Hệ thống này đóng vai trò như một pipeline thông minh, giúp các nhà khoa học tìm ra các ứng viên tiềm năng cho thuốc dựa trên các tiêu chí hóa - lý cụ thể.

### Kiến trúc

Hệ thống được chia thành 3 agents:

- **Planner Agent**: Tiếp nhận yêu cầu từ người dùng, lập kế hoạch thực hiện và điều phối các agent khác
- **Generator Agent**: Sử dụng LLM (GPT-4o) để tạo ra các chuỗi SMILES (định dạng văn bản của cấu trúc hóa học)
- **Ranker Agent**: Sử dụng RDKit để tính toán các đặc tính hóa học và xếp hạng các phân tử

### Công nghệ sử dụng

- **FastAPI**: API framework
- **PostgreSQL**: Database lưu trữ dữ liệu persistent (jobs, molecules, traces)
- **Redis**: 
  - Task queue cho Celery (database 0)
  - Job state cache (database 1) - lưu trữ trạng thái job real-time
- **Celery**: Background task processing
- **OpenAI + Instructor**: LLM integration với structured outputs
- **RDKit**: Chemistry library để tính toán properties
- **Docker**: Containerization

## Cài đặt

### Yêu cầu

- Docker và Docker Compose
- OpenAI API Key

### Bước 1: Clone repository

```bash
git clone <repository-url>
cd ai-assignment
```

### Bước 2: Tạo file .env

Tạo file `.env` từ template:

```bash
cp .env.example .env
```

Cập nhật các giá trị trong `.env`, đặc biệt là `OPENAI_API_KEY`:

```env
OPENAI_API_KEY=your_openai_api_key_here
POSTGRES_USER=molecule_user
POSTGRES_PASSWORD=molecule_pass
POSTGRES_DB=molecule_db
```

### Bước 3: Chạy với Docker Compose

```bash
docker-compose up -d
```

Lệnh này sẽ khởi động:
- PostgreSQL database
- Redis
- FastAPI application (port 8000)
- Celery worker

### Bước 4: Kiểm tra

Truy cập http://localhost:8000 để xem API documentation.

### Troubleshooting

Nếu gặp lỗi khi build Docker image (ví dụ: "error getting credentials" hoặc "accept4 failed"):

1. **Kiểm tra Docker daemon đang chạy:**
   ```bash
   docker ps
   ```

2. **Restart Docker service (trên WSL):**
   ```bash
   sudo service docker restart
   ```

3. **Kiểm tra network connection:**
   ```bash
   docker pull python:3.11-slim
   ```

4. **Nếu vẫn lỗi, thử build lại:**
   ```bash
   docker-compose build --no-cache
   docker-compose up -d
   ```

5. **Đảm bảo file .env tồn tại:**
   ```bash
   ls -la .env
   ```

## Sử dụng

### 1. Khởi chạy pipeline

```bash
curl -X POST "http://localhost:8000/v1/pipeline/run" \
  -H "Content-Type: application/json" \
  -d '{
    "request": "Thiết kế phân tử điều trị ung thư",
    "total_rounds": 3
  }'
```

Response:
```json
{
  "job_id": 1,
  "status": "PENDING",
  "message": "Pipeline đã được khởi chạy. Job ID: 1"
}
```

### 2. Kiểm tra trạng thái

```bash
curl "http://localhost:8000/v1/pipeline/status/1"
```

Response:
```json
{
  "job_id": 1,
  "status": "RUNNING",
  "current_round": 2,
  "total_rounds": 3,
  "created_at": "2024-01-01T00:00:00",
  "updated_at": "2024-01-01T00:05:00",
  "completed_at": null
}
```

### 3. Lấy kết quả

```bash
curl "http://localhost:8000/v1/pipeline/results/1"
```

Response bao gồm:
- Top 10 phân tử có điểm cao nhất
- Tất cả traces (lịch sử thực thi)
- Thống kê về số lượng phân tử hợp lệ

## Cấu trúc dự án

```
.
├── app/
│   ├── api/                # API endpoints
│   │   ├── pipeline.py     # Pipeline endpoints
│   │   └── schemas.py      # Pydantic schemas
│   ├── core/               # Core configuration
│   │   ├── config.py       # Settings
│   │   ├── database.py     # Database setup
│   │   └── llm_client.py   # LLM client với Instructor
│   ├── engine/             # Multi-Agent logic
│   │   ├── planner.py      # Planner Agent
│   │   ├── generator.py    # Generator Agent
│   │   └── ranker.py       # Ranker Agent
│   ├── models/             # Database models
│   │   ├── job.py          # Job model
│   │   ├── molecule.py     # Molecule model
│   │   └── trace.py        # Trace model
│   ├── worker/             # Celery workers
│   │   ├── celery_app.py   # Celery configuration
│   │   └── tasks.py        # Background tasks
│   └── main.py            # FastAPI application
├── docker-compose.yml      # Docker orchestration
├── Dockerfile              # Docker image
├── requirements.txt       # Python dependencies
└── README.md              # This file
```

## Quy trình hoạt động

1. **Client** gọi `POST /v1/pipeline/run` với yêu cầu
2. **Planner** khởi tạo trạng thái Job trong DB là `PENDING`
3. Job được đưa vào Celery queue
4. **Worker** xử lý:
   - **Planner** tạo kế hoạch và chuyển trạng thái thành `RUNNING`
   - Với mỗi round:
     - **Generator** gọi LLM, nhận về danh sách SMILES, cập nhật DB
     - **Ranker** quét các SMILES mới, dùng RDKit tính điểm, cập nhật DB
   - **Planner** hoàn thành job và chuyển trạng thái thành `COMPLETED`

## Tính năng

### Redis Job State Management

Hệ thống sử dụng Redis để lưu trữ và quản lý trạng thái job:
- **Real-time status**: Trạng thái job được cập nhật ngay lập tức vào Redis
- **Fast queries**: API endpoints đọc từ Redis trước (nhanh hơn DB)
- **Progress tracking**: Lưu thông tin tiến trình chi tiết (current_step, last_action)
- **Automatic sync**: Đồng bộ giữa Redis và PostgreSQL
- **TTL**: Job state tự động expire sau 7 ngày

### Auditable Trace

Hệ thống lưu lại toàn bộ lịch sử (Trace) của quá trình suy luận:
- Agent nào đã làm gì
- Input và output của mỗi action
- Lỗi nếu có
- Timestamp

### Error Handling

- **SMILES Validation**: Sử dụng `Chem.MolFromSmiles()` của RDKit để kiểm tra tính hợp lệ
- **Retry Logic**: Instructor tự động retry khi LLM trả về JSON sai cấu trúc
- **Error Logging**: Tất cả lỗi được ghi vào Trace

### Scoring Algorithm

Ranker sử dụng công thức scoring kết hợp:
- **QED** (40%): Điểm số đánh giá mức độ giống thuốc
- **Molecular Weight** (30%): Ưu tiên MW < 500
- **LogP** (20%): Ưu tiên LogP trong khoảng 0-5
- **TPSA** (10%): Ưu tiên TPSA < 150

## Development

### Chạy local (không dùng Docker)

```bash
# Cài đặt dependencies
pip install -r requirements.txt

# Chạy PostgreSQL và Redis (hoặc dùng Docker Compose chỉ cho DB)
docker-compose up -d db redis

# Chạy FastAPI
uvicorn app.main:app --reload

# Chạy Celery worker (terminal khác)
celery -A app.worker.celery_app worker --loglevel=info
```

### Database migrations

```bash
# Tạo migration
alembic revision --autogenerate -m "Initial migration"

# Apply migration
alembic upgrade head
```

## API Documentation

Truy cập http://localhost:8000/docs để xem Swagger UI với đầy đủ API documentation.

## License

MIT

