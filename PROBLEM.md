# BÀI TOÁN

## 1. Tổng quan dự án

Dự án yêu cầu xây dựng một hệ thống **Multi-Agent** để tự động hóa quy trình thiết kế và sàng lọc các phân tử hóa học (Molecules). Hệ thống này đóng vai trò như một pipeline thông minh, giúp các nhà khoa học tìm ra các ứng viên tiềm năng cho thuốc dựa trên các tiêu chí hóa - lý cụ thể.

## 2. Các yêu cầu chức năng (Functional Requirements)

### 2.1. Hệ thống đa tác nhân (Multi-Agent System)

Hệ thống phải được chia thành 3 vai trò (agents) riêng biệt:

* **Planner Agent:** Tiếp nhận yêu cầu từ người dùng (ví dụ: "Thiết kế phân tử điều trị ung thư"), lập kế hoạch thực hiện và điều phối các agent khác.
* **Generator Agent:** Sử dụng mô hình ngôn ngữ lớn (LLM) để tạo ra các chuỗi **SMILES** (định dạng văn bản của cấu trúc hóa học).
* **Ranker Agent:** Sử dụng thư viện chuyên ngành (**RDKit**) để tính toán các đặc tính hóa học và xếp hạng các phân tử dựa trên các chỉ số như:
* *Molecular Weight (MW)*: Khối lượng phân tử.
* *LogP*: Độ hòa tan.
* *TPSA*: Diện tích bề mặt cực.
* *QED*: Điểm số đánh giá mức độ giống thuốc (Drug-likeness).



### 2.2. Quy trình thực thi (Pipeline Workflow)

* Hệ thống chạy theo vòng lặp (Iteration) hoặc theo các round (ví dụ: 3 vòng).
* Mỗi vòng: Planner lên lịch -> Generator tạo phân tử -> Ranker lọc/xếp hạng.
* Kết quả của vòng trước phải là dữ liệu đầu vào hoặc cơ sở để vòng sau cải tiến.

### 2.3. Khả năng truy vết (Auditable Trace)

* Hệ thống phải lưu lại toàn bộ lịch sử (Log/Trace) của quá trình suy luận.
* Cần biết rõ: Agent nào đã làm gì? Tại sao phân tử này bị loại? LLM đã trả về kết quả gì?

## 3. Các yêu cầu phi chức năng (Non-Functional Requirements)

* **Tính module (Modularity):** Các agent phải độc lập, dễ dàng thay thế (ví dụ: đổi LLM khác hoặc đổi công cụ Ranker khác).
* **Xử lý bất đồng bộ (Asynchronicity):** Việc tính toán hóa học và gọi API LLM tốn thời gian, Backend cần xử lý không gây tắc nghẽn (Non-blocking).
* **Tính ổn định (Reliability):** Xử lý được các trường hợp LLM trả về chuỗi SMILES lỗi hoặc không đúng định dạng JSON.

## 4. Phân tích đối tượng dữ liệu chính (Data Objects)

| Đối tượng | Định dạng | Mô tả |
| --- | --- | --- |
| **SMILES** | String | Ví dụ: `CN1C=NC2=C1C(=O)N(C(=O)N2C)C` (Caffeine) |
| **Molecule Metadata** | JSON | Chứa MW, LogP, TPSA, QED và điểm xếp hạng |
| **Trace/Log** | Structured Log | Lưu ID agent, timestamp, input, output và trạng thái |

## 5. Rủi ro và Thách thức (Risks & Challenges)

1. **Môi trường RDKit:** Đây là thư viện C++ được bọc bởi Python, rất khó cài đặt trực tiếp trên một số hệ điều hành. **Giải pháp:** Sử dụng Docker.
2. **Định dạng đầu ra của LLM:** LLM có thể trả về văn bản thừa. **Giải pháp:** Sử dụng JSON Mode hoặc các thư viện validation như Pydantic.
3. **Quản lý Job lâu:** Nếu pipeline chạy qua nhiều round, cần có cơ chế lưu trạng thái vào Database (SQLite/PostgreSQL) để tránh mất dữ liệu khi crash.
