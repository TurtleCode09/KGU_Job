# KGU Job Hub - Hướng dẫn cài đặt & chạy

## Yêu cầu
- Python 3.10+
- pip

## Cài đặt

```bash
# 1. Tạo môi trường ảo (khuyến nghị)
python -m venv .venv

# Windows
.venv\Scripts\activate

# 2. Cài thư viện
pip install -r requirements.txt

# 3. Tạo file cấu hình từ mẫu và chỉnh SECRET_KEY/DATABASE_URL nếu cần
copy .env.example .env

# 4. Tạo database & chạy migrations
python manage.py migrate

# 5. Seed dữ liệu mẫu
python manage.py seed_data

# 6. Chạy server
python manage.py runserver
```

Truy cập: http://127.0.0.1:8000

Nếu `DATABASE_URL` để trống, hệ thống dùng SQLite. Khi triển khai có thể cấu hình
PostgreSQL qua `DATABASE_URL`.

## Kiểm thử

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

## Triển khai production

Các biến môi trường tối thiểu:

```env
DEBUG=False
SECRET_KEY=<chuỗi bí mật dài và ngẫu nhiên>
DATABASE_URL=postgresql://user:password@host:5432/database
ALLOWED_HOSTS=jobs.example.edu.vn
CSRF_TRUSTED_ORIGINS=https://jobs.example.edu.vn
```

Sau mỗi lần triển khai:

```bash
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py check --deploy
```

Tin tuyển dụng đã được duyệt sẽ tự chuyển về trạng thái chờ duyệt khi doanh
nghiệp sửa nội dung. Chỉ doanh nghiệp đã xác minh mới được đăng tin, chỉnh sửa
tin và tìm kiếm ứng viên.

## Tài khoản Demo

| Vai trò | Email | Mật khẩu |
|---------|-------|----------|
| Admin | admin@kgu.edu.vn | Admin@123 |
| Sinh viên | student1@kgu.edu.vn | Student@123 |
| Doanh nghiệp | hr@fpt.com | Employer@123 |

## Các trang chính

| URL | Mô tả |
|-----|-------|
| `/` | Trang chủ - danh sách việc làm |
| `/accounts/login/` | Đăng nhập |
| `/accounts/register/` | Đăng ký |
| `/accounts/profile/` | Hồ sơ cá nhân |
| `/jobs/<id>/` | Chi tiết việc làm |
| `/jobs/post/` | Đăng tin (employer) |
| `/employer/jobs/` | Quản lý tin đăng (employer) |
| `/employer/candidates/` | Tìm ứng viên (employer) |
| `/applications/my-applications/` | Đơn ứng tuyển (student) |
| `/admin-panel/` | Admin dashboard |
| `/django-admin/` | Django admin |

## Cấu trúc dự án

```
KGU_Job/
├── kgu_job/          # Django project settings & URLs
├── accounts/         # App quản lý tài khoản (User, Student, Employer)
├── jobs/             # App quản lý tin tuyển dụng
├── applications/     # App quản lý ứng tuyển
├── templates/        # HTML templates
│   ├── accounts/     # Login, Register, Profile
│   ├── jobs/         # Home, Detail, Post, Manage
│   ├── applications/ # Apply, My Applications
│   └── admin_panel/  # Admin Dashboard, Users, Jobs, Stats
├── static/           # CSS, JS files
├── media/            # Upload files (CV, avatars)
└── db.sqlite3        # SQLite database
```
