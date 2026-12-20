# Thermal Motion Detection and Motion-Vector Tracking

> A dual-camera prototype built on the OpenMV N6 that detects movement with a FLIR Lepton 3.5 thermal camera, tracks the movement as motion vectors and records paired thermal and RGB video.

![Thermal frame with a tracked blob and a green motion-vector line](images/thermal-vector-playback.png)

*A frame from the playback tool: the yellow box is a detected thermal blob, the green line is its recent path, and the green label means the path was classified as linear movement.*

---

## Overview

The device watches a scene with a thermal camera and starts recording only when something warm moves through it. Thermal frames are compared with each other, the changed regions are tracked from frame to frame, and the movement of each region is expressed as a motion vector. Movement that follows an approximately straight path triggers a recording from both the thermal camera and the PAG7936 RGB camera.

A circular RAM prebuffer keeps the last five seconds of both cameras, so every recording also contains the moments before the trigger.

The focus of this project phase is the **motion detection and the motion vectors**. They are the groundwork for the planned next step: training a machine-learning model on the motion vectors of different animals, so that the device can tell which animal is moving in front of it. The model itself is not part of this version.

All software runs on the OpenMV N6 and is written in MicroPython. Recordings are stored locally on the microSD card.

---

## How it works

1. Both cameras continuously store copies of their frames in circular RAM buffers (25 frames, 5 frames per second, about 5 seconds).
2. Five times per second the newest thermal frame is compared with the previous one (see [Motion detection](#motion-detection)).
3. When at least one tracked region is both moving and moving along an approximately straight path, an event recording starts.
4. The buffered frames of both cameras are written first, followed by live frames.
5. Recording ends after 5 seconds without detected movement, or after 30 seconds at the latest.
6. Each event produces two MJPEG files with the same event number, for example `video_pag00042.mjpeg` and `video_lepton00042.mjpeg`, in `/sdcard/motion_capture`.

---

## Motion detection

The thermal image is a 160 × 120 grayscale frame in which the grayscale range is mapped to −10 … 40 °C. Detection runs on this frame, and the Lepton works purely as a motion sensor.

| Step | What happens |
|------|--------------|
| Frame differencing | The previous thermal frame is subtracted from the current one. Static objects cancel out and only pixels that changed since the previous check remain. |
| Blob detection | Connected groups of changed pixels become blobs. A difference threshold, a minimum pixel count and a minimum area remove noise, and nearby blobs are merged. |
| Tracking | The centre of each blob is linked to the nearest track from the previous check, provided it is within a maximum distance. A track keeps a short trail of recent positions. |
| Movement test | A track is *moving* when its two newest positions are at least a minimum distance apart. |
| Linearity test | The oldest and newest positions define a reference line. The track is *linear* when the intermediate positions stay close to that line. |
| Trigger | A recording starts when at least one track is both moving and linear. |

With the default difference threshold of 8, one grayscale level corresponds to roughly 0.2 °C, so a pixel must warm up by about 1.6 °C between two checks to count (8 × 50 °C / 255).

The Lepton periodically runs flat-field correction (FFC), an internal recalibration that changes the whole image. Motion detection is paused while FFC is active and for 5 seconds afterwards, and the previous frame and all tracks are then cleared so that detection restarts from a stable reference.

---

## Motion vectors

The system does not compute a dense vector field. The movement of each tracked region is described by the positions of its blob centre.

For two consecutive positions `(x1, y1)` and `(x2, y2)` of a track, the vector is

```text
dx = x2 - x1
dy = y2 - y1
d  = sqrt(dx² + dy²)        (displacement in pixels)
```

Coordinates are image coordinates: `x` grows to the right and `y` grows downwards. A track keeps up to six positions, so it holds the vectors of the last five checks. The displacement `d` between the two newest positions is compared with the minimum movement distance, and the line from the oldest to the newest position is used as the reference for the linearity test:

```text
deviation = largest perpendicular distance of an intermediate position from the line
linear    = deviation / length of the line  <=  curvature limit
```

The vectors are expressed in pixels of the thermal image. They describe the direction and the relative displacement of the movement within the image, not distances or speeds in the real world.

---

## IDE tools

Two scripts in `tools/` make the motion vectors visible and help tune the detection. Run them from the OpenMV IDE.

> **Before running either tool:** remove or rename `main.py` on the device and power-cycle it. Otherwise the IDE freezes or crashes because the firmware is already using the cameras.

### `tools/openmv_ide_playback.py` – playback of recorded clips

Replays pre-recorded thermal clips (OpenMV ImageIO `.bin` files) from `/sdcard/test_videos` and runs the same frame differencing, blob detection and tracking as the firmware. The thermal frame is drawn with the ironbow palette, and the detections are drawn on top:

| Overlay | Meaning |
|---------|---------|
| Yellow rectangle and white cross | Detected blob and its centre |
| Green line | Path of a moving track that passed the linearity test |
| Blue line | Path of a moving track that did not pass the linearity test |
| `LINEAR!` label | At least one track in the frame is moving and linear, i.e. the firmware would trigger |

The console prints one line per frame (`blobs`, `moving`, `linear`, and `<-- TRIGGER`) and a summary per clip (`triggered on X/Y frames`). At the top of the script you can set the clip folder (`VIDEO_DIR`), looping (`LOOP_VIDEOS`) and the playback speed (`PLAYBACK_DELAY_MS`: 200 is real time at 5 frames per second, 400 is slow motion, 0 is a fast scan).

### `tools/thermal_vector_tuning.py` – live tuning

Reads the live Lepton and blends the thermal image over the RGB preview. Detected blob centres and track paths are drawn in red, and the console prints the frame rate and the number of blobs, moving tracks and linear tracks. This tool detects warm blobs with an absolute grayscale threshold and its own default parameters, so it is meant for exploring the scene and the thresholds, while the playback tool follows the firmware's frame-differencing detector.

---

## Parameters

The firmware parameters are Python classes in `firmware/src/` and are changed in the source. They take effect when the device starts.

| Parameter | Default | File |
|-----------|---------|------|
| Motion check interval | 200 ms | `MotionConfig.py` |
| Difference threshold (grayscale) | 8 – 255 | `MotionConfig.py` |
| Minimum blob pixels / area | 3 / 3 | `MotionConfig.py` |
| Maximum matching distance | 40 px | `MotionConfig.py` |
| Minimum movement | 5 px | `MotionConfig.py` |
| Trail length (vectors per track) | 5 | `MotionConfig.py` |
| Curvature limit | 0.3 | `MotionConfig.py` |
| Thermal grayscale range | −10 … 40 °C | `MotionConfig.py` |
| No-motion timeout | 5 s | `MotionConfig.py` |
| Maximum recording time | 30 s | `CameraConfig.py` |
| Prebuffer | 5 s at 5 frames per second | `BufferConfig.py` |
| RGB resolution (idle / recording) | 640 × 400 / 1280 × 800 | `CameraConfig.py` |
| Thermal resolution | 160 × 120 | `CameraConfig.py` |

The detection thresholds and the tracking parameters affect each other: changing one changes how many blobs are found, whether they are tracked and whether their paths count as linear. Tune them together with the playback tool. The tools keep their own copy of the parameters at the top of each script, so copy your tuned values back to `MotionConfig.py`.

---

## Hardware

| Component | Description |
|-----------|-------------|
| OpenMV N6 | Embedded platform that runs the software |
| PAG7936 | 1 MP global-shutter RGB camera |
| FLIR Lepton 3.5 | Radiometric thermal camera, 160 × 120 pixels |
| microSD card | Storage for recordings and logs |

The PAG7936 and the Lepton 3.5 are used as a multispectral camera module on the N6. The software has been developed on OpenMV firmware 5.0.0.

---

## Software structure

The device runs four asynchronous tasks (MicroPython `asyncio`): the watchdog, the frame buffers of both cameras, the thermal motion monitor and the optional network upload. The event recording itself is a synchronous state machine (`PREPARE`, `PREBUFFER`, `RECORDING`, `FINALIZING`) so that it has exclusive control of the cameras.

| File | Responsibility |
|------|----------------|
| `firmware/main.py` | Entry point, starts the tasks |
| `firmware/src/CameraLepton.py` | Thermal camera: frame buffer, frame differencing, blob tracking, linearity test, FFC handling |
| `firmware/src/CameraPag.py` | RGB camera: frame buffer, scaling of buffered frames, recording mode |
| `firmware/src/CameraManager.py` | Motion monitoring task and the recording state machine |
| `firmware/src/MotionConfig.py` | Detection and tracking parameters |
| `firmware/src/CameraConfig.py`, `BufferConfig.py`, `StorageConfig.py` | Camera, buffer and storage settings |
| `firmware/src/FileManager.py`, `LogManager.py` | MJPEG files, storage quota and persistent logs |
| `firmware/src/Watchdog.py` | Hardware watchdog |
| `tools/` | OpenMV IDE tools for tuning and playback |

---

## Getting started

1. Install the [OpenMV IDE](https://openmv.io) and connect the N6. Insert a microSD card.
2. Copy `firmware/main.py` to the root of the device and the folder `firmware/src/` to `src/` on the device. The script `deploy.bat` copies `src` to drive `D:` on Windows. It expects the device to be mounted as `D:` and does not copy `main.py`, so copy that file yourself.
3. Copy `firmware/src/NetworkConfig.example.py` to `firmware/src/NetworkConfig.py`. The file is required by the code at startup and is excluded from version control.
4. Reset the device. It starts monitoring, and recordings appear in `/sdcard/motion_capture`.

The system works without a network. If no Wi-Fi is configured, startup continues after about ten seconds with the message `Wi-Fi not connected`. The clock is then not synchronised over NTP, so timestamps in the logs and files are not the local time.

---

## Optional cloud upload

The code also contains a Wi-Fi upload of the recordings to Amazon S3 and a matching AWS backend in `aws/`. This phase of the project did not use them: all recordings stay on the microSD card. To use the upload you need your own AWS setup and the values in `NetworkConfig.py`.

---

## Status and roadmap

| Feature | Status |
|---------|--------|
| Thermal frame differencing, blob tracking and motion vectors | Done |
| Linear-movement trigger for paired thermal and RGB recording | Done |
| Five-second RAM prebuffer for both cameras | Done |
| Flat-field-correction handling | Done |
| Vector visualisation in the OpenMV IDE tools | Done |
| Direction classification (angle, left/right, diagonal) | Planned |
| Speed estimate from timestamped positions | Planned |
| Vectors drawn into saved recordings | Planned |
| Machine-learning model for identifying animals from motion vectors | Planned |

Planned work in more detail:

- **Direction classification.** Compute the angle of a vector from `dx` and `dy`, with the vertical component inverted so that 0° points right and 90° points up. Classify a vector as horizontal when its angle is within a configurable tolerance of 0° or 180°, and accept a direction only when it stays consistent over several samples.
- **Speed.** Store a timestamp with each position and divide the displacement by the elapsed time.
- **Vectors in recordings.** Draw the path and an arrowhead on a copy of each frame before it is written. The thermal video is the simplest target, because the coordinates come from the thermal image. Drawing on the RGB video needs a mapping between the cameras, and an annotated copy keeps the original RGB footage available for image recognition.
- **Tracking.** Matching by nearest position can confuse objects that cross or appear close together.
- **Machine learning.** Store the vectors of recorded events as training data and train a model on the movement of different animals.

---

## Repository structure

```text
.
├── firmware/            OpenMV N6 MicroPython firmware
├── tools/               OpenMV IDE tools for vector tuning and playback
├── aws/                 Optional AWS backend for cloud upload (not used in this phase)
├── docs/                Development log and project documentation
├── images/              Images used in this README
├── add_devlog.py        Script for adding development log entries
├── deploy.bat           Windows deployment script
└── README.md
```

---

## About

Developed as an innovation project in autumn 2026.