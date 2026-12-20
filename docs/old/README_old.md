# Smart Wildlife Monitoring System

A dual-camera wildlife-monitoring prototype built with the OpenMV N6. It uses thermal imaging to detect movement and records paired thermal and RGB video to a microSD card.

![IoT Wildlife Camera](/images/IoT-Project-Asyncio.png)

## Overview

The firmware runs in MicroPython on the OpenMV N6. The FLIR Lepton 3.5 provides thermal frames for motion detection, while the PAG7936 provides visible-light video. Both cameras continuously maintain five seconds of pre-event frames in circular RAM buffers. When the thermal detector identifies moving, approximately linear motion, the system saves the buffered frames and continues recording both cameras.

The current deployment stores recordings locally on the microSD card. AWS upload and wildlife-recognition components are present in the repository, but cloud processing is not currently used.

## Demo

Outdoor test footage demonstrates the PAG7936 RGB and FLIR Lepton thermal cameras operating in the OpenMV N6 system.

[Watch the outdoor test video on YouTube](https://www.youtube.com/watch?v=YeA9baXi2Uw)

## System Architecture

```text
PAG7936 RGB camera ──> RGB circular prebuffer ──┐
                                                ├──> Paired MJPEG recordings ──> microSD card
FLIR Lepton ──> Thermal prebuffer ─────────────┘                 │
        └──> Thermal motion detection ── event trigger ─────────┘
                                                                  │
                                         Optional cloud pipeline (not currently used)
                                                                  │
                                            API Gateway → S3 → Lambda → Rekognition
```

## Motion Detection

Thermal motion detection compares successive Lepton frames, groups changed pixels into blobs, and tracks blob centers between frames. A track must move a minimum distance and follow an approximately linear path to trigger recording. Flat-field correction (FFC) and its stabilization period are excluded from motion checks to reduce false triggers.

The current detector does not classify movement direction, such as left-to-right, and does not draw vectors into saved recordings. OpenMV IDE tools can visualize tracks and detection results in a preview; these diagnostic overlays are not part of the recorded files.

## Event Recording

Each event produces separate RGB and thermal MJPEG recordings with a shared event number. Each camera keeps a five-second pre-event buffer at five frames per second, or up to 25 frames. When an event starts, the buffered frames are written first, followed by live frames from both cameras.

The PAG7936 uses 640 × 400 frames for buffering and switches to 1280 × 800 for live recording. The Lepton records at 160 × 120. Recording ends after five seconds without detected movement or when the configured 30-second maximum duration is reached.

After capture, the firmware updates the MJPEG/AVI timing information and frame index. Files are stored in `/sdcard/motion_capture` on the microSD card.

## Storage, Logging, and Recovery

The firmware reserves 85% of microSD capacity for recordings and 10% for logs, leaving a 5% safety margin. Log files are limited to 256 KiB each; when the log quota is exceeded, the oldest non-current log is removed. Logs include timestamps, severity levels, and system events.

A hardware watchdog is configured with a 30-second timeout and is fed every five seconds during normal operation and recording. The firmware also records reset causes at startup.

## Cloud Components

Cloud processing is included in the repository but is not part of the current local-only operation. The firmware contains code for requesting presigned S3 upload URLs. The AWS backend includes API Gateway/Lambda upload handling and S3-triggered processing that extracts frames from the PAG7936 recording, checks configured targets with Amazon Rekognition, and stores matching frames in target-specific S3 locations.

## Hardware and Software

| Component | Role |
|---|---|
| OpenMV N6 | Embedded platform running the MicroPython firmware |
| PAG7936 | RGB image capture and recording |
| FLIR Lepton 3.5 | Thermal motion detection and recording |
| microSD card | Local storage for recordings and logs |

The embedded firmware uses MicroPython, OpenMV camera/image APIs, and `asyncio`. The cloud backend uses AWS Lambda, Amazon S3, API Gateway, and Amazon Rekognition.

## Current Status

| Capability | Status |
|---|---|
| Dual-camera capture and paired event recording | Implemented |
| Five-second RGB and thermal prebuffers | Implemented |
| Thermal blob tracking and approximately linear-motion trigger | Implemented; directional classification is not |
| FFC handling and hardware-watchdog recovery | Implemented |
| Local microSD recording and persistent logging | Current operating mode |
| Saved-video motion-vector overlays | Not implemented; IDE preview overlays are available |
| AWS upload and recognition pipeline | Source is present; not currently used |

## Repository Structure

```text
.
├── aws/                 AWS backend and upload-related code
├── docs/                Project documentation and development log
├── firmware/            OpenMV N6 MicroPython firmware
├── tools/               OpenMV IDE playback and tuning utilities
├── add_devlog.py        Development-log helper
├── deploy.bat           Firmware deployment helper
└── README.md
```

## Acknowledgements

This project was developed as part of Embedded Software Engineering studies at Metropolia University of Applied Sciences, exploring embedded systems, computer vision, thermal imaging, asynchronous programming, and cloud-connected IoT systems.
