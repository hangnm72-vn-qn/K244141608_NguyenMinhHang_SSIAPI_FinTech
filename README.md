# PORTFOLIO RISK ADVISOR
### The Market Atlas – Hệ thống phân tích rủi ro danh mục đầu tư

## 1. Giới thiệu

Portfolio Risk Advisor là ứng dụng hỗ trợ theo dõi và đánh giá rủi ro danh mục cổ phiếu trên thị trường chứng khoán Việt Nam. Hệ thống được xây dựng bằng Python và Streamlit, sử dụng dữ liệu thị trường từ SSI FastConnect API và lưu trữ dữ liệu bằng SQLite.

Ứng dụng tập trung vào việc cung cấp thông tin về mức độ tập trung, biến động, sụt giảm danh mục, Value at Risk (VaR), đóng góp rủi ro và thanh khoản. Các kết quả được trình bày qua bảng, biểu đồ và cảnh báo để hỗ trợ người dùng theo dõi danh mục.

**Phạm vi:** Ứng dụng phục vụ mục đích học tập, tham khảo và tự đánh giá rủi ro. Hệ thống không kết nối tài khoản giao dịch cá nhân, không đặt hoặc sửa lệnh mua bán và không đưa ra khuyến nghị mua/bán chứng khoán.

## 2. Chức năng chính

- **Tổng quan:** Theo dõi giá trị danh mục, tỷ trọng và các chỉ tiêu rủi ro tổng hợp.
- **Phân tích rủi ro:** Đánh giá HHI, biến động danh mục, MDD, VaR và tỷ lệ đóng góp rủi ro của từng mã.
- **Điều cần chú ý:** Hiển thị cảnh báo liên quan đến mức độ tập trung, biến động, thanh khoản và chất lượng dữ liệu.
- **Dữ liệu thị trường:** Lấy danh sách chứng khoán, cập nhật vũ trụ cổ phiếu và đồng bộ dữ liệu giá từ SSI.
- **Danh mục:** Quản lý các vị thế thông qua thông tin giao dịch và số lượng cổ phiếu nắm giữ.
- **Giao diện:** Hỗ trợ chế độ Sáng/Tối và hiển thị các thông tin phân tích bằng tiếng Việt.

## 3. Công nghệ sử dụng

| Thành phần | Công nghệ |
|---|---|
| Ngôn ngữ | Python |
| Giao diện | Streamlit |
| API dữ liệu | SSI FastConnect API (REST) |
| Cơ sở dữ liệu | SQLite |
| Xử lý dữ liệu | Pandas, NumPy |
| Biểu đồ | Plotly |
| Kiểm thử | Pytest |
| Cấu hình môi trường | python-dotenv |

## 4. Cấu trúc thư mục

```text
Portfolio-Goi1/
│
├── src/
│   ├── app.py
│   ├── ssi_client.py
│   ├── portfolio_store.py
│   ├── universe.py
│   └── risk_engine.py
│
├── tests/
│   ├── conftest.py
│   ├── fake_ui.py
│   ├── helpers.py
│   ├── test_risk_engine.py
│   ├── test_ui_smoke.py
│   ├── test_universe.py
│   ├── manual_refresh_hose.py
│   ├── manual_risk_edge_cases.py
│   └── manual_securities.py
│
├── scripts/
│   └── manual_test_multi_asset.py
│
├── data_sample/
│   └── prices_sample.csv
│
├── evidence/
│   └── pytest_result.txt
│
├── .streamlit/
│   └── config.toml
│
├── .env.example
├── .gitignore
├── requirements.txt
├── README.md
└── kiem_tra_doc_lap.py
```

**Lưu ý:** Cơ sở dữ liệu cá nhân được tạo khi ứng dụng vận hành và không được đưa vào kho mã nguồn. Tệp `data_sample/prices_sample.csv` là dữ liệu mẫu phục vụ chương trình kiểm chứng độc lập.

## 5. Yêu cầu môi trường

- Python 3.10 trở lên.
- pip.
- Kết nối Internet khi cần cài thư viện hoặc lấy dữ liệu từ SSI.
- Tài khoản và thông tin xác thực SSI FastConnect API nếu muốn thực hiện đồng bộ dữ liệu thị trường.

Phiên bản môi trường đã sử dụng trong quá trình kiểm thử:

- Python 3.12.8
- pytest 9.1.1

## 6. Cài đặt

Mở Terminal hoặc PowerShell tại thư mục dự án.

Tạo môi trường ảo:

```powershell
python -m venv .venv
```

Kích hoạt môi trường ảo:

```powershell
.\.venv\Scripts\Activate.ps1
```

Cài đặt thư viện:

```powershell
python -m pip install -r requirements.txt
```

Nếu PowerShell không cho phép kích hoạt môi trường ảo, có thể chạy lệnh sau trong phiên PowerShell hiện tại:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

Sau đó kích hoạt lại môi trường ảo.

## 7. Cấu hình SSI FastConnect API

Để sử dụng chức năng lấy dữ liệu thị trường, người dùng cần có thông tin xác thực SSI FastConnect API.

Tạo tệp `.env` tại thư mục gốc của dự án bằng cách sao chép tệp mẫu:

```powershell
Copy-Item .env.example .env
```

Mở `.env` và điền thông tin được SSI cấp:

```env
SSI_API_KEY=your_api_key
SSI_API_SECRET=your_api_secret
```

Không chia sẻ tệp `.env`, không đưa thông tin xác thực lên GitHub và không gửi khóa API trong báo cáo hoặc phụ lục.

Nếu chưa có thông tin xác thực SSI, người dùng vẫn có thể chạy các bài kiểm thử tự động và chương trình kiểm chứng độc lập bằng dữ liệu mẫu.

## 8. Khởi chạy ứng dụng

Tại thư mục gốc dự án, chạy:

```powershell
python -m streamlit run src/app.py
```

Streamlit sẽ khởi chạy ứng dụng và cung cấp địa chỉ truy cập trên trình duyệt. Nếu trình duyệt không tự mở, sử dụng địa chỉ Local URL được hiển thị trong Terminal.

Để cập nhật dữ liệu thị trường:

1. Mở trang **Dữ liệu thị trường**.
2. Thực hiện thao tác lấy danh sách chứng khoán thuộc VN100.
3. Sau khi danh sách hợp lệ được lưu, thực hiện thao tác **Đồng bộ vũ trụ** để tải dữ liệu giá.
4. Theo dõi trạng thái cập nhật và thời điểm phiên giá mới nhất trên giao diện.

Quá trình đồng bộ cần thông tin xác thực SSI hợp lệ và kết nối Internet.

## 9. Cơ sở dữ liệu và dữ liệu mẫu

Ứng dụng sử dụng SQLite để lưu trữ thông tin chứng khoán, vũ trụ cổ phiếu, dữ liệu giá lịch sử, nhật ký cập nhật và thông tin danh mục.

Cơ sở dữ liệu vận hành được lưu tại:

```text
data/portfolio_risk_advisor.db
```

Tệp cơ sở dữ liệu được tạo và cập nhật trong quá trình sử dụng. Dữ liệu cá nhân và cơ sở dữ liệu vận hành không được đóng gói trong kho mã nguồn.

Dự án cung cấp dữ liệu mẫu tại:

```text
data_sample/prices_sample.csv
```

Tệp này chứa dữ liệu giá lịch sử của bốn mã DXG, MSN, VPL và HAG, gồm 67 quan sát giá, tương ứng 66 phiên lợi suất trong giai đoạn 25/08/2026–30/11/2026. Dữ liệu mẫu được sử dụng cho chương trình kiểm chứng độc lập, không thay thế dữ liệu thị trường được đồng bộ trực tiếp khi vận hành ứng dụng.

## 10. Kiểm thử và kiểm chứng

### 10.1. Kiểm thử tự động bằng Pytest

Tại thư mục gốc dự án, chạy:

```powershell
python -m pytest -v
```

Bộ kiểm thử tự động gồm 55 trường hợp:

| Tệp kiểm thử | Số trường hợp |
|---|---:|
| `tests/test_risk_engine.py` | 17 |
| `tests/test_ui_smoke.py` | 32 |
| `tests/test_universe.py` | 6 |
| **Tổng cộng** | **55** |

Kết quả lần kiểm thử gần nhất trong quá trình phát triển: **55 passed**.

Các tệp có tiền tố `manual_` là những chương trình kiểm tra thủ công, không thuộc 55 trường hợp kiểm thử tự động của Pytest. Một số chương trình có thể yêu cầu kết nối SSI hoặc cơ sở dữ liệu đã được chuẩn bị trước.

### 10.2. Kiểm chứng độc lập các chỉ tiêu rủi ro

Chạy chương trình:

```powershell
python kiem_tra_doc_lap.py
```

Chương trình đọc dữ liệu từ `data_sample/prices_sample.csv` và tính toán độc lập các chỉ tiêu:

- Giá trị thị trường và tỷ trọng từng cổ phiếu.
- HHI.
- Biến động danh mục quy năm.
- Mức sụt giảm tối đa (MDD).
- VaR 95% trong một phiên và VaR quy tiền.
- Tỷ lệ đóng góp rủi ro của từng cổ phiếu.

Chương trình không yêu cầu kết nối SSI hoặc sử dụng cơ sở dữ liệu cá nhân, miễn là tệp dữ liệu mẫu được giữ nguyên vị trí trong thư mục dự án.

## 11. Lưu ý khi sử dụng

- Dữ liệu giá phụ thuộc vào khả năng truy cập và phản hồi của SSI FastConnect API.
- Người dùng cần thực hiện đồng bộ dữ liệu để cập nhật các phiên giá mới.
- Chất lượng và độ dài lịch sử dữ liệu có ảnh hưởng đến độ tin cậy của kết quả phân tích.
- Cần kiểm tra thời điểm phiên giá gần nhất trước khi sử dụng các chỉ tiêu rủi ro.
- Dữ liệu mẫu chỉ phục vụ mục đích kiểm chứng, không phải dữ liệu cập nhật trực tiếp.

## 12. Phạm vi và hạn chế kỹ thuật

1. **Nguồn dữ liệu:** Hệ thống hiện sử dụng SSI FastConnect API thông qua REST API; chưa triển khai WebSocket để nhận dữ liệu thời gian thực.
2. **Độ dài dữ liệu:** Độ tin cậy của một số chỉ tiêu phụ thuộc vào số phiên giá có sẵn. Bộ dữ liệu mẫu dùng cho kiểm chứng độc lập chỉ gồm 67 quan sát giá.
3. **Tỷ trọng lịch sử:** Mô hình sử dụng tỷ trọng danh mục hiện tại để phân tích chuỗi lợi suất lịch sử, chưa tái dựng tỷ trọng thay đổi theo từng giao dịch trong quá khứ.
4. **VaR:** Chỉ tiêu VaR được tính theo phương pháp tham số với giả định phân phối chuẩn, do đó kết quả có thể chưa phản ánh đầy đủ các biến động cực đoan.
5. **Lưu trữ:** SQLite phù hợp với phạm vi ứng dụng đơn người dùng và quy mô thử nghiệm; chưa hướng đến xử lý đồng thời ở quy mô lớn.
6. **Cập nhật dữ liệu:** Người dùng chủ động thực hiện đồng bộ, hệ thống chưa có lịch tự động cập nhật định kỳ.

## 13. Thông tin dự án

**Tên dự án:** Portfolio Risk Advisor – The Market Atlas

**Mục đích:** Xây dựng ứng dụng hỗ trợ theo dõi và phân tích rủi ro danh mục cổ phiếu.

**Đối tượng sử dụng:** Người học tài chính, nhà đầu tư cá nhân và người có nhu cầu tìm hiểu về các chỉ tiêu rủi ro danh mục.

**Lưu ý:** Đây là sản phẩm phục vụ mục đích học tập và tham khảo, không thay thế tư vấn đầu tư chuyên nghiệp.