# CrawlITJobs — Thu thập & Đánh giá Việc làm IT tại Cần Thơ

Hệ thống tự động thu thập tin tuyển dụng IT tại TP. Cần Thơ qua **GitHub Actions**, lưu trữ lịch sử & khử trùng lặp trên **Supabase (PostgreSQL)**, trực quan hóa trên **Streamlit Community Cloud** và xuất báo cáo **Excel 6 sheet (`.xlsx`)**.

## Kiến trúc
- **Crawler & Processing (`src/crawlit/`):** Thu thập từ 5 nguồn (`vieclamcantho`, `topcv`, `careerviet`, `vietnamworks`, `topdev`), lọc nhiễu IT, phân loại `work_mode` (`onsite` / `hybrid` / `remote`), chuẩn hóa lương VND/tháng, trích xuất `role_category` / `level` / `skills` (7 nhóm kỹ năng), tính chỉ số thị trường theo tháng (`analytics.py`), khử trùng lặp qua `dedupe_hash`.
- **Database (`supabase/migrations/001_init_schema.sql`):** Lưu `crawl_runs`, `raw_jobs`, `jobs`, kèm các view tổng hợp và Row Level Security (RLS).
- **Dashboard (`app/dashboard.py`):** Giao diện Streamlit + Plotly với bộ chọn tháng báo cáo (`YYYY-MM`), KPI MoM, Kỹ năng tăng mạnh (Skill Momentum), lương theo vị trí × cấp bậc, phân bố quận/huyện, độ phủ 5 nguồn và nút tải file Excel 6 sheet (`Tong_Quan`, `Danh_Sach_Viec_Lam`, `Thong_Ke_Ky_Nang`, `Thong_Ke_Cong_Ty`, `Ky_Nang_Tang_Manh`, `Suc_Khoe_Nguon`).

## Hướng dẫn cài đặt & Triển khai

### 1. Tạo Supabase Project & chạy Migration
1. Tạo project mới trên [Supabase](https://supabase.com/).
2. Vào **SQL Editor** → dán toàn bộ nội dung file `supabase/migrations/001_init_schema.sql` và bấm **Run**.
3. Lấy 3 thông số trong **Project Settings → API**:
   - `SUPABASE_URL`
   - `SUPABASE_ANON_KEY`
   - `SUPABASE_SERVICE_ROLE_KEY`

### 2. Cấu hình GitHub Actions Secrets
Trong repo GitHub → **Settings → Secrets and variables → Actions → New repository secret**, thêm:
- `SUPABASE_URL`
- `SUPABASE_ANON_KEY`
- `SUPABASE_SERVICE_ROLE_KEY`
- `TOPCV_PROXY` (tùy chọn, nên có): proxy residential cho `topcv.vn`, ví dụ `http://user:pass@host:port`. GitHub Actions runner bị Cloudflare chặn IP datacenter; có thể đặt thêm biến `TOPCV_STEALTHY=1` để ưu tiên `StealthyFetcher`.
- `TOPDEV_PROXY` (tùy chọn): proxy riêng cho `api.topdev.vn`; nếu không đặt sẽ dùng chung `TOPCV_PROXY`. Có thể đặt biến `TOPDEV_STEALTHY=1` để ưu tiên `StealthyFetcher` cho TopDev.

Workflow `.github/workflows/crawl.yml` sẽ tự chạy định kỳ **mỗi 8 giờ** (08:00, 16:00 và 00:00 giờ Việt Nam) hoặc chạy thủ công qua tab **Actions → Crawl Can Tho IT Jobs → Run workflow**.

### 3. Triển khai Dashboard lên Streamlit Community Cloud
1. Truy cập [share.streamlit.io](https://share.streamlit.io/), chọn repo `nmphuong93/CrawlITJobs`, branch `main`, main file path: `app/dashboard.py`.
2. Trong **App settings → Secrets**, thêm:
   ```toml
   SUPABASE_URL = "https://your-project.supabase.co"
   SUPABASE_ANON_KEY = "your-anon-key"
   ```

### 4. Chạy thử trên máy cá nhân (Local)
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env  # điền thông số Supabase của bạn

# Chạy test suite
pytest -v

# Chạy crawl thủ công
python scripts/run_crawl.py --sources all --max-pages 3

# Xuất báo cáo Excel (toàn bộ hoặc theo tháng YYYY-MM)
python scripts/run_export.py --output can_tho_it_jobs.xlsx
python scripts/run_export.py --month 2026-12 --output can_tho_it_jobs_2026-12.xlsx

# Backfill kỹ năng cho dữ liệu đã lưu trong Supabase
python scripts/backfill_skills.py --dry-run

# Mở Dashboard Streamlit
streamlit run app/dashboard.py
```
