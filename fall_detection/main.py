import cv2
import time
import numpy as np
import requests
import threading
import socketio
import base64
import queue
import os
import urllib.request
import mediapipe as mp
from fall_detector import FallDetector

API_BASE_URL = "https://an-gia-backend.onrender.com/api"
COOLDOWN_SECONDS = 30
MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pose_landmarker_lite.task")
MODEL_URL = "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/latest/pose_landmarker_lite.task"


def ensure_model():
    if not os.path.exists(MODEL_PATH) or os.path.getsize(MODEL_PATH) < 1_000_000:
        print(f"Dang tai model tu {MODEL_URL}...")
        urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)
        print(f"Da tai xong: {os.path.getsize(MODEL_PATH)} bytes")


def draw_text_with_bg(img, text, pos, font=cv2.FONT_HERSHEY_SIMPLEX,
                      scale=1.0, color=(255, 255, 255), thickness=2,
                      bg_color=(0, 0, 0)):
    (tw, th), baseline = cv2.getTextSize(text, font, scale, thickness)
    x, y = pos
    cv2.rectangle(img, (x, y - th - baseline), (x + tw, y + baseline), bg_color, -1)
    cv2.putText(img, text, (x, y), font, scale, color, thickness)


class CameraStream:
    def __init__(self, src=0):
        self.cap = cv2.VideoCapture(src)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)
        self.ret, self.frame = self.cap.read()
        self.running = True
        self.lock = threading.Lock()
        self.thread = threading.Thread(target=self._update, daemon=True)

    def start(self):
        self.thread.start()
        return self

    def _update(self):
        while self.running:
            ret, frame = self.cap.read()
            with self.lock:
                self.ret, self.frame = ret, frame

    def read(self):
        with self.lock:
            return self.ret, self.frame.copy() if self.ret else (False, None)

    def isOpened(self):
        return self.cap.isOpened()

    def release(self):
        self.running = False
        self.thread.join()
        self.cap.release()


class SocketIOStream:
    def __init__(self, sio):
        self.sio = sio
        self.q = queue.Queue(maxsize=3)
        self.running = True
        self.thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self.thread.start()
        return self

    def send_frame(self, frame):
        if self.q.full():
            try:
                self.q.get_nowait()
            except queue.Empty:
                pass
        self.q.put(frame)

    def _run(self):
        while self.running:
            try:
                frame = self.q.get(timeout=0.1)
                if self.sio.connected:
                    small = cv2.resize(frame, (640, 360))
                    ok, buf = cv2.imencode('.jpg', small,
                                           [int(cv2.IMWRITE_JPEG_QUALITY), 70])
                    if ok:
                        b64 = base64.b64encode(buf).decode('utf-8')
                        self.sio.emit('video_frame', {'frame': b64})
                self.q.task_done()
            except queue.Empty:
                pass
            except Exception:
                pass

    def stop(self):
        self.running = False
        self.thread.join()


def draw_landmarks_on_frame(frame, pose_landmarks):
    connections = mp.tasks.vision.PoseLandmarksConnections.POSE_LANDMARKS
    fh, fw = frame.shape[:2]
    for conn in connections:
        start = pose_landmarks[conn.start]
        end = pose_landmarks[conn.end]
        if start.visibility > 0.5 and end.visibility > 0.5:
            pt1 = (int(start.x * fw), int(start.y * fh))
            pt2 = (int(end.x * fw), int(end.y * fh))
            cv2.line(frame, pt1, pt2, (0, 255, 0), 2)
    for lm in pose_landmarks:
        if lm.visibility > 0.5:
            cx, cy = int(lm.x * fw), int(lm.y * fh)
            cv2.circle(frame, (cx, cy), 4, (0, 0, 255), -1)


def main():
    ensure_model()

    print("Dang lay thong tin Elder tu he thong...")
    elder_profile_id = None
    try:
        resp = requests.get(f"{API_BASE_URL}/elder/default", timeout=5)
        if resp.status_code == 200:
            data = resp.json()
            ep = data.get("elderProfile")
            if ep:
                elder_profile_id = ep["id"]
                print(f"OK: elderProfileId = {elder_profile_id}")
            else:
                print("Loi: Khong tim thay elderProfile.")
        else:
            print(f"Loi: API tra ve {resp.status_code}")
    except Exception as exc:
        print(f"Khong the ket noi Backend: {exc}")

    if not elder_profile_id:
        print("CANH BAO: Khong lay duoc thong tin nguoi cao tuoi.")
        print("He thong van chay nhung khong gui duoc SOS.")

    sio = socketio.Client()
    try:
        socket_url = API_BASE_URL.replace("/api", "")
        print(f"Ket noi Socket.IO toi {socket_url}...")
        sio.connect(socket_url)
        print("Socket.IO OK!")
    except Exception as exc:
        print(f"Khong the ket noi Socket.IO: {exc}")

    print("Khoi tao MediaPipe PoseLandmarker...")
    vision = mp.tasks.vision
    opts = vision.PoseLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=MODEL_PATH),
        running_mode=vision.RunningMode.VIDEO,
        num_poses=1,
        min_pose_detection_confidence=0.5,
        min_tracking_confidence=0.5,
    )
    landmarker = vision.PoseLandmarker.create_from_options(opts)

    detector = FallDetector(
        spine_angle_threshold=40,
        drop_velocity_threshold=0.5,
    )

    print("Khoi tao Camera...")
    cam_stream = CameraStream(0).start()
    if not cam_stream.isOpened():
        print("Khong the mo webcam!")
        return

    print("Khoi tao Socket.IO stream...")
    socket_stream = SocketIOStream(sio).start()

    window_name = "Fall Detection - MediaPipe Pose"
    cv2.namedWindow(window_name)

    def nothing(_):
        pass

    cv2.createTrackbar("Angle Thr.", window_name, 40, 90, nothing)
    cv2.createTrackbar("Stand Vel. x10", window_name, 16, 20, nothing)
    cv2.createTrackbar("Sit Vel. x10", window_name, 12, 20, nothing)
    cv2.createTrackbar("Lying Dur. x10", window_name, 10, 50, nothing)
    cv2.createTrackbar("Fall Win. x10", window_name, 20, 100, nothing)

    print("========================================")
    print("Bat dau Fall Detection. Nhan 'q' de thoat.")
    print("========================================")

    prev_time = time.time()
    last_alert_time = {}
    frame_ts = 0

    def send_sos_alert(profile_id):
        if not profile_id:
            return
        try:
            print(">> DANG GUI CANH BAO SOS...")
            payload = {
                "elderProfileId": profile_id,
                "locationAddr": "Phat hien te nga tu Camera AI phong khach!",
            }
            res = requests.post(f"{API_BASE_URL}/sos", json=payload, timeout=5)
            if res.status_code == 201:
                print(">> [OK] DA GUI SOS TOI CAREGIVER!")
            else:
                print(f">> [LOI] Server tra ve: {res.status_code}")
        except Exception as exc:
            print(f">> [LOI] Khong the gui SOS: {exc}")

    while True:
        ret, frame = cam_stream.read()
        if not ret or frame is None:
            time.sleep(0.01)
            continue

        detector.spine_angle_threshold = cv2.getTrackbarPos("Angle Thr.", window_name)
        detector.drop_velocity_threshold = cv2.getTrackbarPos("Stand Vel. x10", window_name) / 10.0
        detector.sitting_vel_threshold = cv2.getTrackbarPos("Sit Vel. x10", window_name) / 10.0
        detector.lying_duration_threshold = cv2.getTrackbarPos("Lying Dur. x10", window_name) / 10.0
        detector.fall_window_threshold = cv2.getTrackbarPos("Fall Win. x10", window_name) / 10.0

        current_time = time.time()
        fps = 1.0 / max(current_time - prev_time, 1e-6)
        prev_time = current_time

        fh, fw = frame.shape[:2]
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        frame_ts += 1
        timestamp_ms = int(frame_ts * (1000 / 30))
        result = landmarker.detect_for_video(mp_image, timestamp_ms)
        annotated = frame.copy()

        if result.pose_landmarks and len(result.pose_landmarks) > 0:
            landmarks = result.pose_landmarks[0]
            draw_landmarks_on_frame(annotated, landmarks)

            bbox = FallDetector.get_bbox(landmarks, fw, fh)

            if bbox is not None:
                is_fall, reasons, metrics = detector.process(landmarks, fw, fh, track_id=1)

                x1, y1, x2, y2 = map(int, bbox[:4])

                if is_fall:
                    if elder_profile_id:
                        if (1 not in last_alert_time
                                or (current_time - last_alert_time[1]) > COOLDOWN_SECONDS):
                            last_alert_time[1] = current_time
                            threading.Thread(target=send_sos_alert,
                                             args=(elder_profile_id,)).start()
                    color = (0, 0, 255)
                    label = "FALL DETECTED"
                else:
                    color = (0, 255, 0)
                    label = "Normal"

                cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
                draw_text_with_bg(annotated, label, (x1, y1 - 85),
                                  scale=1.2, color=color, thickness=3)

                info_text = f"{metrics.get('Posture', '??')} (Base: {metrics.get('Base', '??')})"
                draw_text_with_bg(annotated, info_text, (x1, y1 - 50),
                                  scale=1, color=(255, 255, 0), thickness=2)

                detail = f"Vel: {metrics.get('Vel', 0):.1f} SL/s | Ang: {metrics.get('Angle', 0):.0f}"
                draw_text_with_bg(annotated, detail, (x1, y1 - 10),
                                  scale=1, color=(0, 255, 255), thickness=2)

                debug_y = y2 + 25
                if metrics.get("Drop"):
                    draw_text_with_bg(annotated, "DROP CAPTURED!", (x1, debug_y),
                                      scale=0.6, color=(0, 165, 255), thickness=2)
                    debug_y += 25

                lying_sec = metrics.get("LyingSec", 0)
                if lying_sec > 0:
                    draw_text_with_bg(annotated, f"Lying: {lying_sec:.1f}s", (x1, debug_y),
                                      scale=0.6, color=(255, 255, 255), thickness=2)

        cv2.putText(annotated, f"FPS: {fps:.1f}", (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 255), 2)
        cv2.imshow(window_name, annotated)
        socket_stream.send_frame(annotated)

        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

    landmarker.close()
    cam_stream.release()
    socket_stream.stop()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
