import json
import os
import re
import socket
import subprocess
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox

import syncedlyrics

try:
    from PIL import Image, ImageDraw, ImageFont, ImageTk, ImageOps
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FW_DIR = os.path.join(BASE_DIR, "firmware")
ARDUINO_CLI = os.path.join(BASE_DIR, "arduino-cli.exe")
UDP_PORT = 4210

DISPLAY_STYLES = [
    "spotify",
    "title_lyric",
    "lyric_only",
    "centered",
    "compact",
]

COLOR_THEMES = [
    "classic",
    "amber",
    "neon",
]

PREVIEW_SAMPLE_LINES = [
    "I want you to know",
    "that I'm never leavin'",
    "cause I'm mrs. snow",
    "till death we'll be freezin'",
    "yeah, u are my home <3",
    "so come on, let's go",
]

BOARDS = {
    "Wemos Lolin D32": {
        "fqbn": "esp32:esp32:esp32",
        "supports_wifi": True,
        "define": "TARGET_LOLIN_D32",
        "default_sda": 21,
        "default_scl": 22,
    },
    "ESP32-C3": {
        "fqbn": "esp32:esp32:esp32c3",
        "supports_wifi": True,
        "define": "TARGET_ESP32_C3",
        "default_sda": 5,
        "default_scl": 6,
    },
    "ESP32-C6": {
        "fqbn": "esp32:esp32:esp32c6",
        "supports_wifi": True,
        "define": "TARGET_ESP32_C6",
        "default_sda": 21,
        "default_scl": 22,
    },
    "Arduino Uno R3": {
        "fqbn": "arduino:avr:uno",
        "supports_wifi": False,
        "define": "TARGET_UNO_R3",
        "default_sda": 18,
        "default_scl": 19,
    },
}

DISPLAYS = {
    "0.96\" OLED (128x64)": {
        "kind": "OLED",
        "res_w": 128,
        "res_h": 64,
        "box_w": 384,
        "box_h": 192,
        "addr": "0x3C",
    },
    "0.42\" OLED (72x40)": {
        "kind": "OLED",
        "res_w": 72,
        "res_h": 40,
        "box_w": 288,
        "box_h": 160,
        "addr": "0x3C",
    },
    "1.3\" LCD (240x240)": {
        "kind": "LCD",
        "res_w": 240,
        "res_h": 240,
        "box_w": 240,
        "box_h": 240,
        "addr": "0x3C",
    },
}


def build_header(board_name: str, display_name: str, ssid: str, password: str, style: str, theme: str, mirror: int) -> str:
    b = BOARDS[board_name]
    d = DISPLAYS[display_name]
    wifi_flag = 1 if b["supports_wifi"] else 0

    lines = [
        "#pragma once",
        f"#define {b['define']}",
        f"#define HAS_WIFI {wifi_flag}",
    ]
    if b["supports_wifi"]:
        lines.extend([
            f'#define WIFI_SSID "{ssid}"',
            f'#define WIFI_PASS "{password}"',
            f"#define UDP_PORT {UDP_PORT}",
        ])
    lines.extend([
        f'#define DEFAULT_STYLE "{style}"',
        f'#define DEFAULT_THEME "{theme}"',
        f"#define DEFAULT_MIRROR {mirror}",
    ])

    if d["kind"] == "OLED":
        lines.extend([
            "#define USE_OLED 1",
            f"#define I2C_SDA {b['default_sda']}",
            f"#define I2C_SCL {b['default_scl']}",
            f"#define OLED_ADDR {d['addr']}",
            f"#define OLED_WIDTH {d['res_w']}",
            f"#define OLED_HEIGHT {d['res_h']}",
        ])
    else:
        lines.extend([
            "#define USE_OLED 0",
            "#define LCD_MOSI 23",
            "#define LCD_SCLK 18",
            "#define LCD_CS 5",
            "#define LCD_DC 16",
            "#define LCD_RST 17",
            "#define LCD_BL 4",
            f"#define LCD_WIDTH {d['res_w']}",
            f"#define LCD_HEIGHT {d['res_h']}",
        ])
    return "\n".join(lines) + "\n"


def sanitize_ascii(text: str) -> str:
    replacements = {
        "ä": "ae", "ö": "oe", "ü": "ue",
        "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"
    }
    for k, v in replacements.items():
        text = text.replace(k, v)
    return text.encode("ascii", "ignore").decode("ascii")


def parse_lrc(lrc_text: str):
    lines = []
    pattern = re.compile(r'\[(\d+):(\d+\.\d+)\](.*)')
    for line in lrc_text.splitlines():
        m = pattern.match(line)
        if m:
            sec = int(m.group(1)) * 60 + float(m.group(2))
            txt = m.group(3).strip()
            if txt:
                lines.append((sec, txt))
    return sorted(lines, key=lambda x: x[0])


def progressive_words(text: str, progress: float) -> str:
    words = text.split()
    if not words:
        return ""
    clamped = max(0.0, min(1.0, progress))
    count = max(1, int(clamped * len(words) + 0.999))
    return " ".join(words[:count])


def wrap_c_style(text: str, max_chars_per_line: int, max_lines: int):
    out = []
    length = len(text)
    idx = 0
    line_num = 0
    while idx < length and line_num < max_lines:
        while idx < length and text[idx] == " ":
            idx += 1
        if idx >= length:
            break
        end = idx + max_chars_per_line
        if end >= length:
            end = length
        else:
            last_space = text.rfind(" ", idx, end + 1)
            if last_space > idx:
                end = last_space
        out.append(text[idx:end])
        idx = end
        line_num += 1
    return out


def load_font(size: int):
    candidates = [
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
        "arial.ttf",
        "DejaVuSans.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    try:
        return ImageFont.truetype("arial.ttf", size)
    except Exception:
        return ImageFont.load_default()


def build_mewo_photoimage(scale: int = 3):
    if not HAS_PIL:
        return None
    grid = [
        "..#.......#..",
        ".###.....###.",
        ".###########.",
        ".##W#####W##.",
        ".###########.",
        ".#####P#####.",
        "..#########..",
        "...#######...",
    ]
    h = len(grid)
    w = len(grid[0])
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    px = img.load()
    for y, row in enumerate(grid):
        for x, ch in enumerate(row):
            if ch == "#":
                px[x, y] = (30, 41, 59, 255)
            elif ch == "W":
                px[x, y] = (255, 255, 255, 255)
            elif ch == "P":
                px[x, y] = (244, 114, 182, 255)
    resized = img.resize((w * scale, h * scale), Image.NEAREST)
    return ImageTk.PhotoImage(resized)


class LyricsApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Wemos Lolin D32 & Display Lyrics Flasher / Streamer")
        self.root.geometry("820x900")

        self.streaming = False
        self.stream_thread = None
        self.preview_index = 0
        self.preview_step_start = time.time()
        self.preview_line = PREVIEW_SAMPLE_LINES[0]
        self.preview_angle = 0
        self.mirror_h = False
        self.mirror_v = False
        self._tk_preview_img = None
        self._mewo_img = build_mewo_photoimage(scale=3)

        self._build_ui()
        self._on_board_or_display_change()
        self._animate_preview()

    def _build_ui(self):
        top_bar = ttk.Frame(self.root)
        top_bar.pack(fill="x", padx=12, pady=(8, 2))
        ttk.Label(top_bar, text="Board & Display Auswahl:", font=("Segoe UI", 10, "bold")).pack(side="left", anchor="w")

        if self._mewo_img is not None:
            mewo_lbl = tk.Label(top_bar, image=self._mewo_img, cursor="hand2")
            mewo_lbl.pack(side="right", padx=(6, 2))
            mewo_lbl.bind("<Button-1>", lambda _e: self.log("Mewo: Meow."))
        else:
            tk.Label(top_bar, text="(=^･ω･^=)", fg="#334155").pack(side="right")

        sel_frame = ttk.LabelFrame(self.root, text="1. Board & Display separat wählen")
        sel_frame.pack(fill="x", padx=12, pady=4)

        ttk.Label(sel_frame, text="Board:").grid(row=0, column=0, sticky="w", padx=8, pady=4)
        self.board_var = tk.StringVar(value="Wemos Lolin D32")
        board_cb = ttk.Combobox(sel_frame, textvariable=self.board_var, values=list(BOARDS.keys()), width=24, state="readonly")
        board_cb.grid(row=0, column=1, padx=6, pady=4, sticky="w")
        board_cb.bind("<<ComboboxSelected>>", lambda _e: self._on_board_or_display_change())

        ttk.Label(sel_frame, text="Display:").grid(row=0, column=2, sticky="w", padx=8, pady=4)
        self.display_var = tk.StringVar(value="0.96\" OLED (128x64)")
        display_cb = ttk.Combobox(sel_frame, textvariable=self.display_var, values=list(DISPLAYS.keys()), width=24, state="readonly")
        display_cb.grid(row=0, column=3, padx=6, pady=4, sticky="w")
        display_cb.bind("<<ComboboxSelected>>", lambda _e: self._on_board_or_display_change())

        self.auto_display_lbl = ttk.Label(sel_frame, text="", foreground="#2b6cb0")
        self.auto_display_lbl.grid(row=1, column=0, columnspan=4, sticky="w", padx=8, pady=(0, 6))

        frame_wifi = ttk.LabelFrame(self.root, text="Wi-Fi Credentials (ESP32 / Lolin D32)")
        frame_wifi.pack(fill="x", padx=12, pady=4)

        ttk.Label(frame_wifi, text="SSID:").grid(row=0, column=0, sticky="w", padx=8, pady=3)
        self.ssid_entry = ttk.Entry(frame_wifi, width=48)
        self.ssid_entry.grid(row=0, column=1, padx=8, pady=3)

        ttk.Label(frame_wifi, text="Password:").grid(row=1, column=0, sticky="w", padx=8, pady=3)
        self.pass_entry = ttk.Entry(frame_wifi, width=48, show="*")
        self.pass_entry.grid(row=1, column=1, padx=8, pady=3)

        frame_style = ttk.LabelFrame(self.root, text="Display Style, Theme & Live Preview")
        frame_style.pack(fill="x", padx=12, pady=4)

        ttk.Label(frame_style, text="Style:").grid(row=0, column=0, sticky="w", padx=8, pady=4)
        self.style_var = tk.StringVar(value="spotify")
        style_cb = ttk.Combobox(frame_style, textvariable=self.style_var, values=DISPLAY_STYLES, width=12, state="readonly")
        style_cb.grid(row=0, column=1, padx=4, pady=4, sticky="w")
        style_cb.bind("<<ComboboxSelected>>", lambda _e: self._on_style_or_theme_change())

        ttk.Label(frame_style, text="LCD Theme:").grid(row=0, column=2, sticky="w", padx=6, pady=4)
        self.theme_var = tk.StringVar(value="classic")
        theme_cb = ttk.Combobox(frame_style, textvariable=self.theme_var, values=COLOR_THEMES, width=10, state="readonly")
        theme_cb.grid(row=0, column=3, padx=4, pady=4, sticky="w")
        theme_cb.bind("<<ComboboxSelected>>", lambda _e: self._on_style_or_theme_change())

        ttk.Button(frame_style, text="Push Style Now", command=self.send_style_packet).grid(row=0, column=4, padx=6, pady=4)

        self.preview_canvas = tk.Canvas(
            frame_style,
            width=384,
            height=192,
            bg="#1e293b",
            highlightthickness=2,
            highlightbackground="#475569",
        )
        self.preview_canvas.grid(row=1, column=0, columnspan=5, padx=8, pady=(6, 4))

        ctrl_row = ttk.Frame(frame_style)
        ctrl_row.grid(row=2, column=0, columnspan=5, pady=(0, 4))

        ttk.Button(ctrl_row, text="Mirror H", command=self.toggle_mirror_h).pack(side="left", padx=4)
        ttk.Button(ctrl_row, text="Mirror V", command=self.toggle_mirror_v).pack(side="left", padx=4)
        ttk.Button(ctrl_row, text="Rotate 90°", command=self.rotate_preview).pack(side="left", padx=4)

        self.preview_caption_lbl = ttk.Label(
            frame_style,
            text="Preview: 0.96\" OLED (128x64) | spotify | H: OFF | V: OFF | Rot: 0°",
            foreground="#475569",
        )
        self.preview_caption_lbl.grid(row=3, column=0, columnspan=5, pady=(0, 6))

        frame_flash = ttk.Frame(self.root)
        frame_flash.pack(fill="x", padx=12, pady=4)

        ttk.Label(frame_flash, text="COM Port:").pack(side="left")
        self.com_entry = ttk.Entry(frame_flash, width=10)
        self.com_entry.insert(0, "COM7")
        self.com_entry.pack(side="left", padx=(6, 12))

        ttk.Button(frame_flash, text="Flash Board", command=self.start_flash).pack(side="right")

        frame_song = ttk.LabelFrame(self.root, text="Song & Wi-Fi UDP Stream")
        frame_song.pack(fill="x", padx=12, pady=4)

        ttk.Label(frame_song, text="Song (Artist - Title):").grid(row=0, column=0, sticky="w", padx=8, pady=3)
        self.song_entry = ttk.Entry(frame_song, width=44)
        self.song_entry.insert(0, "Sia - Snowman")
        self.song_entry.grid(row=0, column=1, padx=8, pady=3)
        self.song_entry.bind("<KeyRelease>", lambda _e: self.redraw_preview())

        ttk.Label(frame_song, text="Start Sec:").grid(row=1, column=0, sticky="w", padx=8, pady=3)
        self.start_sec_entry = ttk.Entry(frame_song, width=10)
        self.start_sec_entry.insert(0, "0")
        self.start_sec_entry.grid(row=1, column=1, sticky="w", padx=8, pady=3)

        frame_stream = ttk.Frame(self.root)
        frame_stream.pack(fill="x", padx=12, pady=4)

        ttk.Label(frame_stream, text="Target Host/IP:").pack(side="left")
        self.target_entry = ttk.Entry(frame_stream, width=28)
        self.target_entry.insert(0, "lyrics-display.local")
        self.target_entry.pack(side="left", padx=6)

        self.stream_btn = ttk.Button(frame_stream, text="Start Wi-Fi Lyrics Stream", command=self.toggle_stream)
        self.stream_btn.pack(side="right")

        ttk.Label(self.root, text="Log:").pack(anchor="w", padx=12, pady=(2, 2))
        self.log_box = tk.Text(self.root, height=6, state="disabled")
        self.log_box.pack(fill="both", expand=True, padx=12, pady=(0, 10))

    def toggle_mirror_h(self):
        self.mirror_h = not self.mirror_h
        self.redraw_preview()
        self.send_style_packet()

    def toggle_mirror_v(self):
        self.mirror_v = not self.mirror_v
        self.redraw_preview()
        self.send_style_packet()

    def rotate_preview(self):
        self.preview_angle = (self.preview_angle + 90) % 360
        self.redraw_preview()

    def _get_preview_colors(self):
        disp = DISPLAYS[self.display_var.get()]
        theme = self.theme_var.get()
        if disp["kind"] == "OLED":
            return "#ffffff", "#ffffff", "#64748b"
        if theme == "amber":
            return "#facc15", "#fb923c", "#713f12"
        if theme == "neon":
            return "#4ade80", "#e879f9", "#4a044e"
        return "#38bdf8", "#ffffff", "#475569"

    def _render_sharp_display(self, disp, style, title, line, title_col, lyric_col, line_col):
        bw, bh = disp["box_w"], disp["box_h"]
        rw = disp["res_w"]
        box = Image.new("RGB", (bw, bh), "#000000")
        draw = ImageDraw.Draw(box)

        is_small = rw == 72
        is_square = rw == 240

        font_big = load_font(18 if is_small else (30 if is_square else 34))
        font_med = load_font(13 if is_small else (20 if is_square else 22))
        font_small = load_font(11 if is_small else (15 if is_square else 16))

        pad_x = 12 if is_small else 18
        pad_y = 10 if is_small else 14

        max_chars_big = 10 if is_small else (12 if is_square else 10)
        max_chars_med = 14 if is_small else (20 if is_square else 21)
        step_big = 22 if is_small else (40 if is_square else 44)
        step_med = 18 if is_small else (26 if is_square else 28)

        if style == "spotify":
            lines = wrap_c_style(line, max_chars_big, 3)
            total_h = len(lines) * step_big
            y = pad_y + max(0, (bh - 2 * pad_y - total_h) // 2)
            for ln in lines:
                draw.text((bw // 2, y), ln, fill=lyric_col, font=font_big, anchor="mt")
                y += step_big
        elif style == "lyric_only":
            lines = wrap_c_style(line, max_chars_big, 3)
            total_h = len(lines) * step_big
            y = pad_y + max(0, (bh - 2 * pad_y - total_h) // 2)
            for ln in lines:
                draw.text((pad_x, y), ln, fill=lyric_col, font=font_big)
                y += step_big
        elif style == "centered":
            draw.text((bw // 2, pad_y + 12), title[:max_chars_med], fill=title_col, font=font_small, anchor="mm")
            lines = wrap_c_style(line, max_chars_med, 3)
            for idx, ln in enumerate(lines):
                draw.text((bw // 2, bh // 2 + idx * step_med), ln, fill=lyric_col, font=font_med, anchor="mm")
        elif style == "compact":
            draw.text((pad_x, pad_y), title[:max_chars_med], fill=title_col, font=font_small)
            for idx, ln in enumerate(wrap_c_style(line, max_chars_med, 3)):
                draw.text((pad_x, pad_y + step_med + idx * step_med), ln, fill=lyric_col, font=font_med)
        else:
            draw.text((pad_x, pad_y), title[:max_chars_med], fill=title_col, font=font_med)
            div_y = pad_y + step_med + 6
            draw.line([(pad_x, div_y), (bw - pad_x, div_y)], fill=line_col, width=2)
            for idx, ln in enumerate(wrap_c_style(line, max_chars_med, 3)):
                draw.text((pad_x, div_y + 10 + idx * step_med), ln, fill=lyric_col, font=font_med)

        if self.mirror_h:
            box = ImageOps.mirror(box)
        if self.mirror_v:
            box = ImageOps.flip(box)
        if self.preview_angle != 0:
            box = box.rotate(self.preview_angle, expand=True, resample=Image.BICUBIC)

        return box

    def redraw_preview(self, line_override: str = None):
        if line_override is not None:
            self.preview_line = line_override

        disp_name = self.display_var.get()
        disp = DISPLAYS[disp_name]
        style = self.style_var.get()
        title = sanitize_ascii(self.song_entry.get().strip() or "Sia - Snowman")
        line = sanitize_ascii(self.preview_line)
        title_col, lyric_col, line_col = self._get_preview_colors()

        h_txt = "ON" if self.mirror_h else "OFF"
        v_txt = "ON" if self.mirror_v else "OFF"
        self.preview_caption_lbl.config(
            text=f"Preview: {disp_name} | {style} | H: {h_txt} | V: {v_txt} | Rot: {self.preview_angle}°"
        )

        c = self.preview_canvas
        c.delete("all")

        if HAS_PIL:
            box = self._render_sharp_display(disp, style, title, line, title_col, lyric_col, line_col)
            cw = max(384, box.width + 24)
            ch = max(192, box.height + 24)
            c.config(width=cw, height=ch)

            frame_img = Image.new("RGB", (cw, ch), "#1e293b")
            px = (cw - box.width) // 2
            py = (ch - box.height) // 2
            frame_img.paste(box, (px, py))
            fdraw = ImageDraw.Draw(frame_img)
            fdraw.rectangle([px - 2, py - 2, px + box.width + 1, py + box.height + 1], outline="#94a3b8", width=2)

            self._tk_preview_img = ImageTk.PhotoImage(frame_img)
            c.create_image(cw // 2, ch // 2, image=self._tk_preview_img)
        else:
            cw, ch = 384, 192
            c.config(width=cw, height=ch)
            c.create_rectangle(64, 32, 320, 160, fill="#000000", outline="#94a3b8", width=2)
            c.create_text(cw // 2, ch // 2, text=line, fill=lyric_col, anchor="center", font=("Segoe UI", 16, "bold"))

    def _animate_preview(self):
        if not self.streaming:
            now = time.time()
            elapsed = now - self.preview_step_start
            duration = 2.6
            if elapsed >= duration:
                self.preview_step_start = now
                elapsed = 0.0
                self.preview_index = (self.preview_index + 1) % len(PREVIEW_SAMPLE_LINES)

            full_line = PREVIEW_SAMPLE_LINES[self.preview_index]
            if self.style_var.get() == "spotify":
                shown = progressive_words(full_line, elapsed / (duration * 0.75))
            else:
                shown = full_line
            self.redraw_preview(shown)

        self.root.after(180, self._animate_preview)

    def _on_style_or_theme_change(self):
        self.redraw_preview()
        self.send_style_packet()

    def log(self, msg: str):
        def _append():
            self.log_box.config(state="normal")
            self.log_box.insert("end", msg + "\n")
            self.log_box.see("end")
            self.log_box.config(state="disabled")
        self.root.after(0, _append)

    def _on_board_or_display_change(self):
        board_name = self.board_var.get()
        disp_name = self.display_var.get()
        b = BOARDS[board_name]
        d = DISPLAYS[disp_name]

        if d["kind"] == "OLED":
            bus_info = f"I2C SDA={b['default_sda']}, SCL={b['default_scl']}"
        else:
            bus_info = "SPI LCD"
        wifi_info = "Wi-Fi UDP aktiv" if b["supports_wifi"] else "Kein Wi-Fi (lokal)"
        self.auto_display_lbl.config(text=f"{board_name} + {disp_name} ({bus_info}) — {wifi_info}")

        state = "normal" if b["supports_wifi"] else "disabled"
        self.ssid_entry.config(state=state)
        self.pass_entry.config(state=state)
        self.stream_btn.config(state=state)
        self.redraw_preview()

    def _build_payload(self, title: str, line: str) -> bytes:
        mirror_flag = 1 if (self.mirror_v or self.mirror_h) else 0
        return json.dumps({
            "style": self.style_var.get(),
            "theme": self.theme_var.get(),
            "mirror": mirror_flag,
            "title": sanitize_ascii(title),
            "line": sanitize_ascii(line),
        }).encode("utf-8")

    def send_style_packet(self):
        if not BOARDS[self.board_var.get()]["supports_wifi"]:
            return
        host = self.target_entry.get().strip() or "lyrics-display.local"
        song = self.song_entry.get().strip()
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.sendto(self._build_payload(song, ""), (host, UDP_PORT))
            sock.close()
            self.log(f"Updated style='{self.style_var.get()}', H={int(self.mirror_h)}, V={int(self.mirror_v)}")
        except Exception as exc:
            self.log(f"Style send notice: {exc}")

    def start_flash(self):
        board_name = self.board_var.get()
        disp_name = self.display_var.get()
        b = BOARDS[board_name]
        ssid = self.ssid_entry.get().strip()
        password = self.pass_entry.get().strip()
        port = self.com_entry.get().strip()

        if not port:
            messagebox.showwarning("Missing Input", "Please enter a COM port.")
            return
        if b["supports_wifi"] and not ssid:
            messagebox.showwarning("Missing Input", "Please enter a Wi-Fi SSID for ESP32 boards.")
            return

        mirror_flag = 1 if (self.mirror_v or self.mirror_h) else 0
        threading.Thread(
            target=self._flash_worker,
            args=(
                board_name,
                disp_name,
                ssid,
                password,
                port,
                self.style_var.get(),
                self.theme_var.get(),
                mirror_flag,
            ),
            daemon=True,
        ).start()

    def _flash_worker(self, board_name, disp_name, ssid, password, port, style, theme, mirror):
        if not os.path.exists(ARDUINO_CLI):
            self.log("ERROR: arduino-cli.exe was not found in the project folder.")
            return

        b = BOARDS[board_name]
        os.makedirs(FW_DIR, exist_ok=True)
        header_path = os.path.join(FW_DIR, "board_config.h")

        with open(header_path, "w", encoding="utf-8") as f:
            f.write(build_header(board_name, disp_name, ssid, password, style, theme, mirror))

        fqbn = b["fqbn"]
        self.log(f"Compiling for {board_name} + {disp_name} ({fqbn})...")
        res1 = subprocess.run([ARDUINO_CLI, "compile", "--fqbn", fqbn, FW_DIR], capture_output=True, text=True)
        if res1.returncode != 0:
            self.log("Compile error:\n" + res1.stderr)
            return

        self.log(f"Flashing to {port}...")
        res2 = subprocess.run([ARDUINO_CLI, "upload", "-p", port, "--fqbn", fqbn, FW_DIR], capture_output=True, text=True)
        if res2.returncode != 0:
            self.log("Upload error:\n" + res2.stderr)
            return

        if b["supports_wifi"]:
            self.log("Flash succeeded! Board is now connecting to Wi-Fi.")
        else:
            self.log("Flash succeeded! Local mode running.")

    def toggle_stream(self):
        if not self.streaming:
            self.streaming = True
            self.stream_btn.config(text="Stop")
            self.stream_thread = threading.Thread(target=self._stream_loop, daemon=True)
            self.stream_thread.start()
        else:
            self.streaming = False
            self.stream_btn.config(text="Start Wi-Fi Lyrics Stream")
            self.log("Wi-Fi stream stopped.")

    def _stream_loop(self):
        host = self.target_entry.get().strip() or "lyrics-display.local"
        song_query = self.song_entry.get().strip()
        try:
            offset = float(self.start_sec_entry.get().strip() or "0")
        except ValueError:
            offset = 0.0

        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.log(f"Searching lyrics for: {song_query}...")
        lyrics = []
        try:
            lrc = syncedlyrics.search(song_query)
            lyrics = parse_lrc(lrc) if lrc else []
        except Exception as exc:
            self.log(f"syncedlyrics error: {exc}")

        if not lyrics:
            self.log("No synced lyrics found.")

        t0 = time.time() - offset
        last_sent = ""
        self.log(f"Sending UDP packets to {host}:{UDP_PORT}...")

        while self.streaming:
            try:
                pos = time.time() - t0
                active_idx = -1
                for i, (ts, _txt) in enumerate(lyrics):
                    if pos >= ts:
                        active_idx = i
                    else:
                        break

                if active_idx >= 0:
                    start_ts, full_line = lyrics[active_idx]
                    if self.style_var.get() == "spotify":
                        next_ts = lyrics[active_idx + 1][0] if active_idx + 1 < len(lyrics) else start_ts + 3.0
                        line_dur = max(0.6, min(4.5, next_ts - start_ts))
                        progress = (pos - start_ts) / (line_dur * 0.78)
                        shown = progressive_words(full_line, progress)
                    else:
                        shown = full_line

                    if shown and shown != last_sent:
                        last_sent = shown
                        payload = self._build_payload(song_query, shown)
                        sock.sendto(payload, (host, UDP_PORT))
                        self.root.after(0, lambda l=shown: self.redraw_preview(l))
                        self.log(f"[{pos:.1f}s] {shown}")
            except Exception as exc:
                self.log(f"Network notice: {exc}")

            time.sleep(0.14)

        sock.close()


if __name__ == "__main__":
    try:
        root = tk.Tk()
        app = LyricsApp(root)
        root.mainloop()
    except Exception as exc:
        try:
            messagebox.showerror("Startup Error", str(exc))
        except Exception:
            print("Startup Error:", exc)