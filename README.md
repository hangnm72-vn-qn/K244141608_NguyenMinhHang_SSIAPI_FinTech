# PORTFOLIO RISK ADVISOR
### The Market Atlas – Portfolio Risk Analysis System

Ứng dụng hỗ trợ theo dõi, phân tích và đánh giá rủi ro danh mục đầu tư chứng khoán, sử dụng dữ liệu thị trường từ **SSI FastConnect API**.

## 1. Giới thiệu dự án

**Portfolio Risk Advisor** là dự án học thuật thuộc lĩnh vực Công nghệ tài chính (FinTech), được xây dựng nhằm hỗ trợ người dùng quản lý thông tin danh mục và đánh giá mức độ rủi ro thông qua các phương pháp phân tích định lượng.

Ứng dụng sử dụng dữ liệu giá chứng khoán lịch sử kết hợp với thông tin nắm giữ và giao dịch để tính toán, trực quan hóa các chỉ số rủi ro.

### Các chỉ số phân tích chính

- **HHI (Herfindahl–Hirschman Index):** Đánh giá mức độ tập trung danh mục.
- **Annualized Volatility:** Đo lường biến động danh mục quy năm.
- **Maximum Drawdown (MDD):** Xác định mức sụt giảm tối đa.
- **Value at Risk (VaR):** Ước tính mức tổn thất tiềm năng ở mức tin cậy xác định.
- **Risk Contribution:** Đánh giá mức đóng góp rủi ro của từng tài sản.
- **Liquidity Analysis:** Hỗ trợ đánh giá khả năng thanh khoản của các vị thế.

## 2. Chức năng chính

Hệ thống gồm các khu vực chức năng:

1. **Tổng quan:** Hiển thị thông tin tổng hợp về danh mục và trạng thái dữ liệu.
2. **Phân tích rủi ro:** Tính toán và trực quan hóa các chỉ số rủi ro danh mục.
3. **Điều cần chú ý:** Tổng hợp các cảnh báo liên quan đến mức độ rủi ro và chất lượng dữ liệu.
4. **Dữ liệu thị trường:** Tải danh sách chứng khoán VN100 từ SSI và đồng bộ dữ liệu giá lịch sử.
5. **Danh mục:** Quản lý thông tin vị thế và giao dịch được nhập vào hệ thống.

Quy trình tải danh sách chứng khoán và đồng bộ dữ liệu giá được thực hiện qua hai thao tác riêng biệt.

## 3. Công nghệ sử dụng

| Công nghệ | Vai trò |
|---|---|
| Python | Ngôn ngữ lập trình |
| Streamlit | Xây dựng giao diện web |
| Pandas, NumPy | Xử lý dữ liệu và tính toán định lượng |
| Plotly | Trực quan hóa dữ liệu |
| SQLite | Lưu trữ dữ liệu cục bộ |
| SSI FastConnect API | Truy xuất dữ liệu thị trường |
| Pytest | Kiểm thử tự động |

## 4. Cấu trúc dự án

```text
MSSV_HoTen_NEOAPI_FinTech/
│
├── evidence/
│   └── pytest_result.txt
│
├── scripts/
│   └── manual_test_multi_asset.py
│
├── src/
│   ├── app.py
│   ├── portfolio_store.py
│   ├── risk_engine.py
│   ├── ssi_client.py
│   └── universe.py
│
├── tests/
│   ├── conftest.py
│   ├── fake_ui.py
│   ├── helpers.py
│   ├── manual_test_multi_asset.py
│   ├── test_refresh_hose.py
│   ├── test_risk_edge_cases.py
│   ├── test_risk_engine.py
│   ├── test_securities.py
│   ├── test_ui_smoke.py
│   └── test_universe.py
│
├── .env.example
├── .gitignore
├── README.md
├── kiem_tra_doc_lap.py
└── requirements.txt
```

Các tệp database, dữ liệu cá nhân, khóa API và file phát sinh trong quá trình chạy không được đóng gói trong mã nguồn bàn giao.

## 5. Yêu cầu môi trường

- Windows 10/11 hoặc hệ điều hành hỗ trợ Python.
- Python 3.12 được khuyến nghị.
- Kết nối Internet khi sử dụng chức năng truy xuất dữ liệu thị trường.
- SSI FastConnect API Key và API Secret hợp lệ nếu muốn đồng bộ dữ liệu trực tiếp.

**Lưu ý:** Mã nguồn bàn giao không bao gồm thông tin xác thực SSI hoặc database cá nhân. Người sử dụng cần tự cấu hình thông tin API hợp lệ để sử dụng chức năng đồng bộ dữ liệu trực tiếp.

## 6. Cài đặt dự án

Mở PowerShell hoặc Terminal tại thư mục gốc dự án.

### Bước 1. Tạo môi trường ảo

```powershell
python -m venv .venv
```

### Bước 2. Kích hoạt môi trường ảo

Trên Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Nếu PowerShell không cho phép kích hoạt môi trường ảo, có thể cấu hình quyền thực thi phù hợp hoặc sử dụng trực tiếp Python trong thư mục `.venv\Scripts`.

### Bước 3. Cài đặt thư viện

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## 7. Cấu hình SSI FastConnect API

Để sử dụng chức năng đồng bộ dữ liệu thị trường:

**Bước 1:** Sao chép tệp `.env.example` tại thư mục gốc và đổi tên bản sao thành `.env`.

**Bước 2:** Mở `.env` và điền thông tin xác thực SSI được cấp.

Ví dụ cấu trúc:

```env
SSI_API_KEY=your_actual_api_key
SSI_API_SECRET=your_actual_api_secret
```

**Lưu ý bảo mật:**

- Không chia sẻ API Key và API Secret.
- Không tải tệp `.env` lên GitHub.
- Không đưa thông tin xác thực vào file ZIP bàn giao.
- Chỉ sử dụng `.env.example` với giá trị minh họa khi chia sẻ mã nguồn.

## 8. Khởi chạy ứng dụng

Tại thư mục gốc dự án, chạy:

```powershell
python -m streamlit run src/app.py
```

Sau khi khởi chạy, Streamlit sẽ cung cấp địa chỉ truy cập ứng dụng trên Terminal. Mở địa chỉ này bằng trình duyệt để sử dụng.

### Quy trình cập nhật dữ liệu thị trường

1. Cấu hình SSI API Key và API Secret trong `.env`.
2. Mở trang **Dữ liệu thị trường**.
3. Thực hiện tải danh sách chứng khoán VN100.
4. Tiếp tục nhấn **Đồng bộ vũ trụ** để tải dữ liệu giá lịch sử.
5. Kiểm tra trạng thái cập nhật và chất lượng dữ liệu.
6. Sử dụng dữ liệu đã đồng bộ để quản lý danh mục và phân tích rủi ro.

Việc tải danh sách VN100 và đồng bộ dữ liệu giá là hai thao tác riêng biệt.

## 9. Dữ liệu và lưu trữ

Ứng dụng sử dụng SQLite để lưu trữ cục bộ các thông tin như:

- Danh sách chứng khoán.
- Dữ liệu giá lịch sử.
- Thông tin danh mục nắm giữ.
- Lịch sử giao dịch.
- Nhật ký cập nhật dữ liệu.

Database được sử dụng trong thư mục `data/` của dự án và không được cung cấp trong bộ mã nguồn bàn giao.

Khi triển khai trên máy mới, người dùng cần thực hiện cấu hình môi trường và cập nhật dữ liệu thị trường trước khi sử dụng các chức năng phân tích phụ thuộc vào dữ liệu lịch sử.

## 10. Kiểm thử và kiểm chứng

### 10.1. Kiểm thử tự động

Để chạy toàn bộ bộ kiểm thử:

```powershell
python -m pytest -v
```

Kết quả kiểm thử được lưu trong:

```text
evidence/pytest_result.txt
```

Tại thời điểm hoàn thiện dự án, bộ kiểm thử ghi nhận **55 tests passed**.

### 10.2. Kiểm chứng độc lập

Dự án có script kiểm chứng độc lập các chỉ số rủi ro:

```powershell
python -X utf8 kiem_tra_doc_lap.py
```

Script sử dụng database SQLite đã được đồng bộ và danh mục mẫu được khai báo trong mã nguồn để tính toán độc lập các chỉ số như giá trị danh mục, tỷ trọng, HHI, biến động năm, MDD, VaR và đóng góp rủi ro.

**Điều kiện:** Cần có database đã được khởi tạo và chứa dữ liệu giá lịch sử phù hợp. Script này không thay thế bước cài đặt và đồng bộ dữ liệu ban đầu.

## 11. Một số lưu ý khi sử dụng

- Nếu thiếu API Key hoặc API Secret, kiểm tra lại tệp `.env` và tên biến cấu hình.
- Nếu không kết nối được SSI, kiểm tra kết nối Internet, thông tin xác thực và khả năng truy cập dịch vụ.
- Nếu chưa có dữ liệu giá, thực hiện tải danh sách chứng khoán và đồng bộ dữ liệu.
- Nếu script kiểm chứng độc lập báo thiếu dữ liệu, cần kiểm tra database và lịch sử giá của các mã chứng khoán được sử dụng.
- Kết quả phân tích phụ thuộc vào chất lượng, phạm vi và thời điểm cập nhật dữ liệu đầu vào.

## 12. Phạm vi và giới hạn hệ thống

Portfolio Risk Advisor được phát triển phục vụ mục đích học tập, nghiên cứu và hỗ trợ tự đánh giá rủi ro danh mục.

Hệ thống:

- Không kết nối trực tiếp với tài khoản giao dịch chứng khoán của người dùng.
- Không thực hiện đặt, sửa hoặc hủy lệnh mua bán.
- Không đưa ra khuyến nghị mua hoặc bán chứng khoán.
- Không thay thế quyết định đầu tư hoặc tư vấn tài chính chuyên nghiệp.

## 13. Thông tin dự án
**Nguyễn Minh Hằng**

Dự án học thuật – Công nghệ tài chính  
Khoa Tài chính – Ngân hàng  
Trường Đại học Kinh tế – Luật, ĐHQG-HCM

---
*Portfolio Risk Advisor – A FinTech academic project for portfolio risk analysis and assessment.*

