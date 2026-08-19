# Phát hiện Té ngã Thời gian thực (MediaPipe Pose)

Hệ thống phát hiện người ngã (Fall Detection) thời gian thực, sử dụng **MediaPipe Pose**.
Chạy trên CPU, không cần GPU NVIDIA hay PyTorch.

## Cấu trúc thư mục

| File | Mô tả |
|------|--------|
| `fall_detector.py` | Core logic: nhận trực tiếp MediaPipe landmarks, tính góc cột sống, vận tốc rơi, state machine xác nhận ngã. |
| `main.py` | Kết nối webcam, MediaPipe, hiển thị OpenCV, gửi SOS qua API + Socket.IO. |
| `setup.bat` | Cài đặt thư viện trên Windows. |
| `requirements.txt` | Danh sách dependencies. |

## Cài đặt (Windows)

```bat
cd fall_detection
setup.bat
```

Hoặc cài thủ công:

```bat
pip install -r requirements.txt
```

## Chạy

```bat
python main.py
```

Nhấn phím `q` trên cửa sổ hình ảnh để thoát.

## Thuật toán Heuristic

MediaPipe theo dõi một người và trả về 33 landmark. `FallDetector` sử dụng trực tiếp các landmark này (vai, hông, gối, mắt cá) để:

1. **Spine Angle (Góc cột sống):** Góc giữa đường nối vai–hông so với mặt đất. Nếu nhỏ hơn ngưỡng thì đang nằm.
2. **Drop Velocity (Vận tốc rơi):** Vận tốc rơi của vai. Rơi nhanh + nằm lâu thì xác nhận ngã.
3. **State Machine:** Drop trigger, theo dõi thời gian nằm, xác nhận ngã, gửi SOS.

Các ngưỡng có thể chỉnh bằng thanh trượt (Trackbar) trong cửa sổ hiển thị.

## Tích hợp Backend

- Lấy `elderProfileId` từ `GET /api/elder/default`
- Gửi SOS qua `POST /api/sos` khi phát hiện té ngã
- Stream video qua Socket.IO event `video_frame` lên Caregiver Dashboard

## Lưu ý

- Hiện tại ưu tiên **một người** trong khung hình.
- Nếu cần nhiều người, chuyển sang MediaPipe Tasks Pose Landmarker với `num_poses`.
- Có thể tùy chỉnh các thông số trong `main.py` để phù hợp với góc đặt camera thực tế.
