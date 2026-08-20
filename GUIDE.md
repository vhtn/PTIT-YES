# Hướng dẫn chạy hệ thống An Gia (CareConnect)

Hệ thống gồm **3 thành phần** chạy đồng thời trên máy tính:

| # | Thành phần | Thư mục | Chức năng |
|---|-----------|---------|-----------|
| 1 | **Backend** | `backend/` | API server + Socket.io real-time |
| 2 | **Mobile Web** | `mobile/` | Giao diện cho người cao tuổi & người chăm sóc |
| 3 | **AI Fall Detection** | `fall_detection/` | Phát hiện té ngã qua webcam, tự gửi SOS |

---

## Yêu cầu cài đặt

- **Node.js** v18 trở lên — kiểm tra: `node -v`
- **Python** 3.10 trở lên — kiểm tra: `python --version`
- **Webcam** (cho module AI phát hiện té ngã)

---

## Bước 0 — Lấy IP máy tính

Chạy lệnh này ở thư mục gốc để lấy IP mạng LAN:

```powershell
node get-ip.js
```

Ghi nhớ IP hiển thị (ví dụ `192.168.1.100`), sẽ dùng ở Bước 2.

---

## Bước 1 — Chạy Backend

Mở **Terminal 1**:

```powershell
cd backend
npm install
```

Tạo file `.env` trong thư mục `backend/` với nội dung:

```
DATABASE_URL="file:./dev.db"
PORT=3000
```

Build và chạy:

```powershell
npm run build
npm run dev
```

Kiểm tra: mở trình duyệt vào `http://localhost:3000/health` — thấy `{"status":"OK"}` là thành công.

> Nếu port 3000 bị chiếm, chạy `.\kill-port.ps1 3000` ở thư mục gốc.

---

## Bước 2 — Chạy Mobile Web

Mở **Terminal 2**:

```powershell
cd mobile
npm install
```

Trỏ app về backend local (thay `<IP>` bằng IP lấy ở Bước 0):

```powershell
$env:EXPO_PUBLIC_API_URL="http://<IP>:3000"
npm start
```

Sau khi Expo khởi động:
- Nhấn **`w`** để mở trên trình duyệt web
- Hoặc quét **mã QR** bằng Expo Go trên điện thoại (cùng mạng WiFi)
- Hoặc nhấn **`a`** cho Android emulator

---

## Bước 3 — Chạy AI Fall Detection

Mở **Terminal 3**:

```powershell
cd fall_detection
pip install -r requirements.txt
```

**Quan trọng** — sửa file `fall_detection/main.py` dòng 14, đổi URL về backend local:

```python
# Đổi từ:
API_BASE_URL = "https://an-gia-backend.onrender.com/api"
# Thành:
API_BASE_URL = "http://localhost:3000/api"
```

Chạy:

```powershell
python main.py
```

Chương trình sẽ mở webcam và hiển thị cửa sổ phát hiện tư thế. Khi phát hiện té ngã, SOS tự động gửi đến caregiver. Nhấn **`q`** để thoát.

---

## Tóm tắt

Khi cả 3 terminal đều chạy:

```
Terminal 1:  backend         -> http://localhost:3000      (API + Socket.io)
Terminal 2:  mobile          -> http://localhost:8081      (Giao diện web)
Terminal 3:  fall_detection  -> Cửa sổ webcam OpenCV      (AI phát hiện té ngã)
```

---

## Dữ liệu demo có sẵn

Sau khi build backend, hệ thống tự seed dữ liệu demo:

- **Người cao tuổi:** SĐT `0901234567` — có sẵn thuốc Omega-3, Men tiêu hóa, Calcium, Huyết áp
- **Người chăm sóc:** SĐT `0987654321`

---

## Xử lý lỗi thường gặp

| Lỗi | Cách sửa |
|-----|---------|
| Port 3000 bị chiếm | `.\kill-port.ps1 3000` |
| Mobile không kết nối backend | Kiểm tra `EXPO_PUBLIC_API_URL` đúng IP chưa, cùng mạng WiFi chưa |
| AI không gửi được SOS | Kiểm tra `API_BASE_URL` trong `main.py` trỏ đúng `http://localhost:3000/api` |
| Prisma lỗi khi build | Xoá `backend/prisma/dev.db` rồi chạy lại `npm run build` |
