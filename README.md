# Portfolio Risk Advisor

Ứng dụng hỗ trợ theo dõi, phân tích và đánh giá rủi ro danh mục đầu tư chứng khoán, sử dụng dữ liệu thị trường từ SSI FastConnect API.

## 1. Giới thiệu

**Portfolio Risk Advisor** là dự án học thuật thuộc lĩnh vực FinTech, hướng đến hỗ trợ người dùng quản lý thông tin danh mục và đánh giá các yếu tố rủi ro trong quá trình đầu tư chứng khoán.

Ứng dụng được xây dựng bằng Python và Streamlit, sử dụng dữ liệu giá lịch sử để tính toán các chỉ số như:

- HHI – chỉ số đo lường mức độ tập trung danh mục.
- Annualized Volatility – biến động danh mục quy năm.
- Maximum Drawdown (MDD) – mức sụt giảm tối đa.
- Value at Risk (VaR) – giá trị rủi ro ước tính.
- Risk Contribution – mức đóng góp rủi ro của từng tài sản.
- Liquidity – khả năng thanh khoản của các vị thế.

Hệ thống sử dụng SSI FastConnect API để lấy dữ liệu thị trường, SQLite để lưu trữ dữ liệu và Plotly để trực quan hóa kết quả.

**Phạm vi sử dụng:** Ứng dụng phục vụ mục đích học tập và nghiên cứu, không phải công cụ tư vấn đầu tư, không kết nối tài khoản giao dịch và không thực hiện đặt lệnh mua hoặc bán chứng khoán.

## 2. Công nghệ sử dụng

| Công nghệ | Vai trò |
|---|---|
| Python | Ngôn ngữ lập trình chính |
| Streamlit | Xây dựng giao diện web |
| Pandas, NumPy | Xử lý dữ liệu và tính toán định lượng |
| Plotly | Trực quan hóa dữ liệu |
| SQLite | Lưu trữ dữ liệu cục bộ |
| SSI FastConnect API | Truy xuất dữ liệu thị trường |
| Pytest | Kiểm thử tự động |

## 3. Cấu trúc dự án

```text
MSSV_HoTen_NEOAPI_FinTech/
│
├── .streamlit/
│   └── config.toml
│
├── evidence/
│   ├── pytest_result.txt
│   └── kiem_chung_doc_lap.txt
│
├── scripts/
│
├── src/
│   ├── __init__.py
│   ├── app.py
│   ├── portfolio_store.py
│   ├── risk_engine.py
│   ├── ssi_client.py
│   └── universe.py
│
├── tests/
│
├── .env.example
├── .gitignore
├── README.md
├── requirements.txt
└── kiem_tra_doc_lap.py
```

*Lưu ý: Cấu trúc trên mô tả các thành phần chính. Các thư mục dữ liệu và tệp phát sinh trong quá trình vận hành không nhất thiết được đóng gói cùng mã nguồn.*

## 4. Yêu cầu môi trường

- Windows 10/11 hoặc hệ điều hành có hỗ trợ Python.
- Python 3.12 được khuyến nghị.
- Kết nối Internet để truy xuất dữ liệu từ SSI FastConnect API.
- Để thực hiện chức năng đồng bộ dữ liệu thị trường trực tiếp, người dùng cần có SSI FastConnect API Key và API Secret hợp lệ. Mã nguồn được cung cấp không bao gồm thông tin xác thực hoặc cơ sở dữ liệu cá nhân.

## 5. Cài đặt

### Bước 1. Tạo môi trường ảo

Tại thư mục gốc dự án, mở Terminal và chạy:

```bash
python -m venv .venv
```

### Bước 2. Kích hoạt môi trường ảo

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Nếu PowerShell chặn việc kích hoạt môi trường ảo, có thể chạy trực tiếp các lệnh Python bằng đường dẫn `.venv\Scripts\python.exe` mà không cần kích hoạt.

### Bước 3. Cài đặt thư viện

```bash
python -m pip install -r requirements.txt
```

## 6. Cấu hình SSI FastConnect API

1. Sao chép `.env.example` thành một tệp mới có tên `.env` tại thư mục gốc dự án.
2. Mở `.env` và điền API Key, API Secret được SSI cấp.

Nội dung minh họa:

```dotenv
SSI_API_KEY=your_actual_api_key
SSI_API_SECRET=your_actual_api_secret
```

**Lưu ý bảo mật:**
- Không chia sẻ API Key và API Secret.
- Không đưa tệp `.env` lên GitHub hoặc gửi kèm trong ZIP bàn giao.
- Chỉ sử dụng `.env.example` với các giá trị trống khi chia sẻ mã nguồn.

## 7. Khởi chạy ứng dụng

Tại thư mục gốc dự án, chạy:

```bash
python -m streamlit run src/app.py
```

Sau khi khởi chạy, Streamlit sẽ hiển thị địa chỉ truy cập ứng dụng trên Terminal. Mở địa chỉ được cung cấp bằng trình duyệt.

### Quy trình cập nhật dữ liệu

1. Kiểm tra cấu hình API Key và API Secret.
2. Sử dụng chức năng tải danh sách chứng khoán VN100.
3. Nhấn **Đồng bộ vũ trụ** để tải dữ liệu giá lịch sử.
4. Kiểm tra trạng thái cập nhật dữ liệu.
5. Quản lý danh mục và xem kết quả phân tích rủi ro.

Hai thao tác tải danh sách VN100 và đồng bộ dữ liệu giá được thực hiện riêng biệt.

## 8. Dữ liệu và lưu trữ

Ứng dụng sử dụng SQLite để lưu trữ thông tin chứng khoán, dữ liệu giá lịch sử, danh mục và các giao dịch được nhập vào hệ thống.

Database được sử dụng cục bộ trong thư mục `data/`. Tệp database không được đưa lên GitHub hoặc đóng gói trong phiên bản mã nguồn bàn giao.

Khi sử dụng trên máy mới, người dùng cần cấu hình SSI FastConnect API và thực hiện quy trình cập nhật dữ liệu để phục vụ phân tích.

## 9. Kiểm thử

Để chạy toàn bộ kiểm thử tự động, sử dụng lệnh:

```bash
python -m pytest -v
```

Để kiểm chứng độc lập các chỉ số rủi ro bằng script riêng:

```bash
python -X utf8 kiem_tra_doc_lap.py
```

Script kiểm chứng độc lập sử dụng dữ liệu SQLite đã được đồng bộ và danh mục mẫu được khai báo trong mã nguồn.

## 10. Xử lý một số lỗi thường gặp

- **Thiếu API Key hoặc API Secret:** Kiểm tra tệp `.env` và tên các biến cấu hình.
- **Không kết nối được SSI:** Kiểm tra Internet, thông tin xác thực và khả năng truy cập dịch vụ SSI.
- **Chưa có dữ liệu giá:** Thực hiện tải danh sách chứng khoán và nhấn đồng bộ dữ liệu giá.
- **Thiếu dữ liệu khi kiểm chứng độc lập:** Đảm bảo database đã được khởi tạo và có dữ liệu giá của các mã được khai báo trong script.

## 11. Tác giả

**Nguyễn Minh Hằng**

Dự án học thuật – Công nghệ tài chính  
Khoa Tài chính – Ngân hàng  
Trường Đại học Kinh tế – Luật, ĐHQG-HCM
