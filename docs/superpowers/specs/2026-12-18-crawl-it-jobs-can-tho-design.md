# Mô tả Yêu cầu & Thiết kế Hệ thống: Crawl & Phân tích Việc làm IT tại Cần Thơ

**Ngày:** 2026-12-18  
**Repository:** `https://github.com/nmphuong93/CrawlITJobs`  
**Trạng thái:** Đã chốt phương án kiến trúc (Phương án A — Streamlit Cloud + Supabase + GitHub Actions)

---

## 1. Mục tiêu & Phạm vi

### 1.1. Mục tiêu
Xây dựng hệ thống tự động thu thập, chuẩn hóa, lưu trữ lịch sử và đánh giá thị trường tuyển dụng ngành Công nghệ Thông tin (IT) tại **TP. Cần Thơ**, đáp ứng 4 đầu ra cốt lõi:
1. **Tự động thu thập định kỳ** bằng **GitHub Actions** (chạy theo lịch mỗi ngày và hỗ trợ chạy thủ công).
2. **Lưu trữ & theo dõi biến động lịch sử** trên **Supabase (PostgreSQL)**, giữ nguyên dấu vết vòng đời tin tuyển dụng (`first_seen_at`, `last_seen_at`, `is_active`).
3. **Dashboard tổng hợp** trên **Streamlit Community Cloud** trực quan hóa xu hướng, cơ cấu vị trí, kỹ năng, mặt bằng lương và top doanh nghiệp.
4. **Xuất báo cáo Excel (`.xlsx`)** có định dạng chuẩn, gồm 4 sheet phục vụ báo cáo và phân tích ngoại tuyến.

### 1.2. Phạm vi địa lý & ngành nghề
- **Địa lý:** Toàn bộ TP. Cần Thơ gồm 9 quận/huyện: Ninh Kiều, Bình Thủy, Cái Răng, Ô Môn, Thốt Nốt, Phong Điền, Cờ Đỏ, Vĩnh Thạnh, Thới Lai. Hỗ trợ thu thập thêm tin **Remote** chấp nhận ứng viên tại Cần Thơ nhưng **bắt buộc tách cờ `work_mode`** (`onsite` | `hybrid` | `remote`) để không làm sai lệch thống kê làm việc tại chỗ.
- **Nhóm ngành IT (`role_category`):**
  - `software_dev` (Backend, Frontend, Fullstack, Mobile)
  - `qa_tester` (QA, QC, Manual/Automation Tester)
  - `ba_pm` (Business Analyst, Product Owner, Project Manager, Scrum Master)
  - `data_ai` (Data Analyst, Data Engineer, AI/ML)
  - `devops_cloud` (DevOps, SRE, Cloud Engineer)
  - `it_support_infra` (IT Support, Helpdesk, Quản trị mạng, System Admin)
  - `erp_deploy` (Triển khai phần mềm, ERP, CRM)
  - `security` (An toàn thông tin, Cyber Security)
  - `other_it`

---

## 2. Nguồn dữ liệu & Quy tắc làm sạch

### 2.1. Nguồn dữ liệu (phân theo giai đoạn)
- **Giai đoạn 1 (MVP — độ phủ Cần Thơ cao):**
  1. `vieclamcantho.com.vn` (sàn địa phương, nhiều doanh nghiệp SME Cần Thơ)
  2. `topcv.vn` (TopCV)
  3. `careerviet.vn` (CareerViet)
  4. `vietnamworks.com` (VietnamWorks)
- **Giai đoạn 2 (Mở rộng sau MVP):**
  - ITviec, TopDev, JobsGO, Vieclam24h, LinkedIn Jobs (`python-jobspy`).

### 2.2. Quy tắc lọc nhiễu & khử trùng lặp
- **Lọc IT:** Loại bỏ tin không thuộc IT (ví dụ: nhân viên kinh doanh, kế toán, hành chính chỉ yêu cầu "sử dụng phần mềm văn phòng"). Kết hợp danh sách từ khóa IT dương tính (title/skills) và từ khóa loại trừ âm tính (title không thuộc IT).
- **Lọc địa điểm Cần Thơ thực tế:** Loại bỏ hoặc đánh dấu loại tin gắn nhãn *"Toàn quốc"* hoặc liệt kê nhiều tỉnh nhưng nội dung/địa chỉ làm việc thực tế chỉ ở TP.HCM/Hà Nội (trừ trường hợp ghi rõ `remote`).
- **Khử trùng lặp đa sàn:** Tạo `dedupe_hash = sha256(company_norm + "|" + title_norm + "|" + work_mode)` để gom các tin đăng cùng một vị trí của cùng một công ty trên nhiều sàn hoặc qua nhiều ngày crawl thành 1 bản ghi chuẩn hóa, vẫn lưu đủ danh sách link gốc ở `source_urls`.

---

## 3. Phương án kiến trúc (Approaches)

### Các phương án đã cân nhắc
- **Phương án A (Đã chọn — Streamlit Community Cloud):**
  - **Kiến trúc:** GitHub Actions (Python) → Supabase (PostgreSQL) → Streamlit Community Cloud + Plotly + openpyxl.
  - **Ưu điểm:** Chi phí 0đ, đồng nhất 100% Python từ crawl đến dashboard và xuất Excel, thời gian phát triển nhanh, dễ bảo trì.
  - **Đánh đổi:** UI tuân theo bố cục Streamlit, không tùy biến pixel-level như frontend React riêng.
- **Phương án B (Không chọn — Next.js / Vercel):**
  - **Kiến trúc:** GitHub Actions (Python) → Supabase → Next.js (TypeScript) trên Vercel.
  - **Lý do không chọn:** Phải duy trì 2 stack (Python + TypeScript) và tự xây dựng API xuất Excel phía Node/Edge, không cần thiết cho mục tiêu đánh giá thị trường và xuất báo cáo.

```text
[vieclamcantho / TopCV / CareerViet / VietnamWorks]
                        │
                        ▼ (GitHub Actions: cron hằng ngày / chạy tay)
        [Python Crawler + Filter + Salary + Enricher]
                        │
                        ▼ (Upsert qua SUPABASE_SERVICE_ROLE_KEY)
            [Supabase PostgreSQL + Views + RLS]
                        │
                        ▼ (Read-only qua SUPABASE_ANON_KEY)
         [Streamlit Cloud Dashboard + Plotly]
                        │
                        ▼
           [Xuất báo cáo Excel (.xlsx) 4 sheet]
```

---

## 4. Thiết kế dữ liệu trên Supabase (PostgreSQL)

### 4.1. Các bảng chính
1. **`crawl_runs` (Nhật ký chạy crawler):**
   - `id` (`uuid` PK), `source` (`text`), `started_at` (`timestamptz`), `finished_at` (`timestamptz`), `status` (`running` | `success` | `failed`), `jobs_fetched` (`int`), `jobs_new` (`int`), `jobs_updated` (`int`), `error_message` (`text`).
2. **`raw_jobs` (Lưu vết dữ liệu thô từng nguồn):**
   - `id` (`uuid` PK), `run_id` (`uuid` FK → `crawl_runs.id`), `source` (`text`), `source_job_id` (`text`), `job_url` (`text`), `raw_payload` (`jsonb`), `crawled_at` (`timestamptz`).
   - Ràng buộc unique `(source, source_job_id)` hoặc upsert theo lần crawl mới nhất.
3. **`jobs` (Bảng chuẩn hóa & khử trùng lặp — nguồn chính cho Dashboard/Excel):**
   - Định danh & vòng đời: `id` (`uuid` PK), `dedupe_hash` (`text` UNIQUE), `first_seen_at` (`timestamptz`), `last_seen_at` (`timestamptz`), `is_active` (`boolean` DEFAULT `true`), `posted_at` (`date`), `deadline_at` (`date`).
   - Thông tin chung: `title` (`text`), `title_norm` (`text`), `company_name` (`text`), `company_norm` (`text`), `district` (`text`), `location_raw` (`text`), `work_mode` (`text` CHECK IN `'onsite'`, `'hybrid'`, `'remote'`).
   - Phân loại IT: `role_category` (`text`), `level` (`text`), `skills` (`text[]`), `exp_years_min` (`numeric`).
   - Mức lương (VND/tháng): `salary_raw` (`text`), `salary_min_vnd` (`bigint`), `salary_max_vnd` (`bigint`), `is_negotiable` (`boolean`).
   - Truy vết: `primary_source` (`text`), `source_urls` (`jsonb`), `description_text` (`text`).

### 4.2. Views & Bảo mật (RLS)
- **Views:** `v_jobs_summary` (KPI tổng hợp), `v_skill_stats` (thống kê theo kỹ năng), `v_company_stats` (thống kê theo công ty).
- **RLS (Row Level Security):**
  - Bật RLS cho cả 3 bảng.
  - Tạo policy `SELECT` công khai (cho `anon` role) trên bảng `jobs` và `crawl_runs` để Streamlit Dashboard đọc dữ liệu không cần service key.
  - Crawler trên GitHub Actions sử dụng `SUPABASE_SERVICE_ROLE_KEY` để ghi/upsert dữ liệu (bypass RLS).

---

## 5. Yêu cầu chức năng

### 5.1. Pipeline Crawl trên GitHub Actions
- Workflow `.github/workflows/crawl.yml`:
  - Lịch chạy tự động `cron: "0 1 * * *"` (08:00 sáng giờ Việt Nam, UTC+7).
  - Hỗ trợ `workflow_dispatch` với input chọn nguồn (`all` hoặc tên nguồn cụ thể).
- **Chạy cô lập từng nguồn:** Nếu 1 nguồn bị lỗi mạng/HTTP 403/429 hoặc thay đổi cấu trúc HTML, pipeline ghi nhận lỗi vào `crawl_runs` cho nguồn đó và **tiếp tục chạy các nguồn còn lại**.
- **Cập nhật vòng đời tin:** Tin không còn xuất hiện qua ngưỡng ngày hết hạn (`last_seen_at` cũ hơn số ngày cấu hình, mặc định 7 ngày) hoặc quá `deadline_at` được cập nhật `is_active = false`.

### 5.2. Dashboard tổng hợp (Streamlit + Plotly)
- **Bộ lọc toàn cục (Sidebar):** Khoảng thời gian (`first_seen_at`), Nguồn dữ liệu, Nhóm vị trí (`role_category`), Cấp bậc (`level`), Hình thức làm việc (`work_mode`), Kỹ năng (`skills`), Trạng thái (`is_active`).
- **6 khối hiển thị + Bảng chi tiết:**
  1. **KPI tổng quan:** Tổng tin đang mở, Tin mới 7 ngày / 30 ngày, Số doanh nghiệp đang tuyển, Lương trung vị (VND), Tỷ lệ tin công khai lương.
  2. **Xu hướng thị trường:** Biểu đồ đường/cột số tin mới & tin đang mở theo tuần.
  3. **Cơ cấu vị trí & Cấp bậc:** Tỷ trọng `role_category` và phân bổ `level`.
  4. **Top Kỹ năng / Công nghệ:** Top 15–20 kỹ năng được yêu cầu nhiều nhất.
  5. **Phân tích Mức lương:** Phổ lương (Min / Trung vị / Max) theo nhóm vị trí và cấp bậc.
  6. **Top Doanh nghiệp & Độ khó tuyển:** Top công ty tuyển nhiều nhất + thời gian tồn tại trung bình (`last_seen_at - first_seen_at`).
  7. **Bảng tra cứu chi tiết:** Tìm kiếm theo từ khóa, sắp xếp, có cột link mở trực tiếp tin tuyển dụng gốc.
- **Trạng thái rỗng:** Khi database trống hoặc bộ lọc trả về 0 dòng, hiển thị thông báo rõ ràng, không văng exception.

### 5.3. Xuất báo cáo Excel (`.xlsx`)
- Nút tải file `.xlsx` trực tiếp trên Streamlit Dashboard **theo đúng dữ liệu đã lọc**, đồng thời có script CLI (`scripts/run_export.py`) phục vụ xuất tự động.
- File Excel luôn có đủ **4 sheet** được định dạng chuẩn (`openpyxl`): freeze header dòng 1, tự căn độ rộng cột, định dạng số `#,##0` cho lương VND, hyperlink click được tới tin gốc:
  1. `Tong_Quan`: Thời gian xuất, điều kiện lọc, bảng chỉ số KPI tổng quan.
  2. `Danh_Sach_Viec_Lam`: Toàn bộ danh sách job chuẩn hóa sau lọc.
  3. `Thong_Ke_Ky_Nang`: Tên kỹ năng, số lượng tin, tỷ lệ %, lương trung vị (VND).
  4. `Thong_Ke_Cong_Ty`: Tên công ty, số vị trí tuyển, các nhóm vị trí, mức lương trung vị (VND).

---

## 6. Yêu cầu phi chức năng & Tiêu chí nghiệm thu
- **An toàn & Tôn trọng nguồn:** Delay ngẫu nhiên 1–3 giây giữa các request + retry exponential backoff khi gặp 429/5xx; không thu thập SĐT/email cá nhân của HR.
- **Bảo mật:** Toàn bộ khóa (`SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_ANON_KEY`) đọc từ biến môi trường / GitHub Secrets / Streamlit Secrets, tuyệt đối không commit vào mã nguồn.
- **Tiêu chí nghiệm thu (Definition of Done):**
  - Toàn bộ unit tests (filter, salary parser, enricher, dedupe, scraper fixtures, pipeline isolation, Excel 4-sheet export) pass 100%.
  - GitHub Actions chạy thành công và upsert dữ liệu không trùng lặp vào Supabase.
  - Dashboard Streamlit chạy ổn định, hiển thị đủ 6 khối biểu đồ + bộ lọc + trạng thái rỗng an toàn.
  - File Excel xuất ra mở được trên Excel/Google Sheets, đủ 4 sheet và số liệu khớp Dashboard.
