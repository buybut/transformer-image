import os
import sys
import time
import ctypes
import cv2
import numpy as np

WIN_COLS = 180
WIN_ROWS = 75
FONT_HEIGHT = 8

RAMP_FULL = np.array(list(" .'`^\",:;Il!i><~+_-?][}{1)(|\\/tfjrxnuvczXYUJCLQ0OZmwqpdbkhao*MW&8%B@$"))

SHAPE_2X2 = np.array([
    " ", "'", "'", "^",
    ".", "|", "/", "P",
    ",", "\\", "|", "q",
    "_", "L", "J", "@"
])

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
VIDEO_EXTS = {".mp4", ".avi", ".mov", ".mkv", ".gif"}

class COORD(ctypes.Structure):
    _fields_ = [("X", ctypes.c_short), ("Y", ctypes.c_short)]

class CONSOLE_FONT_INFOEX(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_ulong),
        ("nFont", ctypes.c_ulong),
        ("dwFontSize", COORD),
        ("FontFamily", ctypes.c_uint),
        ("FontWeight", ctypes.c_uint),
        ("FaceName", ctypes.c_wchar * 32),
    ]

def setup_console(cols, rows, font_h):
    os.system("")
    if os.name == "nt":
        try:
            STD_OUTPUT_HANDLE = -11
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            h_out = kernel32.GetStdHandle(STD_OUTPUT_HANDLE)

            new_font = CONSOLE_FONT_INFOEX()
            new_font.cbSize = ctypes.sizeof(CONSOLE_FONT_INFOEX)
            new_font.dwFontSize.Y = font_h
            new_font.FontFamily = 54
            new_font.FontWeight = 400
            new_font.FaceName = "Consolas"
            kernel32.SetCurrentConsoleFontEx(h_out, False, ctypes.byref(new_font))
        except Exception:
            pass
        os.system(f"mode con: cols={cols} lines={rows}")

def build_frame_lines(frame, cols, rows):
    usable_rows = rows - 1
    h, w, _ = frame.shape
    aspect = (w / h) / 0.48
    out_w = cols
    out_h = int(out_w / aspect)
    if out_h > usable_rows:
        out_h = usable_rows
        out_w = int(out_h * aspect)

    out_w, out_h = max(1, out_w), max(1, out_h)
    sub_w, sub_h = out_w * 2, out_h * 2

    small_bgr = cv2.resize(frame, (sub_w, sub_h), interpolation=cv2.INTER_AREA)
    rgb_sub = cv2.cvtColor(small_bgr, cv2.COLOR_BGR2RGB).astype(np.float32)

    lum_sub = (0.299 * rgb_sub[:, :, 0] + 0.587 * rgb_sub[:, :, 1] + 0.114 * rgb_sub[:, :, 2]) / 256.0
    lum_sub = np.clip(lum_sub, 0.0, 0.999)

    blocks_lum = lum_sub.reshape(out_h, 2, out_w, 2).transpose(0, 2, 1, 3)
    mean_lum = blocks_lum.mean(axis=(2, 3))
    max_lum = blocks_lum.max(axis=(2, 3))
    min_lum = blocks_lum.min(axis=(2, 3))
    contrast = max_lum - min_lum

    thresh = (max_lum + min_lum) * 0.5
    tl = (blocks_lum[:, :, 0, 0] > thresh).astype(int)
    tr = (blocks_lum[:, :, 0, 1] > thresh).astype(int)
    bl = (blocks_lum[:, :, 1, 0] > thresh).astype(int)
    br = (blocks_lum[:, :, 1, 1] > thresh).astype(int)
    mask_idx = tl + tr * 2 + bl * 4 + br * 8

    idx_full = (np.power(mean_lum, 0.85) * len(RAMP_FULL)).astype(int)
    idx_full = np.clip(idx_full, 0, len(RAMP_FULL) - 1)
    glyph = RAMP_FULL[idx_full]

    edge_zone = (contrast > 0.06) & (max_lum > 0.06)
    glyph = np.where(edge_zone, SHAPE_2X2[mask_idx], glyph)
    glyph = np.where(mean_lum < 0.04, " ", glyph)

    rgb_out = rgb_sub.reshape(out_h, 2, out_w, 2, 3).mean(axis=(1, 3))
    fg = (np.clip(rgb_out, 0, 255).astype(np.uint8) // 8) * 8

    r_arr = fg[:, :, 0]
    g_arr = fg[:, :, 1]
    b_arr = fg[:, :, 2]

    pad_x = max(0, (cols - out_w) // 2) + 1
    start_y = max(0, (usable_rows - out_h) // 2) + 1

    rendered_rows = {}
    for y in range(out_h):
        row_g = glyph[y]
        rr = r_arr[y]
        gg = g_arr[y]
        bb = b_arr[y]

        parts = [f"\033[{start_y + y};{pad_x}H\033[48;2;0;0;0m"]
        prev_c = None
        buf = []

        for x in range(out_w):
            ch = row_g[x]
            if ch == " ":
                c = None
            else:
                c = (int(rr[x]), int(gg[x]), int(bb[x]))

            if c != prev_c:
                if buf:
                    parts.append("".join(buf))
                    buf = []
                if c is not None:
                    r_val, g_val, b_val = c
                    parts.append(f"\033[38;2;{r_val};{g_val};{b_val}m")
                prev_c = c
            buf.append(ch)

        if buf:
            parts.append("".join(buf))
        rendered_rows[start_y + y] = "".join(parts)

    return rendered_rows

def find_media_in_folder(folder):
    for name in os.listdir(folder):
        _, ext = os.path.splitext(name)
        if ext.lower() in IMAGE_EXTS or ext.lower() in VIDEO_EXTS:
            return os.path.join(folder, name)
    return None

def main():
    setup_console(WIN_COLS, WIN_ROWS, FONT_HEIGHT)
    time.sleep(0.1)

    folder = os.path.dirname(os.path.abspath(__file__))
    args = sys.argv[1:]
    file_path = args if args else find_media_in_folder(folder)

    if not file_path or not os.path.exists(file_path):
        print("В папке не найдено фото или видео!")
        input("Нажмите Enter для выхода...")
        return

    _, ext = os.path.splitext(file_path)

    if ext.lower() in IMAGE_EXTS:
        data = np.fromfile(file_path, dtype=np.uint8)
        frame = cv2.imdecode(data, cv2.IMREAD_COLOR)
        if frame is None:
            return
        sys.stdout.write("\033[?25l\033[48;2;0;0;0m\033[2J")
        try:
            rows_dict = build_frame_lines(frame, WIN_COLS, WIN_ROWS)
            sys.stdout.write("".join(rows_dict.values()) + "\033[0m")
            sys.stdout.flush()
            input()
        finally:
            sys.stdout.write("\033[?25h\033[0m\n")
    else:
        cap = cv2.VideoCapture(file_path)
        fps = cap.get(cv2.CAP_PROP_FPS) or 30
        frame_delay = 1.0 / fps

        sys.stdout.write("\033[?25l\033[48;2;0;0;0m\033[2J")
        prev_rows = {}
        try:
            while True:
                start_time = time.time()
                ret, frame = cap.read()
                if not ret:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    prev_rows = {}
                    continue

                rows_dict = build_frame_lines(frame, WIN_COLS, WIN_ROWS)
                diff_out = [
                    line for row_idx, line in rows_dict.items()
                    if prev_rows.get(row_idx) != line
                ]
                prev_rows = rows_dict

                if diff_out:
                    sys.stdout.write("".join(diff_out) + "\033[0m")
                    sys.stdout.flush()

                elapsed = time.time() - start_time
                if elapsed < frame_delay:
                    time.sleep(frame_delay - elapsed)
        except KeyboardInterrupt:
            pass
        finally:
            cap.release()
            sys.stdout.write("\033[?25h\033[0m\n")

if __name__ == "__main__":
    main()
