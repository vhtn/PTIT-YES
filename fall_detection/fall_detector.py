import math
import time
import numpy as np
from collections import deque


class FallDetector:
    """Fall Detector dung truc tiep MediaPipe 33-landmark (khong can COCO 17-point).

    Nhan vao danh sach pose_landmarks tu MediaPipe va kich thuoc frame.
    Tra ve (is_fall, reasons, metrics).
    """

    LEFT_SHOULDER = 11
    RIGHT_SHOULDER = 12
    LEFT_HIP = 23
    RIGHT_HIP = 24
    LEFT_KNEE = 25
    RIGHT_KNEE = 26
    LEFT_ANKLE = 27
    RIGHT_ANKLE = 28

    def __init__(self, spine_angle_threshold=40, drop_velocity_threshold=0.8,
                 sitting_vel_threshold=0.5, lying_duration_threshold=1.0,
                 fall_window_threshold=3.0, visibility_threshold=0.5):
        self.spine_angle_threshold = spine_angle_threshold
        self.drop_velocity_threshold = drop_velocity_threshold
        self.sitting_vel_threshold = sitting_vel_threshold
        self.lying_duration_threshold = lying_duration_threshold
        self.fall_window_threshold = fall_window_threshold
        self.visibility_threshold = visibility_threshold

        self.history = {}
        self.last_drop_time = {}
        self.horizontal_start_time = {}
        self.confirmed_fall_time = {}

    def _midpoint(self, landmarks, idx_a, idx_b, fw, fh):
        la, lb = landmarks[idx_a], landmarks[idx_b]
        pts = []
        for lm in (la, lb):
            if lm.visibility >= self.visibility_threshold:
                pts.append(np.array([lm.x * fw, lm.y * fh]))
        return sum(pts) / len(pts) if pts else None

    def _angle_to_ground(self, vec):
        mag = np.linalg.norm(vec)
        if mag == 0:
            return None
        cosine = np.clip(np.dot(vec, np.array([1.0, 0.0])) / mag, -1.0, 1.0)
        return math.degrees(math.acos(cosine))

    def _angle_to_vertical(self, vec):
        mag = np.linalg.norm(vec)
        if mag == 0:
            return None
        cosine = np.clip(np.dot(vec, np.array([0.0, 1.0])) / mag, -1.0, 1.0)
        return math.degrees(math.acos(cosine))

    def _get_posture(self, landmarks, fw, fh):
        shoulder = self._midpoint(landmarks, self.LEFT_SHOULDER, self.RIGHT_SHOULDER, fw, fh)
        hip = self._midpoint(landmarks, self.LEFT_HIP, self.RIGHT_HIP, fw, fh)
        knee = self._midpoint(landmarks, self.LEFT_KNEE, self.RIGHT_KNEE, fw, fh)
        ankle = self._midpoint(landmarks, self.LEFT_ANKLE, self.RIGHT_ANKLE, fw, fh)

        alpha = spine_length = gamma = None
        rel_h_a_dist = 1.0

        if shoulder is not None and hip is not None:
            v_spine = shoulder - hip
            alpha = self._angle_to_ground(v_spine)
            spine_length = np.linalg.norm(v_spine)

        if hip is not None and knee is not None:
            gamma = self._angle_to_vertical(knee - hip)

        if hip is not None and ankle is not None and spine_length and spine_length > 0:
            rel_h_a_dist = np.linalg.norm(hip - ankle) / spine_length

        posture = 'Unknown'
        if alpha is not None:
            if alpha < self.spine_angle_threshold:
                posture = 'Lying'
            elif gamma is not None and gamma < 50 and rel_h_a_dist < 1.2:
                posture = 'Sitting'
            else:
                posture = 'Standing'

        shoulder_y = shoulder[1] if shoulder is not None else None
        return posture, alpha, spine_length, shoulder_y

    @staticmethod
    def get_bbox(landmarks, fw, fh, vis_thr=0.5):
        visible = [lm for lm in landmarks if lm.visibility >= vis_thr]
        if not visible:
            return None
        xs = [lm.x * fw for lm in visible]
        ys = [lm.y * fh for lm in visible]
        return [max(0, min(xs)), max(0, min(ys)),
                min(fw - 1, max(xs)), min(fh - 1, max(ys))]

    def process(self, landmarks, frame_width, frame_height, track_id=1):
        current_time = time.time()
        posture, alpha, spine_length, shoulder_y = self._get_posture(
            landmarks, frame_width, frame_height)

        drop_velocity = 0.0
        baseline_posture = 'Unknown'

        if shoulder_y is not None and spine_length is not None:
            if track_id not in self.history:
                self.history[track_id] = deque(maxlen=30)

            history = self.history[track_id]

            if len(history) >= 5:
                old_time, old_sy, old_sl, _ = history[-5]
                dt = current_time - old_time
                if dt > 0 and spine_length > 0:
                    drop_velocity = ((shoulder_y - old_sy) / spine_length) / dt
            elif len(history) > 1:
                old_time, old_sy, old_sl, _ = history[0]
                dt = current_time - old_time
                if dt > 0 and spine_length > 0:
                    drop_velocity = ((shoulder_y - old_sy) / spine_length) / dt

            if len(history) > 10:
                postures_in_history = [h[3] for h in history if h[3] != 'Unknown']
                if postures_in_history:
                    baseline_posture = max(set(postures_in_history), key=postures_in_history.count)

            history.append((current_time, shoulder_y, spine_length, posture))

            vel_thresh = self.drop_velocity_threshold
            if baseline_posture == 'Sitting':
                vel_thresh = self.sitting_vel_threshold

            has_drop = False
            if drop_velocity > vel_thresh:
                self.last_drop_time[track_id] = current_time

            time_since_drop = current_time - self.last_drop_time.get(track_id, 0)
            if time_since_drop < self.fall_window_threshold:
                has_drop = True
            else:
                self.last_drop_time.pop(track_id, None)

            if posture == 'Lying':
                if track_id not in self.horizontal_start_time:
                    self.horizontal_start_time[track_id] = current_time
            elif posture in ('Standing', 'Sitting'):
                self.horizontal_start_time.pop(track_id, None)

            is_fall = False
            reasons = []
            lying_duration = 0

            if track_id in self.horizontal_start_time:
                lying_duration = current_time - self.horizontal_start_time[track_id]
                if lying_duration > self.lying_duration_threshold and has_drop:
                    self.confirmed_fall_time[track_id] = current_time
                    reasons.append(f"Nga tu {baseline_posture}")

            if track_id in self.confirmed_fall_time:
                if (current_time - self.confirmed_fall_time[track_id] < 5.0
                        and posture not in ('Standing', 'Sitting')):
                    is_fall = True
                    self.confirmed_fall_time[track_id] = current_time
                else:
                    self.confirmed_fall_time.pop(track_id, None)

            metrics = {
                "Angle": alpha,
                "Vel": drop_velocity,
                "Posture": posture,
                "Base": baseline_posture,
                "Drop": has_drop,
                "LyingSec": lying_duration,
            }
            return is_fall, reasons, metrics
        else:
            is_fall = (posture == 'Lying')
            return is_fall, [], {"Posture": posture}