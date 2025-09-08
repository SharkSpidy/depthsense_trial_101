"""
kinect_hand_stream.py
---------------------
Streams 3D hand data (x,y,z in meters) + pinch/grab state from a Kinect v2 to Unity via UDP.

Requirements (Windows):
- Kinect for Windows v2 sensor + power/USB adapter
- Kinect SDK 2.0 installed (provides drivers)
- Python 3.8–3.11
- pip install: opencv-python mediapipe cvzone numpy pykinect2

If you don't have PyKinect2 working yet, set USE_WEBCAM_TEST = True to test with a normal webcam
(you'll still get XY; Z will be a fake value).

Usage:
python kinect_hand_stream.py --ip 127.0.0.1 --port 5052
"""

import argparse
import json
import socket
import struct
import time
from collections import deque

import cv2
import numpy as np

USE_WEBCAM_TEST = False  # Set True if Kinect isn't available yet

# Try to import PyKinect2 only if not using webcam test
kinect = None
if not USE_WEBCAM_TEST:
    try:
        from pykinect2 import PyKinectV2
        from pykinect2 import PyKinectRuntime
    except Exception as e:
        print("PyKinect2 not found. Set USE_WEBCAM_TEST=True to test with a webcam.")
        USE_WEBCAM_TEST = True

from cvzone.HandTrackingModule import HandDetector  # uses MediaPipe under the hood

def median_depth(depth_img, u, v, ksize=7):
    """Return median depth in meters around pixel (u,v)."""
    h, w = depth_img.shape
    u0 = max(0, u - ksize//2); u1 = min(w, u + ksize//2 + 1)
    v0 = max(0, v - ksize//2); v1 = min(h, v + ksize//2 + 1)
    patch = depth_img[v0:v1, u0:u1].astype(np.float32)
    nz = patch[patch > 0]
    if nz.size == 0:
        return np.nan
    # Kinect v2 depth is in millimeters
    return np.median(nz) / 1000.0

def depth_to_3d(u, v, z_m, intr):
    """Project pixel (u,v) with depth z to camera 3D (meters) using intrinsics."""
    if np.isnan(z_m):
        return np.array([np.nan, np.nan, np.nan], dtype=np.float32)
    fx, fy, cx, cy = intr  # focal lengths in pixels, principal point in pixels
    x = (u - cx) * z_m / fx
    y = (v - cy) * z_m / fy
    return np.array([x, y, z_m], dtype=np.float32)

def smooth(val, dq: deque, win=5):
    dq.append(val)
    if len(dq) > win:
        dq.popleft()
    arr = np.array(dq, dtype=np.float32)
    return np.nanmean(arr, axis=0)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ip", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=5052)
    ap.add_argument("--mirror", action="store_true", help="Mirror X for natural UX like a mirror.")
    ap.add_argument("--show", action="store_true", help="Show debug windows.")
    args = ap.parse_args()

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    addr = (args.ip, args.port)

    # Intrinsics for Kinect v2 depth/color are approx; ideally fetch from SDK.
    # Replace with your calibrated intrinsics if available.
    fx = 366.1; fy = 366.1; cx = 254.878; cy = 205.395  # conservative defaults for 512x424 depth
    depth_intr = (fx, fy, cx, cy)

    # Hand detector
    detector = HandDetector(detectionCon=0.7, maxHands=1)

    # Smoothers
    pos_smooth = deque(maxlen=8)
    pinch_smooth = deque(maxlen=8)

    if USE_WEBCAM_TEST:
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            raise RuntimeError("Cannot open webcam")
        depth_img = None
        print("[TEST MODE] Using webcam without real depth. Z will be simulated.")
    else:
        kinect = PyKinectRuntime.PyKinectRuntime(PyKinectV2.FrameSourceTypes_Color |
                                                 PyKinectV2.FrameSourceTypes_Depth)

    last_send = 0
    send_hz = 60.0

    while True:
        if USE_WEBCAM_TEST:
            ret, color = cap.read()
            if not ret:
                break
            color = cv2.flip(color, 1)
            depth_img = None
        else:
            if kinect.has_new_color_frame():
                frame = kinect.get_last_color_frame()
                color = frame.reshape((1080, 1920, 4)).astype(np.uint8)
                color = color[:, :, :3]  # drop alpha
                color = cv2.resize(color, (960, 540))
                color = cv2.flip(color, 1)  # UX mirror
                kinect._color_frame_data = None  # free buffer
            else:
                continue

            if kinect.has_new_depth_frame():
                dframe = kinect.get_last_depth_frame()
                depth_img = dframe.reshape((424, 512)).astype(np.uint16)
                kinect._depth_frame_data = None
            else:
                depth_img = None

        hands, img = detector.findHands(color, draw=True)
        hand_out = None

        if hands:
            h = hands[0]
            lmList = h["lmList"]  # 21 landmarks with (x,y) in image space
            bbox = h["bbox"]      # x,y,w,h
            center = h["center"]  # cx,cy
            fingers = detector.fingersUp(h)
            # Simple pinch detection between thumb tip (4) and index tip (8)
            pinch = int(np.linalg.norm(np.array(lmList[4][:2]) - np.array(lmList[8][:2])) < 40)

            # Choose a landmark to query depth: index fingertip (8) or wrist (0)
            u, v = int(lmList[8][0]), int(lmList[8][1])

            # Simulate Z in test mode, else fetch from depth by nearest scaling
            if USE_WEBCAM_TEST or depth_img is None:
                z_m = 0.6 + 0.4 * (1.0 - min(1.0, bbox[3] / 300.0))  # rough estimate 0.2–1.0 m
            else:
                # Need to map color coords (960x540) to depth (512x424).
                # We'll approximate by scaling; for accuracy, use SDK coordinate mapping.
                u_d = int(u / 960.0 * 512)
                v_d = int(v / 540.0 * 424)
                z_m = median_depth(depth_img, u_d, v_d, ksize=7)

            xyz = depth_to_3d(u, v, z_m, depth_intr)  # Note: intrinsics approximate here

            if args.mirror:
                xyz[0] *= -1.0

            xyz = smooth(xyz, pos_smooth, win=6)
            pinch_val = smooth(float(pinch), pinch_smooth, win=6)

            hand_out = {
                "t": time.time(),
                "landmark": 8,
                "xyz_m": [float(xyz[0]), float(xyz[1]), float(xyz[2])],
                "pinch": float(pinch_val),
                "img_w": int(color.shape[1]),
                "img_h": int(color.shape[0]),
            }

        # Throttle to ~send_hz
        now = time.time()
        if now - last_send >= 1.0 / send_hz:
            msg = {"hand": hand_out} if hand_out else {"hand": None}
            data = json.dumps(msg).encode("utf-8")
            sock.sendto(data, addr)
            last_send = now

        if args.show:
            if hand_out:
                x, y = int(h["center"][0]), int(h["center"][1])
                cv2.putText(img, f"Z~{hand_out['xyz_m'][2]:.2f}m pinch~{hand_out['pinch']:.2f}", (10, 30),
                            cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 255, 0), 2)
            cv2.imshow("Hand", img)
            if cv2.waitKey(1) & 0xFF == 27:
                break

    if not USE_WEBCAM_TEST:
        kinect.close()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    main()
