# This tool is intended to be run in the OpenMV IDE to test and tune thermal
# vector motion detection against pre-recorded .bin thermal videos stored on
# the SD card (instead of live Lepton camera frames).
#
# NOTE: When running this via the OpenMV IDE, remove or rename main.py on the
# device and power cycle it; otherwise the IDE will freeze or crash.

import os
import gc
import time
import csi
import image
import math

# Playback settings
VIDEO_DIR = "/sdcard/test_videos"  # Folder containing pre-recorded .bin thermal clips.
LOOP_VIDEOS = False                # Set True to loop continuously through all clips.
PLAYBACK_DELAY_MS = 200            # 200 ms = original 5 FPS (400 = slow-mo, 0 = fast scan).

# Tunable parameters (mirrors firmware/src/MotionConfig.py)
BLOB_THRESHOLD_LO = 10   # Min grayscale increase from previous frame (10 for -10..20°C clips, 8 for -10..40°C).
BLOB_THRESHOLD_HI = 255  # Upper bound of the frame-difference range (grayscale max).
MIN_BLOB_PIXELS = 3      # Minimum hot pixels for a valid target blob.
MIN_BLOB_AREA = 3        # Minimum bounding-box area for a valid target blob.

MIN_MOTION_PX = 5        # Min displacement (px) between two frames to count as moving.
MAX_MATCH_DISTANCE = 40  # Max px a blob may jump and still match the same track.
TRAIL_LENGTH = 5         # Keep motion vectors for the last N frames.
CURVATURE_LIMIT = 0.3    # Max (deviation / path length) ratio to count as "mostly linear".

# Use csi0 purely to provide an IDE-streamed frame buffer (required on OpenMV N6).
csi0 = csi.CSI()
csi0.reset(hard=True)
csi0.pixformat(csi.RGB565)
csi0.framesize(csi.QQVGA)
CW, CH = csi0.width(), csi0.height()
csi0.snapshot()

tracks = []


def dist(ax, ay, bx, by):
    dx = ax - bx
    dy = ay - by
    return math.sqrt(dx * dx + dy * dy)


def find_blobs(img):
    return img.find_blobs(
        [(BLOB_THRESHOLD_LO, BLOB_THRESHOLD_HI)],
        pixels_threshold=MIN_BLOB_PIXELS,
        area_threshold=MIN_BLOB_AREA,
        merge=True,
    )


def update_tracks(blobs):
    global tracks
    matched = set()
    new_tracks = []

    for tr in tracks:
        trail = tr.get("trail")
        if not trail:
            continue

        lastx, lasty = trail[0]
        best = None
        best_d = MAX_MATCH_DISTANCE

        for i, blob in enumerate(blobs):
            if i in matched:
                continue
            d = dist(lastx, lasty, blob.cx, blob.cy)
            if d <= best_d:
                best_d = d
                best = i

        if best is not None:
            matched.add(best)
            trail.insert(0, (blobs[best].cx, blobs[best].cy))
            del trail[TRAIL_LENGTH + 1:]
            new_tracks.append(tr)

    for i, blob in enumerate(blobs):
        if i not in matched:
            new_tracks.append({"trail": [(blob.cx, blob.cy)]})

    tracks = new_tracks


def is_moving(tr):
    if len(tr["trail"]) < 2:
        return False
    (x0, y0), (x1, y1) = tr["trail"][0], tr["trail"][1]
    return dist(x0, y0, x1, y1) >= MIN_MOTION_PX


def is_linear(tr):
    trail = tr["trail"]
    if len(trail) < 3:
        return False
    p0 = trail[-1]
    pn = trail[0]
    dx = pn[0] - p0[0]
    dy = pn[1] - p0[1]
    length = math.sqrt(dx * dx + dy * dy)
    if length == 0 or length < MIN_MOTION_PX:
        return False
    max_dev = 0.0
    for p in trail[1:-1]:
        num = abs(dy * (p[0] - p0[0]) - dx * (p[1] - p0[1]))
        dev = num / length
        if dev > max_dev:
            max_dev = dev
    return (max_dev / length) <= CURVATURE_LIMIT


videos = sorted(
    f for f in os.listdir(VIDEO_DIR)
    if f.endswith(".bin") and not f.startswith(".")
)

while True:
    for fname in videos:
        print("\n--- Playing {} ---".format(fname))
        tracks = []
        prev_img = None
        frame_num = 0
        trigger_frames = 0
        stream = image.ImageIO(VIDEO_DIR + "/" + fname, "r")

        while True:
            img = stream.read(copy_to_fb=False, loop=False, pause=False)
            if img is None:
                print("--- End of {}: triggered on {}/{} frames ---".format(
                    fname, trigger_frames, frame_num
                ))
                stream.close()
                gc.collect()
                break

            frame_num += 1
            # Store the first frame as the reference before running frame differencing.
            if prev_img is None:
                prev_img = img.copy()
                continue
            # Subtract the previous frame so only pixels that warmed up remain.
            diff = img.copy()
            diff.sub(prev_img)
            prev_img = img.copy()
            blobs = find_blobs(diff)
            update_tracks(blobs)

            moving_count = 0
            linear_count = 0

            # Grab the live IDE frame buffer and overwrite it completely with the recorded thermal frame
            disp = csi0.snapshot()
            sx = CW / img.width()
            sy = CH / img.height()
            disp.draw_image(img, 0, 0, x_scale=sx, y_scale=sy, color_palette=image.PALETTE_IRONBOW)

            for tr in tracks:
                if not is_moving(tr):
                    continue
                moving_count += 1
                linear = is_linear(tr)
                if linear:
                    linear_count += 1

                color = (0, 255, 0) if linear else (0, 128, 255)
                trail = tr["trail"]
                for i in range(len(trail) - 1):
                    ax, ay = int(trail[i][0] * sx), int(trail[i][1] * sy)
                    bx, by = int(trail[i + 1][0] * sx), int(trail[i + 1][1] * sy)
                    disp.draw_line((ax, ay, bx, by), color=color, thickness=2)

            for b in blobs:
                disp.draw_rectangle(
                    (int(b.x * sx), int(b.y * sy), int(b.w * sx), int(b.h * sy)),
                    color=(255, 255, 0)
                )
                disp.draw_cross((int(b.cx * sx), int(b.cy * sy)), color=(255, 255, 255))

            disp.draw_string((2, 2), "{} F:{}".format(fname.replace("video_lepton", "L").replace(".bin", ""), frame_num), color=(255, 255, 255))
            if linear_count > 0:
                trigger_frames += 1
                disp.draw_string((2, 14), "LINEAR!", color=(0, 255, 0))

            print("frame={:03d} blobs={} moving={} linear={}{}".format(
                frame_num, len(blobs), moving_count, linear_count,
                "  <-- TRIGGER" if linear_count > 0 else ""
            ))

            if PLAYBACK_DELAY_MS > 0:
                time.sleep_ms(PLAYBACK_DELAY_MS)

    if not LOOP_VIDEOS:
        break
