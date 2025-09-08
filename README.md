# Kinect → OpenCV/CVZone → Unity 3D Hand Interaction (Starter Kit)

This starter kit streams **3D hand position** (X,Y,Z in meters) and a **pinch** value from Python to Unity via UDP. The Python side uses **OpenCV + CVZone (MediaPipe)** for hand detection and a **Kinect v2** depth frame to estimate Z. Unity receives the JSON and moves a kinematic hand proxy that can push objects and **grab** them when pinching.

## What you get
- `kinect_hand_stream.py` — Python script that reads Kinect v2 (via PyKinect2) or webcam (test mode), detects the hand, estimates Z, and sends JSON at ~60 FPS.
- `UdpHandReceiver.cs` — Unity C# script that listens on UDP and exposes the latest hand world pose + pinch.
- `HandInteractor.cs` — Unity C# script to drive a kinematic hand proxy and simple grab-by-pinch using a FixedJoint.

## Quick Start

### 1) Python side (Windows)
1. Install Kinect SDK 2.0 (for Kinect for Xbox One + PC adapter).
2. `pip install opencv-python mediapipe cvzone numpy pykinect2`
3. Plug in Kinect, then run:

```bash
python kinect_hand_stream.py --ip 127.0.0.1 --port 5052 --show --mirror
```

If PyKinect2 isn't set up yet, set `USE_WEBCAM_TEST = True` at the top to test with a normal webcam (only XY; Z is simulated).

### 2) Unity side (2021.3+ recommended)
1. Create an empty GameObject **Network** and add **UdpHandReceiver**.
2. Create a **Hand** GameObject (e.g., a Sphere with `Rigidbody` (isKinematic=true) + `SphereCollider` (isTrigger=true)).
3. Add **HandInteractor** to the Hand and assign the `UdpHandReceiver` in the inspector.
4. Add a few cubes with `Rigidbody` so you can push/grab them.
5. **Press Play**. Move your hand in front of the camera; pinch to grab.

### Axis & scale
- Camera space origin is the sensor; +Z points forward. We flip Y in the receiver so up is +Y in Unity.
- `worldScale` controls meters→Unity scale (1.0 means 1 Unity unit = 1 meter).

### Accuracy notes
- For best Z accuracy, replace the placeholder intrinsics in the Python script with your **calibrated** Kinect intrinsics and use the SDK's color↔depth coordinate mapping.
- We sample depth around the **index fingertip**; you can switch to palm center or average multiple landmarks for stability.

### Extending
- Send **all 21 landmarks** and reconstruct a full hand rig in Unity.
- Use XR Interaction Toolkit for richer grabbing/teleport, or manipulate UI via raycasts from the index tip.
- Add gesture recognition (open, closed, pointing) by thresholds on CVZone landmarks.

### Troubleshooting
- No UDP data in Unity? Check firewall and that IP/port match.
- Jittery Z? Increase median kernel size or apply more smoothing.
- Howling CPU? Lower `detectionCon` or send at 30 FPS.
