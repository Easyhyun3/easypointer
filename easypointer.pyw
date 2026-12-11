# -*- coding: utf-8 -*-
"""이지포인터 — 교육·발표용 마우스 포인터 도우미 (Windows · macOS, PySide6)

기능: 포인터 뒤 동그라미 / 클릭 표시 / 집중 조명 / 십자선 / 단축키 표시 /
      화면에 쓰기(펜·형광펜·도형·글자·칠판) / 포인터 색·크기·모양 바꾸기 / 쉬는 시간 타이머
실행: pythonw easypointer.pyw   (자가 점검: python easypointer.pyw --selftest <폴더>)
"""
import sys, os, json, math, time, ctypes, struct, atexit, tempfile, copy
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QPointF, QRectF, QPoint, QAbstractNativeEventFilter, Signal, QObject, QLockFile
from PySide6.QtGui import (QColor, QPainter, QPen, QPainterPath, QImage, QIcon, QPixmap, QFont,
                           QCursor, QGuiApplication, QRadialGradient, QPolygonF, QTransform,
                           QFontMetrics, QAction, QPalette)
from PySide6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox,
                               QCheckBox, QPushButton, QSlider, QLabel, QComboBox, QColorDialog,
                               QSystemTrayIcon, QMenu, QSpinBox, QLineEdit, QButtonGroup, QMessageBox)

APP_NAME = "이지포인터"
IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
NATIVE = "--safe" not in sys.argv          # 맥에서 창 띄우기 보정이 말썽이면 --safe 로 끈다
HK = "Control+Option" if IS_MAC else "Ctrl+Alt"
if IS_WIN:
    FONT = "Malgun Gothic"
    CFG_DIR = Path(os.environ.get("APPDATA", str(Path.home()))) / "EasyPointer"
elif IS_MAC:
    FONT = "Apple SD Gothic Neo"
    CFG_DIR = Path.home() / "Library" / "Application Support" / "EasyPointer"
else:
    FONT = "Noto Sans CJK KR"
    CFG_DIR = Path.home() / ".config" / "EasyPointer"
CFG_FILE = CFG_DIR / "settings.json"
CUR_DIR = Path(tempfile.gettempdir()) / "easypointer_cursors"

DEFAULTS = {
    "halo": {"on": True, "color": "#FFE000", "size": 90, "opacity": 45},
    "click": {"on": True, "left": "#FF3B6B", "right": "#2F80FF", "size": 60, "style": "ring"},
    "spot": {"on": False, "radius": 180, "dark": 65},
    "cross": {"on": False, "color": "#FF3B6B"},
    "keys": {"on": False, "all": False},
    "cursor": {"shape": "arrow", "color": "#FF69B4", "size": 48},
    "presets": [
        {"name": "핑크 크게", "shape": "arrow", "color": "#FF69B4", "size": 96},
        {"name": "빨강 레이저", "shape": "laser", "color": "#FF2D2D", "size": 64},
        {"name": "파랑 작게", "shape": "arrow", "color": "#2F80FF", "size": 28},
    ],
    "pen": {"tool": "pen", "color": "#FF3B30", "width": 6},
    "timer_min": 10,
}
SHAPES = [("arrow", "화살표"), ("laser", "레이저 점"), ("ring", "동그라미 링"), ("hand", "손가락"), ("cross", "십자"),
          ("panda", "판다"), ("cat", "고양이"), ("dog", "강아지"), ("jindo", "진돗개")]
ANIMALS = ("panda", "cat", "dog", "jindo")
TOOLS = [("pen", "펜"), ("hl", "형광펜"), ("line", "선"), ("arrow", "화살표"), ("rect", "네모"),
         ("ellipse", "동그라미"), ("text", "글자"), ("eraser", "지우개")]
PEN_COLORS = ["#FF3B30", "#FFD60A", "#34C759", "#2F80FF", "#FF69B4", "#FFFFFF", "#1C1C1E"]
RIPPLE_T = 0.55            # 클릭 표시가 남아 있는 시간(초). 발바닥 도장은 조금 더 길게 보인다

# ───────────────────────── 운영체제별 부분 ─────────────────────────
OCR_NORMAL, OCR_IBEAM, OCR_HAND = 32512, 32513, 32649
WM_HOTKEY = 0x0312
MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x1, 0x2, 0x4000


def native_setup(widget, level, accept_mouse=None):
    """맥 전용 창 보정(다른 운영체제에서는 아무 일도 하지 않음)."""


if IS_WIN:
    from ctypes import wintypes
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    user32.GetAsyncKeyState.restype = ctypes.c_short
    user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    user32.LoadImageW.restype = wintypes.HANDLE
    user32.SetSystemCursor.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    user32.SetSystemCursor.restype = wintypes.BOOL
    user32.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT]
    user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
    user32.RegisterHotKey.restype = wintypes.BOOL
    user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CreateMutexW.restype = wintypes.HANDLE

    def key_down(vk):
        return bool(user32.GetAsyncKeyState(vk) & 0x8000)

    def mouse_down(btn):
        return key_down(1 if btn == "L" else 2)

    def restore_cursor():
        """윈도우 설정에 저장된 포인터로 되돌린다(레지스트리는 건드리지 않음)."""
        user32.SystemParametersInfoW(0x0057, 0, None, 0)  # SPI_SETCURSORS

elif IS_MAC:
    _cg = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
    _cg.CGEventSourceButtonState.argtypes = [ctypes.c_int32, ctypes.c_uint32]
    _cg.CGEventSourceButtonState.restype = ctypes.c_bool
    _cg.CGEventSourceKeyState.argtypes = [ctypes.c_int32, ctypes.c_uint16]
    _cg.CGEventSourceKeyState.restype = ctypes.c_bool

    def key_down(code):
        return bool(_cg.CGEventSourceKeyState(0, code))

    def mouse_down(btn):
        return bool(_cg.CGEventSourceButtonState(0, 0 if btn == "L" else 1))

    def restore_cursor():
        pass  # 맥은 시스템 포인터를 바꾸지 않고 위에 덧그리기만 한다

    _objc = ctypes.CDLL("/usr/lib/libobjc.A.dylib")
    _objc.sel_registerName.restype = ctypes.c_void_p
    _objc.sel_registerName.argtypes = [ctypes.c_char_p]

    def _msg(obj, sel, *args, argtypes=(), restype=ctypes.c_void_p):
        fn = ctypes.cast(_objc.objc_msgSend, ctypes.CFUNCTYPE(restype, ctypes.c_void_p, ctypes.c_void_p, *argtypes))
        return fn(obj, _objc.sel_registerName(sel.encode()), *args)

    def native_setup(widget, level, accept_mouse=None):
        """모든 데스크톱·전체 화면 앱 위에 뜨게 하고, 앱이 뒤로 가도 숨지 않게 한다."""
        if not NATIVE:
            return
        try:
            win = _msg(ctypes.c_void_p(int(widget.winId())), "window")
            if not win:
                return
            win = ctypes.c_void_p(win)
            _msg(win, "setLevel:", level, argtypes=(ctypes.c_long,), restype=None)
            _msg(win, "setCollectionBehavior:", (1 << 0) | (1 << 4) | (1 << 8), argtypes=(ctypes.c_ulong,), restype=None)
            _msg(win, "setHidesOnDeactivate:", False, argtypes=(ctypes.c_bool,), restype=None)
            if accept_mouse is not None:
                _msg(win, "setIgnoresMouseEvents:", not accept_mouse, argtypes=(ctypes.c_bool,), restype=None)
        except Exception:
            pass

else:
    def key_down(code):
        return False

    def mouse_down(btn):
        return False

    def restore_cursor():
        pass


def win_cursor_scale():
    """윈도우 접근성 '포인터 크기'가 1보다 크면 프로그램이 넣은 포인터도 그만큼 확대돼 보인다(32가 기준)."""
    if not IS_WIN:
        return 1.0
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Cursors") as k:
            return max(1.0, winreg.QueryValueEx(k, "CursorBaseSize")[0] / 32.0)
    except Exception:
        return 1.0


def write_cur(frames, path):
    """frames = [(QImage, 기준점x, 기준점y), ...] 여러 크기를 한 .cur 파일에 담는다."""
    datas = []
    for img, _, _ in frames:
        img = img.convertToFormat(QImage.Format.Format_ARGB32)
        w, h = img.width(), img.height()
        raw = bytes(img.constBits())[: w * h * 4]
        xor = b"".join(reversed([raw[y * w * 4:(y + 1) * w * 4] for y in range(h)]))
        andmask = bytes(((w + 31) // 32) * 4 * h)
        datas.append(struct.pack("<IiiHHIIiiII", 40, w, h * 2, 1, 32, 0, len(xor) + len(andmask), 0, 0, 0, 0) + xor + andmask)
    off = 6 + 16 * len(frames)
    head = struct.pack("<HHH", 0, 2, len(frames))
    for (img, hx, hy), d in zip(frames, datas):
        w = img.width()
        head += struct.pack("<BBBBHHII", w if w < 256 else 0, w if w < 256 else 0, 0, 0, int(hx), int(hy), len(d), off)
        off += len(d)
    Path(path).write_bytes(head + b"".join(datas))


def outlined(p, path, color, s):
    p.setBrush(Qt.BrushStyle.NoBrush)
    white = max(s * 1.5, 1.0); dark = white + max(s * 1.1, 1.6)   # 작은 크기에서도 테두리가 보이게 최소 굵기를 둔다
    p.setPen(QPen(QColor(25, 25, 25, 235), dark, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.drawPath(path)
    p.setPen(QPen(QColor("white"), white, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.drawPath(path)
    p.fillPath(path, QColor(color))


def draw_animal(p, kind, color, u):
    """동물 얼굴 포인터. 왼쪽 위 뾰족한 꼭지가 실제로 가리키는 자리다."""
    ink = QColor(45, 36, 33)
    pen = QPen(ink, max(u * 0.028, 1.0)); pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin); pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    NOPEN = Qt.PenStyle.NoPen

    def ell(cx, cy, rx, ry, fill, line=True, rot=0):
        p.save(); p.translate(cx * u, cy * u); p.rotate(rot)
        p.setPen(pen if line else NOPEN); p.setBrush(QColor(fill)); p.drawEllipse(QPointF(0, 0), rx * u, ry * u); p.restore()

    def poly(pts, fill, line=True):
        p.setPen(pen if line else NOPEN); p.setBrush(QColor(fill))
        p.drawPolygon(QPolygonF([QPointF(x * u, y * u) for x, y in pts]))

    def eyes(y=0.60, dx=0.13, r=0.034):
        for sx in (-1, 1):
            ell(0.59 + sx * dx, y, r, r * 1.2, "#231C1A", False)
            ell(0.59 + sx * dx + 0.011, y - 0.014, r * 0.36, r * 0.36, "#FFFFFF", False)

    def mouth(y=0.71, w=0.055, tongue=False):
        if tongue:
            ell(0.59, y + 0.062, 0.036, 0.046, "#FF7B9C")
        p.setPen(pen); p.setBrush(Qt.BrushStyle.NoBrush)
        for sx in (-1, 0):
            p.drawArc(QRectF((0.59 + sx * w) * u, (y - 0.035) * u, w * u, 0.07 * u), 180 * 16, 180 * 16)

    def cheeks(y=0.71, dx=0.23):
        for sx in (-1, 1):
            ell(0.59 + sx * dx, y, 0.05, 0.032, QColor(255, 120, 150, 120), False)

    poly([(0.03, 0.03), (0.42, 0.15), (0.15, 0.42)], color)          # 가리키는 꼭지
    if kind == "panda":
        ell(0.35, 0.36, 0.125, 0.125, "#2B2624"); ell(0.83, 0.36, 0.125, 0.125, "#2B2624")
        ell(0.59, 0.61, 0.36, 0.33, "#FFFFFF")
        ell(0.455, 0.60, 0.082, 0.105, "#2B2624", False, 22); ell(0.725, 0.60, 0.082, 0.105, "#2B2624", False, -22)
        for sx in (-1, 1):
            ell(0.59 + sx * 0.128, 0.595, 0.034, 0.034, "#FFFFFF", False); ell(0.59 + sx * 0.122, 0.60, 0.018, 0.018, "#1A1514", False)
        ell(0.59, 0.70, 0.042, 0.028, "#2B2624", False); mouth(0.735); cheeks(0.75, 0.24)
    elif kind == "cat":
        fur = "#F9A94A"
        for sx in (-1, 1):
            poly([(0.59 + sx * 0.33, 0.52), (0.59 + sx * 0.30, 0.19), (0.59 + sx * 0.08, 0.36)], fur)
            poly([(0.59 + sx * 0.29, 0.44), (0.59 + sx * 0.275, 0.27), (0.59 + sx * 0.16, 0.37)], "#FFC9D3", False)
        ell(0.59, 0.62, 0.36, 0.31, fur)
        p.setPen(QPen(QColor("#D9822B"), max(u * 0.03, 1.0), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for dx in (-0.07, 0, 0.07):
            p.drawLine(QPointF((0.59 + dx) * u, 0.345 * u), QPointF((0.59 + dx) * u, (0.43 - abs(dx) * 0.4) * u))
        ell(0.59, 0.73, 0.16, 0.10, "#FFF3E0", False)
        eyes(0.60, 0.135); ell(0.59, 0.685, 0.028, 0.02, "#FF7B9C", False); mouth(0.72)
        p.setPen(QPen(ink, max(u * 0.016, 0.8), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for sx in (-1, 1):
            for dy in (-0.02, 0.035):
                p.drawLine(QPointF((0.59 + sx * 0.22) * u, 0.72 * u), QPointF((0.59 + sx * 0.39) * u, (0.72 + dy) * u))
    elif kind == "dog":
        ell(0.59, 0.61, 0.34, 0.32, "#EFCFA0")
        ell(0.285, 0.56, 0.10, 0.205, "#8E5C38", True, 14); ell(0.895, 0.56, 0.10, 0.205, "#8E5C38", True, -14)
        ell(0.70, 0.56, 0.085, 0.10, "#C98F58", False)                   # 눈가 얼룩
        ell(0.59, 0.735, 0.16, 0.115, "#FFF6E6", False)
        eyes(0.58, 0.115); mouth(0.725, 0.055, True); ell(0.59, 0.675, 0.048, 0.034, "#231C1A", False); cheeks(0.72, 0.25)
    else:  # jindo
        fur = "#F0B45E"
        for sx in (-1, 1):
            poly([(0.59 + sx * 0.31, 0.50), (0.59 + sx * 0.235, 0.15), (0.59 + sx * 0.06, 0.37)], fur)
            poly([(0.59 + sx * 0.265, 0.42), (0.59 + sx * 0.225, 0.25), (0.59 + sx * 0.13, 0.37)], "#FFE6C7", False)
        ell(0.59, 0.61, 0.34, 0.315, fur)
        ell(0.59, 0.745, 0.215, 0.15, "#FFFFFF", False); ell(0.43, 0.70, 0.11, 0.10, "#FFFFFF", False); ell(0.75, 0.70, 0.11, 0.10, "#FFFFFF", False)
        p.setPen(pen); p.setBrush(Qt.BrushStyle.NoBrush); p.drawEllipse(QPointF(0.59 * u, 0.61 * u), 0.34 * u, 0.315 * u)
        for sx in (-1, 1):
            ell(0.59 + sx * 0.12, 0.50, 0.03, 0.02, "#FFF3DC", False)       # 눈썹 점
        eyes(0.59, 0.12, 0.03); mouth(0.735, 0.055, True); ell(0.59, 0.685, 0.045, 0.032, "#231C1A", False)


def draw_paw(p, x, y, r, color, angle=0.0):
    """발바닥 도장(클릭 효과)."""
    p.save(); p.translate(x, y); p.rotate(angle)
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(color)
    p.drawEllipse(QPointF(0, 0.28 * r), 0.56 * r, 0.44 * r)
    for tx, ty, tr in ((-0.62, -0.20, 0.20), (-0.24, -0.60, 0.22), (0.24, -0.60, 0.22), (0.62, -0.20, 0.20)):
        p.drawEllipse(QPointF(tx * r, ty * r), tr * r, tr * r * 1.15)
    p.restore()


def draw_cursor(shape, color, size):
    """포인터 그림을 그려 (QImage, 기준점x, 기준점y)로 돌려준다."""
    size = max(8, min(256, int(size)))
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(0)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    col = QColor(color)
    c = size / 2
    hx = hy = c
    if shape == "arrow":
        s = size / 22.0
        pts = [(0, 0), (0, 16), (4, 12.4), (7, 19), (9.4, 17.9), (6.5, 11.6), (11.6, 11.6)]
        path = QPainterPath()
        path.addPolygon(QPolygonF([QPointF(1.5 * s + x * s, 1.5 * s + y * s) for x, y in pts]))
        path.closeSubpath()
        outlined(p, path, col, s)
        hx = hy = 1.5 * s
    elif shape == "hand":
        u = size
        path = QPainterPath()
        path.addRoundedRect(QRectF(0.34 * u, 0.05 * u, 0.15 * u, 0.55 * u), 0.075 * u, 0.075 * u)
        for x, y, w, h in [(0.49, 0.31, 0.13, 0.35), (0.62, 0.35, 0.12, 0.33), (0.74, 0.40, 0.11, 0.30)]:
            q = QPainterPath(); q.addRoundedRect(QRectF(x * u, y * u, w * u, h * u), w * u / 2, w * u / 2)
            path = path.united(q)
        q = QPainterPath(); q.addRoundedRect(QRectF(0.34 * u, 0.46 * u, 0.51 * u, 0.47 * u), 0.14 * u, 0.14 * u)
        path = path.united(q)
        q = QPainterPath(); q.addRoundedRect(QRectF(-0.065 * u, -0.17 * u, 0.13 * u, 0.34 * u), 0.065 * u, 0.065 * u)
        tr = QTransform(); tr.translate(0.26 * u, 0.63 * u); tr.rotate(-35)
        path = path.united(tr.map(q))
        outlined(p, path, col, u / 26.0)
        hx, hy = 0.415 * u, 0.05 * u
    elif shape == "ibeam":
        s = size / 22.0
        path = QPainterPath()
        w, top, bot = 1.3 * s, 0.14 * size, 0.86 * size
        path.addRect(QRectF(c - w / 2, top, w, bot - top))
        for y in (top, bot - w):
            path.addRect(QRectF(c - 3.2 * s, y, 6.4 * s, w))
        path = path.simplified()
        outlined(p, path, col, s * 0.8)
    elif shape == "laser":
        g = QRadialGradient(QPointF(c, c), c)
        a = QColor(col); a.setAlpha(150)
        b = QColor(col); b.setAlpha(0)
        g.setColorAt(0.0, a); g.setColorAt(0.45, a); g.setColorAt(1.0, b)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(g)
        p.drawEllipse(QPointF(c, c), c, c)
        p.setBrush(col); p.drawEllipse(QPointF(c, c), size * 0.20, size * 0.20)
        p.setBrush(QColor(255, 255, 255, 215)); p.drawEllipse(QPointF(c, c), size * 0.085, size * 0.085)
    elif shape == "ring":
        r = size * 0.36
        for pen in (QPen(QColor(25, 25, 25, 220), size * 0.15), QPen(QColor("white"), size * 0.125), QPen(col, size * 0.085)):
            p.setPen(pen); p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(c, c), r, r)
        p.setPen(QPen(QColor("white"), size * 0.02)); p.setBrush(col)
        p.drawEllipse(QPointF(c, c), size * 0.06, size * 0.06)
    elif shape in ANIMALS:
        draw_animal(p, shape, col, size)
        hx = hy = 0.03 * size
    else:  # cross
        s = size / 22.0
        path = QPainterPath()
        t, a = 1.6 * s, 0.42 * size
        path.addRect(QRectF(c - t / 2, c - a, t, 2 * a))
        path.addRect(QRectF(c - a, c - t / 2, 2 * a, t))
        outlined(p, path.simplified(), col, s * 0.8)
    p.end()
    return img, hx, hy


def apply_cursor(shape, color, size):
    """실행 중에만 유지되는 포인터 교체(끄거나 '원래대로'를 누르면 윈도우 설정값으로 복귀)."""
    restore_cursor()
    CUR_DIR.mkdir(parents=True, exist_ok=True)
    # 윈도우 접근성 '포인터 크기' 배율(f)만큼 시스템이 포인터를 키워 그린다. 작은 기준 크기(n)로 불러오되
    # 파일 안에 실제로 보일 크기(n×f)의 그림을 함께 넣어 두면, 시스템이 그 그림을 골라 써서 선명하게 나온다.
    f = win_cursor_scale()
    n = max(2, round(size / f)); shown = max(8, min(256, round(n * f)))
    ok = True
    for cid, shp in ((OCR_NORMAL, shape), (OCR_HAND, "hand"), (OCR_IBEAM, "ibeam")):
        frames = [draw_cursor(shp, color, px) for px in sorted({max(8, n), shown})]
        path = CUR_DIR / f"{shp}_{cid}.cur"
        write_cur(frames, path)
        h = user32.LoadImageW(None, str(path), 2, n, n, 0x10)
        ok = bool(h and user32.SetSystemCursor(h, cid)) and ok
    return ok


# ───────────────────────── 설정 ─────────────────────────
def load_cfg():
    cfg = copy.deepcopy(DEFAULTS)
    try:
        saved = json.loads(CFG_FILE.read_text(encoding="utf-8"))
        for k, v in saved.items():
            if k in cfg and isinstance(cfg[k], dict) and isinstance(v, dict):
                cfg[k].update(v)
            elif k in cfg:
                cfg[k] = v
    except Exception:
        pass
    return cfg


# ───────────────────────── 그리기 도구 ─────────────────────────
def paint_item(p, it):
    col = QColor(it["color"]); w = it["width"]; t = it["tool"]
    pts = it.get("pts", [])
    if t in ("pen", "hl"):
        if t == "hl":
            col.setAlpha(95); w = w * 4
        p.setPen(QPen(col, w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        if len(pts) == 1:
            p.drawPoint(QPointF(*pts[0]))
        elif pts:
            path = QPainterPath(QPointF(*pts[0]))
            for x, y in pts[1:]:
                path.lineTo(x, y)
            p.drawPath(path)
    elif t in ("line", "arrow", "rect", "ellipse") and len(pts) == 2:
        (x1, y1), (x2, y2) = pts
        pen = QPen(col, w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen); p.setBrush(Qt.BrushStyle.NoBrush)
        if t == "line":
            p.drawLine(QPointF(x1, y1), QPointF(x2, y2))
        elif t == "rect":
            p.drawRect(QRectF(QPointF(x1, y1), QPointF(x2, y2)).normalized())
        elif t == "ellipse":
            p.drawEllipse(QRectF(QPointF(x1, y1), QPointF(x2, y2)).normalized())
        else:
            ang = math.atan2(y2 - y1, x2 - x1); L = max(16.0, w * 3.6)
            p.drawLine(QPointF(x1, y1), QPointF(x2 - 0.7 * L * math.cos(ang), y2 - 0.7 * L * math.sin(ang)))
            head = QPolygonF([QPointF(x2, y2),
                              QPointF(x2 - L * math.cos(ang - 0.42), y2 - L * math.sin(ang - 0.42)),
                              QPointF(x2 - L * math.cos(ang + 0.42), y2 - L * math.sin(ang + 0.42))])
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(col); p.drawPolygon(head)
    elif t == "text" and pts:
        f = QFont(FONT); f.setPixelSize(it["size"]); f.setBold(True)
        p.setFont(f); p.setPen(col)
        p.drawText(QPointF(*pts[0]), it["text"])


def item_hit(it, x, y, r=14):
    pts = it.get("pts", [])
    if not pts:
        return False
    if it["tool"] in ("pen", "hl"):
        return any((px - x) ** 2 + (py - y) ** 2 <= (r + it["width"]) ** 2 for px, py in pts)
    if it["tool"] == "text":
        fm = QFontMetrics(QFont(FONT, 10)); wd = len(it["text"]) * it["size"] * 0.8
        return pts[0][0] - r <= x <= pts[0][0] + wd + r and pts[0][1] - it["size"] - r <= y <= pts[0][1] + r
    xs = [q[0] for q in pts]; ys = [q[1] for q in pts]
    return min(xs) - r <= x <= max(xs) + r and min(ys) - r <= y <= max(ys) + r


# ───────────────────────── 창: 포인터 따라다니기 ─────────────────────────
PASS_FLAGS = (Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool |
              Qt.WindowType.WindowTransparentForInput | Qt.WindowType.WindowDoesNotAcceptFocus |
              Qt.WindowType.NoDropShadowWindowHint)
INPUT_FLAGS = (Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool |
               Qt.WindowType.NoDropShadowWindowHint)


class Follow(QWidget):
    """포인터 뒤 동그라미 + 클릭 표시. 작은 창이 포인터를 따라다닌다(클릭은 그대로 통과)."""

    def __init__(self, ctl):
        super().__init__(None, PASS_FLAGS)
        self.ctl = ctl
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.R = 100
        self.resize_for_cfg()

    def resize_for_cfg(self):
        c = self.ctl.cfg
        self.R = int(max(c["halo"]["size"] / 2, c["click"]["size"], c["cursor"]["size"] if self.ctl.cursor_img else 0) + 14)
        self.resize(self.R * 2, self.R * 2)

    def paintEvent(self, e):
        ctl = self.ctl; c = ctl.cfg; R = self.R
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if c["halo"]["on"]:
            col = QColor(c["halo"]["color"]); col.setAlpha(int(255 * c["halo"]["opacity"] / 100))
            edge = QColor(c["halo"]["color"]); edge.setAlpha(min(255, col.alpha() + 70))
            p.setPen(QPen(edge, 2)); p.setBrush(col)
            r = c["halo"]["size"] / 2
            p.drawEllipse(QPointF(R, R), r, r)
        if ctl.cursor_img:
            img, hx, hy = ctl.cursor_img
            p.drawImage(QPointF(R - hx, R - hy), img)
        if ctl.drawing or not c["click"]["on"]:
            return
        now = time.perf_counter(); S = c["click"]["size"]
        for (gx, gy, t0, btn) in ctl.ripples:
            a = max(0.0, min(1.0, (now - t0) / RIPPLE_T)); ease = 1 - (1 - a) ** 3
            col = QColor(c["click"]["left" if btn == "L" else "right"])
            x = R + gx - ctl.pos.x(); y = R + gy - ctl.pos.y()
            if c["click"].get("style") == "paw":
                col.setAlpha(int(230 * (1 - a) ** 0.7))
                draw_paw(p, x, y, S * (0.42 + 0.14 * ease), col, ((int(t0 * 1000) % 50) - 25))
                continue
            fill = QColor(col); fill.setAlpha(int(70 * (1 - a)))
            col.setAlpha(int(235 * (1 - a)))
            p.setPen(QPen(col, 1.5 + 4 * (1 - a))); p.setBrush(fill)
            rr = 8 + (S - 8) * ease
            p.drawEllipse(QPointF(x, y), rr, rr)
        for btn, held in (("L", ctl.l), ("R", ctl.r)):
            if held:
                col = QColor(c["click"]["left" if btn == "L" else "right"]); col.setAlpha(210)
                p.setPen(QPen(col, 4)); p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(QPointF(R, R), 15, 15)


class Overlay(QWidget):
    """화면 전체를 덮는 투명 창(클릭 통과). 그림·집중 조명·십자선·단축키·타이머를 그린다."""

    def __init__(self, ctl, screen):
        super().__init__(None, PASS_FLAGS)
        self.ctl = ctl; self.scr = screen
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setGeometry(screen.geometry())

    def paintEvent(self, e):
        ctl = self.ctl; c = ctl.cfg; g = self.scr.geometry()
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(-g.x(), -g.y())
        if ctl.board:
            p.fillRect(g, QColor("#FFFFFF") if ctl.board == "white" else QColor("#12161C"))
        for it in ctl.items:
            paint_item(p, it)
        if ctl.cur_item:
            paint_item(p, ctl.cur_item)
        pos = QPointF(ctl.pos)
        if c["spot"]["on"]:
            path = QPainterPath(); path.addRect(QRectF(g))
            r = c["spot"]["radius"]; path.addEllipse(pos, r, r)
            p.fillPath(path, QColor(0, 0, 0, int(255 * c["spot"]["dark"] / 100)))
        if c["cross"]["on"] and g.contains(ctl.pos):
            col = QColor(c["cross"]["color"]); col.setAlpha(200)
            p.setPen(QPen(col, 2))
            p.drawLine(QPointF(g.left(), pos.y()), QPointF(g.right(), pos.y()))
            p.drawLine(QPointF(pos.x(), g.top()), QPointF(pos.x(), g.bottom()))
        if ctl.keys_text and g.contains(ctl.pos):
            self.pill(p, ctl.keys_text, g.center().x(), g.bottom() - 150, 34, center=True)
        if ctl.timer_text and self.scr == QGuiApplication.primaryScreen():
            self.pill(p, ctl.timer_text, g.right() - 40, g.top() + 40, 40, right=True,
                      bg=QColor(255, 59, 107, 235) if ctl.timer_alert else QColor(20, 20, 24, 215))

    @staticmethod
    def pill(p, text, x, y, px, center=False, right=False, bg=QColor(20, 20, 24, 215)):
        f = QFont(FONT); f.setPixelSize(px); f.setBold(True); p.setFont(f)
        fm = QFontMetrics(f); w = fm.horizontalAdvance(text) + px * 1.4; h = px * 1.9
        left = x - w / 2 if center else (x - w if right else x)
        rect = QRectF(left, y, w, h)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(bg); p.drawRoundedRect(rect, h / 2.6, h / 2.6)
        p.setPen(QColor("white")); p.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)


class Catcher(QWidget):
    """쓰기 모드에서 마우스·키보드를 받는 창(거의 투명)."""

    def __init__(self, ctl, screen):
        super().__init__(None, INPUT_FLAGS)
        self.ctl = ctl; self.scr = screen
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.setGeometry(screen.geometry())
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.edit = None

    def paintEvent(self, e):
        QPainter(self).fillRect(self.rect(), QColor(0, 0, 0, 12 if IS_MAC else 1))

    def gp(self, e):
        q = e.globalPosition(); return (q.x(), q.y())

    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            if e.button() == Qt.MouseButton.RightButton:
                self.ctl.stop_draw()
            return
        self.commit_text()
        if self.ctl.cfg["pen"]["tool"] == "text":
            self.start_text(e.position().toPoint(), self.gp(e))
        else:
            self.ctl.draw_press(*self.gp(e))

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.MouseButton.LeftButton:
            self.ctl.draw_move(*self.gp(e))

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.ctl.draw_release()

    def keyPressEvent(self, e):
        k = e.key(); ctrl = bool(e.modifiers() & Qt.KeyboardModifier.ControlModifier)
        if k == Qt.Key.Key_Escape:
            self.ctl.stop_draw()
        elif ctrl and k == Qt.Key.Key_Z:
            self.ctl.undo()
        elif k == Qt.Key.Key_Delete:
            self.ctl.clear_items()

    def start_text(self, local, glob):
        pen = self.ctl.cfg["pen"]; px = 18 + pen["width"] * 3
        ed = QLineEdit(self)
        ed.setStyleSheet(f"QLineEdit{{background:rgba(128,128,128,60);border:1px dashed {pen['color']};"
                         f"color:{pen['color']};font-family:'{FONT}';font-size:{px}px;font-weight:bold;padding:2px 6px;}}")
        ed.setMinimumWidth(420)
        ed.adjustSize()
        ed.move(local.x(), local.y() - ed.height() // 2)
        ed.show(); ed.setFocus()
        ed._glob = glob; ed._px = px
        ed.returnPressed.connect(self.commit_text)
        self.edit = ed

    def commit_text(self):
        ed, self.edit = self.edit, None
        if ed is None:
            return
        txt = ed.text().strip()
        if txt:
            pen = self.ctl.cfg["pen"]
            self.ctl.items.append({"tool": "text", "color": pen["color"], "width": pen["width"], "size": ed._px,
                                   "text": txt, "pts": [(ed._glob[0] + 8, ed._glob[1] + ed._px * 0.36)]})
            self.ctl.ov_dirty = True
        ed.hide(); ed.deleteLater()
        self.setFocus()


class Toolbar(QWidget):
    def __init__(self, ctl):
        super().__init__(None, INPUT_FLAGS)
        self.ctl = ctl
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        box = QWidget(self); box.setObjectName("box")
        self.setStyleSheet(
            f"#box{{background:rgba(28,28,32,235);border-radius:12px;}}"
            f"QPushButton{{color:white;background:transparent;border:1px solid transparent;border-radius:7px;"
            f"padding:6px 9px;font-family:'{FONT}';font-size:13px;}}"
            "QPushButton:hover{background:rgba(255,255,255,40);}"
            "QPushButton:checked{background:#FF4F8B;}"
            "QLabel{color:#bbb;font-size:12px;}")
        lay = QHBoxLayout(box); lay.setContentsMargins(10, 8, 10, 8); lay.setSpacing(3)
        self.grp = QButtonGroup(self); self.tool_btn = {}
        for key, name in TOOLS:
            b = QPushButton(name); b.setCheckable(True); self.grp.addButton(b); lay.addWidget(b)
            b.clicked.connect(lambda _, k=key: ctl.set("pen", "tool", k)); self.tool_btn[key] = b
        lay.addSpacing(8)
        self.col_btn = {}
        for col in PEN_COLORS:
            b = QPushButton(); b.setFixedSize(24, 24); self.col_btn[col] = b
            b.clicked.connect(lambda _, k=col: (ctl.set("pen", "color", k), self.sync()))
            lay.addWidget(b)
        lay.addSpacing(8); lay.addWidget(QLabel("굵기"))
        self.w = QSlider(Qt.Orientation.Horizontal); self.w.setRange(2, 30); self.w.setFixedWidth(90)
        self.w.valueChanged.connect(lambda v: ctl.set("pen", "width", v)); lay.addWidget(self.w)
        lay.addSpacing(8)
        self.bw = QPushButton("흰 칠판"); self.bk = QPushButton("검은 칠판")
        for b, k in ((self.bw, "white"), (self.bk, "black")):
            b.setCheckable(True); b.clicked.connect(lambda _, k=k: ctl.toggle_board(k)); lay.addWidget(b)
        for name, fn in (("되돌리기", ctl.undo), ("모두 지우기", ctl.clear_items), ("닫기 (Esc)", ctl.stop_draw)):
            b = QPushButton(name); b.clicked.connect(fn); lay.addWidget(b)
        out = QVBoxLayout(self); out.setContentsMargins(0, 0, 0, 0); out.addWidget(box)
        self.sync()

    def sync(self):
        pen = self.ctl.cfg["pen"]
        self.tool_btn.get(pen["tool"], self.tool_btn["pen"]).setChecked(True)
        for col, b in self.col_btn.items():
            sel = col.lower() == pen["color"].lower()
            b.setStyleSheet(f"background:{col};border:{'3px solid #FF4F8B' if sel else '1px solid #888'};border-radius:12px;")
        self.w.blockSignals(True); self.w.setValue(pen["width"]); self.w.blockSignals(False)
        self.bw.setChecked(self.ctl.board == "white"); self.bk.setChecked(self.ctl.board == "black")


# ───────────────────────── 단축키 ─────────────────────────
MAC_CODE = {"A": 0, "S": 1, "D": 2, "F": 3, "H": 4, "G": 5, "Z": 6, "X": 7, "C": 8, "V": 9, "B": 11, "Q": 12, "W": 13,
            "E": 14, "R": 15, "Y": 16, "T": 17, "1": 18, "2": 19, "3": 20, "4": 21, "6": 22, "5": 23, "=": 24, "9": 25,
            "7": 26, "-": 27, "8": 28, "0": 29, "]": 30, "O": 31, "U": 32, "[": 33, "I": 34, "P": 35, "Enter": 36,
            "L": 37, "J": 38, "'": 39, "K": 40, ";": 41, "\\": 42, ",": 43, "/": 44, "N": 45, "M": 46, ".": 47,
            "Tab": 48, "Space": 49, "`": 50, "Delete": 51, "Esc": 53, "F5": 96, "F6": 97, "F7": 98, "F3": 99,
            "F8": 100, "F9": 101, "F11": 103, "F10": 109, "F12": 111, "Home": 115, "PgUp": 116, "Del": 117,
            "F4": 118, "End": 119, "F2": 120, "PgDn": 121, "F1": 122, "←": 123, "→": 124, "↓": 125, "↑": 126}
HOTKEYS = [(i, (MAC_CODE[l] if IS_MAC else ord(l)), l, n) for i, l, n in [  # (id, 키, 표시, 동작 이름)
    (1, "H", "halo"), (2, "C", "click"), (3, "S", "spot"), (4, "X", "cross"), (5, "K", "keys"), (6, "D", "draw"),
    (7, "E", "clear"), (8, "T", "timer"), (9, "P", "panel"),
    (11, "1", "preset0"), (12, "2", "preset1"), (13, "3", "preset2"), (10, "0", "restore")]]
if IS_MAC:
    VK_NAMES = {code: name for name, code in MAC_CODE.items()}
    MOD_KEYS = [((59, 62), "Ctrl"), ((58, 61), "Option"), ((56, 60), "Shift"), ((55, 54), "Cmd")]
    STRONG = {"Ctrl", "Option", "Cmd"}
    SOLO_KEYS = {MAC_CODE[f"F{i}"] for i in range(1, 13)} | {53, 48, 36}
else:
    VK_NAMES = {0x08: "Backspace", 0x09: "Tab", 0x0D: "Enter", 0x1B: "Esc", 0x20: "Space", 0x21: "PgUp", 0x22: "PgDn",
                0x23: "End", 0x24: "Home", 0x25: "←", 0x26: "↑", 0x27: "→", 0x28: "↓", 0x2C: "PrtSc", 0x2D: "Ins",
                0x2E: "Del", 0xBA: ";", 0xBB: "=", 0xBC: ",", 0xBD: "-", 0xBE: ".", 0xBF: "/", 0xC0: "`", 0xDB: "[",
                0xDC: "\\", 0xDD: "]", 0xDE: "'"}
    VK_NAMES.update({0x30 + i: str(i) for i in range(10)})
    VK_NAMES.update({0x41 + i: chr(0x41 + i) for i in range(26)})
    VK_NAMES.update({0x70 + i: f"F{i + 1}" for i in range(12)})
    MOD_KEYS = [((0x11,), "Ctrl"), ((0x12,), "Alt"), ((0x10,), "Shift"), ((0x5B, 0x5C), "Win")]
    STRONG = {"Ctrl", "Alt", "Win"}
    SOLO_KEYS = set(range(0x70, 0x7C)) | {0x1B, 0x09, 0x0D, 0x2C}


class HotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, cb):
        super().__init__(); self.cb = cb

    def nativeEventFilter(self, etype, message):
        if bytes(etype) == b"windows_generic_MSG":
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY:
                self.cb(int(msg.wParam))
                return True, 0
        return False, 0


# ───────────────────────── 컨트롤러 ─────────────────────────
class Controller(QObject):
    changed = Signal()

    def __init__(self, app):
        super().__init__()
        self.app = app; self.cfg = load_cfg()
        self.pos = QCursor.pos(); self.l = self.r = False
        self.ripples = []; self.items = []; self.cur_item = None
        self.drawing = False; self.board = None
        self.keys_text = ""; self.keys_until = 0; self.key_prev = {}
        self.timer_end = None; self.timer_text = ""; self.timer_alert = False; self.timer_done_until = 0
        self.cursor_on = False; self.cursor_img = None; self.hot_prev = {}; self.ov_dirty = True; self.last_ov = 0; self._was_anim = False
        self.failed_hotkeys = []
        self.follow = Follow(self); self.follow.show(); native_setup(self.follow, 101)
        self.overlays = []; self.catchers = []
        self.toolbar = Toolbar(self)
        self.build_screens()
        app.screenAdded.connect(lambda s: self.build_screens()); app.screenRemoved.connect(lambda s: self.build_screens())
        self.save_timer = QTimer(self); self.save_timer.setSingleShot(True); self.save_timer.timeout.connect(self.save)
        if IS_WIN:
            self.filter = HotkeyFilter(self.on_hotkey); app.installNativeEventFilter(self.filter)
            for hid, vk, label, _ in HOTKEYS:
                if not user32.RegisterHotKey(None, hid, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, vk):
                    self.failed_hotkeys.append(label)
        self.t = QTimer(self); self.t.setTimerType(Qt.TimerType.PreciseTimer); self.t.timeout.connect(self.tick); self.t.start(16)
        self.top = QTimer(self); self.top.timeout.connect(self.keep_top); self.top.start(2000)
        restore_cursor()  # 지난번에 비정상 종료로 바뀐 포인터가 남아 있으면 되돌린다
        atexit.register(restore_cursor)

    # ── 창 구성
    def build_screens(self):
        for w in self.overlays + self.catchers:
            w.hide(); w.deleteLater()
        self.overlays = [Overlay(self, s) for s in QGuiApplication.screens()]
        self.catchers = [Catcher(self, s) for s in QGuiApplication.screens()]
        for o in self.overlays:
            o.show(); native_setup(o, 101)
        if self.drawing:
            self.drawing = False; self.start_draw()

    def keep_top(self):
        if IS_WIN:
            for w in [self.follow] + self.overlays:
                user32.SetWindowPos(int(w.winId()), -1, 0, 0, 0, 0, 0x0013)  # TOPMOST, NOSIZE|NOMOVE|NOACTIVATE
        if self.drawing:
            self.toolbar.raise_()

    # ── 설정
    def set(self, group, key, value):
        self.cfg[group][key] = value
        self.after_change()

    def after_change(self):
        self.follow.resize_for_cfg(); self.follow.update(); self.ov_dirty = True
        self.save_timer.start(400); self.changed.emit()

    def toggle(self, group):
        self.set(group, "on", not self.cfg[group]["on"])
        if group == "keys" and not self.cfg["keys"]["on"]:
            self.keys_text = ""

    def save(self):
        try:
            CFG_DIR.mkdir(parents=True, exist_ok=True)
            CFG_FILE.write_text(json.dumps(self.cfg, ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception:
            pass

    # ── 포인터 모양
    def apply_cursor_now(self):
        c = self.cfg["cursor"]
        if IS_WIN:
            self.cursor_on = apply_cursor(c["shape"], c["color"], c["size"])
        else:  # 맥: 시스템 포인터는 그대로 두고 그 위에 큰 포인터 그림을 따라다니게 한다
            self.cursor_img = draw_cursor(c["shape"], c["color"], c["size"]); self.cursor_on = True
            self.follow.resize_for_cfg(); self.follow.update()
        self.changed.emit()

    def restore_cursor_now(self):
        restore_cursor(); self.cursor_on = False; self.cursor_img = None
        self.follow.resize_for_cfg(); self.follow.update(); self.changed.emit()

    def use_preset(self, i):
        pr = self.cfg["presets"][i]
        self.cfg["cursor"].update({k: pr[k] for k in ("shape", "color", "size")})
        self.save_timer.start(400); self.apply_cursor_now()

    def store_preset(self, i):
        c = self.cfg["cursor"]; name = dict(SHAPES).get(c["shape"], "") + f" {c['size']}"
        self.cfg["presets"][i] = {"name": name, **{k: c[k] for k in ("shape", "color", "size")}}
        self.save_timer.start(400); self.changed.emit()

    # ── 화면에 쓰기
    def start_draw(self):
        if self.drawing:
            return
        self.drawing = True; self.ripples = []
        for cw in self.catchers:
            cw.show(); native_setup(cw, 102, accept_mouse=True)
        scr = QGuiApplication.screenAt(self.pos) or QGuiApplication.primaryScreen()
        g = scr.geometry(); self.toolbar.sync(); self.toolbar.adjustSize()
        self.toolbar.move(g.center().x() - self.toolbar.width() // 2, g.top() + 14)
        self.toolbar.show(); native_setup(self.toolbar, 103, accept_mouse=True); self.toolbar.raise_()
        for cw in self.catchers:
            if cw.scr == scr:
                cw.activateWindow(); cw.setFocus()
        self.follow.update(); self.changed.emit()

    def stop_draw(self):
        if not self.drawing:
            return
        for cw in self.catchers:
            cw.commit_text(); cw.hide()
        self.toolbar.hide(); self.drawing = False; self.cur_item = None
        if self.board:
            self.board = None
        self.ov_dirty = True; self.changed.emit()

    def toggle_draw(self):
        self.stop_draw() if self.drawing else self.start_draw()

    def toggle_board(self, kind):
        self.board = None if self.board == kind else kind
        self.toolbar.sync(); self.ov_dirty = True

    def draw_press(self, x, y):
        pen = self.cfg["pen"]
        if pen["tool"] == "eraser":
            self.erase_at(x, y); return
        self.cur_item = {"tool": pen["tool"], "color": pen["color"], "width": pen["width"], "pts": [(x, y)]}
        if pen["tool"] not in ("pen", "hl"):
            self.cur_item["pts"].append((x, y))
        self.ov_dirty = True

    def draw_move(self, x, y):
        if self.cfg["pen"]["tool"] == "eraser":
            self.erase_at(x, y); return
        it = self.cur_item
        if not it:
            return
        if it["tool"] in ("pen", "hl"):
            it["pts"].append((x, y))
        else:
            it["pts"][1] = (x, y)
        self.ov_dirty = True

    def draw_release(self):
        if self.cur_item:
            self.items.append(self.cur_item); self.cur_item = None; self.ov_dirty = True

    def erase_at(self, x, y):
        keep = [it for it in self.items if not item_hit(it, x, y)]
        if len(keep) != len(self.items):
            self.items = keep; self.ov_dirty = True

    def undo(self):
        if self.items:
            self.items.pop(); self.ov_dirty = True

    def clear_items(self):
        self.items = []; self.cur_item = None; self.ov_dirty = True

    # ── 타이머
    def toggle_timer(self):
        if self.timer_end or self.timer_done_until:
            self.timer_end = None; self.timer_done_until = 0; self.timer_text = ""; self.timer_alert = False
        else:
            self.timer_end = time.time() + self.cfg["timer_min"] * 60
        self.ov_dirty = True; self.changed.emit()

    # ── 단축키
    def on_hotkey(self, hid):
        name = next((n for i, _, _, n in HOTKEYS if i == hid), None)
        if name in ("halo", "click", "spot", "cross", "keys"):
            self.toggle(name)
        elif name == "draw":
            self.toggle_draw()
        elif name == "clear":
            self.clear_items()
        elif name == "timer":
            self.toggle_timer()
        elif name == "panel":
            self.app.panel.show_front()
        elif name == "restore":
            self.restore_cursor_now()
        elif name and name.startswith("preset"):
            self.use_preset(int(name[-1]))

    def poll_keys(self, now):
        mods = [n for codes, n in MOD_KEYS if any(key_down(k) for k in codes)]
        strong = any(m in STRONG for m in mods)
        for vk, name in VK_NAMES.items():
            d = key_down(vk)
            if d and not self.key_prev.get(vk):
                if self.cfg["keys"]["all"] or strong or vk in SOLO_KEYS:
                    self.keys_text = " + ".join(mods + [name]); self.keys_until = now + 1.6; self.ov_dirty = True
            self.key_prev[vk] = d

    def poll_hotkeys(self):
        """맥: Control+Option+글자를 직접 살펴서 단축키로 쓴다."""
        armed = (key_down(59) or key_down(62)) and (key_down(58) or key_down(61))
        for hid, code, _, _ in HOTKEYS:
            d = armed and key_down(code)
            if d and not self.hot_prev.get(hid):
                self.on_hotkey(hid)
            self.hot_prev[hid] = d

    # ── 매 프레임
    def tick(self):
        now = time.perf_counter(); c = self.cfg
        pos = QCursor.pos(); moved = pos != self.pos; self.pos = pos
        l, r = mouse_down("L"), mouse_down("R")
        if IS_MAC:
            self.poll_hotkeys()
        if c["click"]["on"] and not self.drawing:
            if l and not self.l:
                self.ripples.append((pos.x(), pos.y(), now, "L"))
            if r and not self.r:
                self.ripples.append((pos.x(), pos.y(), now, "R"))
        held_changed = (l, r) != (self.l, self.r); self.l, self.r = l, r
        self.ripples = [x for x in self.ripples if now - x[2] < RIPPLE_T]
        R = self.follow.R; self.follow.move(pos.x() - R, pos.y() - R)
        anim = bool(self.ripples)
        if anim or self._was_anim or held_changed:
            self.follow.update()
        self._was_anim = anim
        if c["keys"]["on"]:
            self.poll_keys(now)
        if self.keys_text and now > self.keys_until:
            self.keys_text = ""; self.ov_dirty = True
        txt = ""; alert = False
        if self.timer_end:
            left = self.timer_end - time.time()
            if left <= 0:
                self.timer_end = None; self.timer_done_until = time.time() + 8; self.changed.emit()
            else:
                txt = f"남은 시간 {int(left) // 60:02d}:{int(left) % 60:02d}"
        if self.timer_done_until:
            if time.time() > self.timer_done_until:
                self.timer_done_until = 0; self.changed.emit()
            else:
                txt = "시간이 다 됐어요"; alert = int(time.time() * 2) % 2 == 0
        if (txt, alert) != (self.timer_text, self.timer_alert):
            self.timer_text, self.timer_alert = txt, alert; self.ov_dirty = True
        if moved and (c["spot"]["on"] or c["cross"]["on"]) and now - self.last_ov > 0.03:
            self.ov_dirty = True
        if self.ov_dirty:
            self.ov_dirty = False; self.last_ov = now
            for o in self.overlays:
                o.update()

    def shutdown(self):
        if IS_WIN:
            for hid, *_ in HOTKEYS:
                user32.UnregisterHotKey(None, hid)
        restore_cursor(); self.save()


# ───────────────────────── 설정 패널 ─────────────────────────
class ColorBtn(QPushButton):
    def __init__(self, get, set_):
        super().__init__(); self.get = get; self.set_ = set_
        self.setFixedSize(46, 24); self.clicked.connect(self.pick); self.refresh()

    def refresh(self):
        self.setStyleSheet(f"background:{self.get()};border:1px solid #999;border-radius:6px;")

    def pick(self):
        col = QColorDialog.getColor(QColor(self.get()), self.window(), "색 고르기")
        if col.isValid():
            self.set_(col.name().upper()); self.refresh()


class Panel(QWidget):
    def __init__(self, ctl):
        super().__init__()
        self.ctl = ctl; self.syncers = []
        self.setWindowTitle(f"{APP_NAME} — 교육용 마우스 포인터 도우미")
        self.setWindowIcon(make_icon())
        self.setStyleSheet(
            f"QWidget{{font-family:'{FONT}';font-size:13px;}}"
            "QGroupBox{font-weight:bold;border:1px solid #ddd;border-radius:10px;margin-top:12px;padding:12px 10px 8px 10px;background:#fff;}"
            "QGroupBox::title{subcontrol-origin:margin;left:12px;padding:0 4px;color:#D6336C;}"
            "QPushButton{padding:5px 7px;border:1px solid #bbb;border-radius:6px;background:#fafafa;}"
            "QPushButton:hover{background:#ffe3ec;}"
            "QPushButton#main{background:#FF4F8B;color:white;border:none;font-weight:bold;}"
            "QLabel#hint{color:#777;font-size:12px;}")
        grid = QGridLayout(self); grid.setSpacing(10)
        grid.addWidget(self.box_cursor(), 0, 0, 2, 1)
        grid.addWidget(self.box_halo(), 0, 1)
        grid.addWidget(self.box_click(), 1, 1)
        grid.addWidget(self.box_spot(), 0, 2)
        grid.addWidget(self.box_etc(), 1, 2)
        grid.addWidget(self.box_draw(), 2, 0)
        grid.addWidget(self.box_timer(), 2, 1)
        last = QVBoxLayout()
        self.warn = QLabel(); self.warn.setObjectName("hint"); self.warn.setWordWrap(True)
        tip = QLabel(("창을 닫아도 꺼지지 않고 화면 맨 위 메뉴 막대 아이콘에 남아 있어요." if IS_MAC else
                      "창을 닫아도 꺼지지 않고 작업표시줄 오른쪽 아래 아이콘에 남아 있어요.") + "\n단축키는 모두 Ctrl+Alt+글자입니다.")
        tip.setObjectName("hint"); tip.setWordWrap(True)
        q = QPushButton("프로그램 끝내기"); q.clicked.connect(QApplication.quit)
        last.addWidget(tip); last.addWidget(self.warn); last.addStretch(); last.addWidget(q, 0, Qt.AlignmentFlag.AlignRight)
        grid.addLayout(last, 2, 2)
        for i in range(3):
            grid.setColumnMinimumWidth(i, 300)
        ctl.changed.connect(self.sync); self.sync()

    # 부품
    def check(self, text, group, key="on"):
        cb = QCheckBox(text)
        cb.toggled.connect(lambda v: self.ctl.set(group, key, v))
        self.syncers.append(lambda: (cb.blockSignals(True), cb.setChecked(self.ctl.cfg[group][key]), cb.blockSignals(False)))
        return cb

    def slider(self, group, key, lo, hi, suffix=""):
        w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0)
        s = QSlider(Qt.Orientation.Horizontal); s.setRange(lo, hi); lab = QLabel(); lab.setFixedWidth(46)
        s.valueChanged.connect(lambda v: (lab.setText(f"{v}{suffix}"), self.ctl.set(group, key, v)))
        self.syncers.append(lambda: (s.blockSignals(True), s.setValue(self.ctl.cfg[group][key]), s.blockSignals(False),
                                     lab.setText(f"{self.ctl.cfg[group][key]}{suffix}")))
        h.addWidget(s, 1); h.addWidget(lab)
        return w

    def color(self, group, key):
        b = ColorBtn(lambda: self.ctl.cfg[group][key], lambda v: self.ctl.set(group, key, v))
        self.syncers.append(b.refresh)
        return b

    @staticmethod
    def form(box, rows):
        g = QGridLayout(box); g.setVerticalSpacing(7)
        for i, row in enumerate(rows):
            if len(row) == 1:
                g.addWidget(row[0], i, 0, 1, 2) if isinstance(row[0], QWidget) else g.addLayout(row[0], i, 0, 1, 2)
            else:
                g.addWidget(QLabel(row[0]), i, 0)
                g.addWidget(row[1], i, 1) if isinstance(row[1], QWidget) else g.addLayout(row[1], i, 1)
        g.setColumnStretch(1, 1)
        return box

    def box_cursor(self):
        ctl = self.ctl
        self.shape = QComboBox()
        for k, n in SHAPES:
            self.shape.addItem(n, k)
        self.shape.currentIndexChanged.connect(lambda i: (ctl.set("cursor", "shape", self.shape.itemData(i)), self.preview_cursor()))
        self.prev = QLabel(); self.prev.setFixedSize(112, 112); self.prev.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.prev.setStyleSheet("background:#f1f1f4;border-radius:10px;")
        colb = ColorBtn(lambda: ctl.cfg["cursor"]["color"], lambda v: (ctl.set("cursor", "color", v), self.preview_cursor()))
        self.syncers.append(colb.refresh)
        size = self.slider("cursor", "size", 8, 256, "px")
        size.findChild(QSlider).valueChanged.connect(lambda v: self.preview_cursor())
        ap = QPushButton("이 모양으로 바꾸기"); ap.setObjectName("main"); ap.clicked.connect(ctl.apply_cursor_now)
        rs = QPushButton("원래대로 (Ctrl+Alt+0)"); rs.clicked.connect(ctl.restore_cursor_now)
        btns = QHBoxLayout(); btns.addWidget(ap); btns.addWidget(rs)
        self.state = QLabel(); self.state.setObjectName("hint")
        self.scale_hint = QLabel("숫자가 화면에 보이는 실제 크기입니다. 평소 포인터는 30~50쯤이에요.")
        self.scale_hint.setObjectName("hint"); self.scale_hint.setWordWrap(True)
        pre = QGridLayout(); self.pre_btn = []
        sv_lab = QLabel("지금 설정을 저장 →"); sv_lab.setObjectName("hint"); pre.addWidget(sv_lab, 1, 0, 1, 3)
        svrow = QHBoxLayout()
        for i in range(3):
            b = QPushButton(); b.clicked.connect(lambda _, i=i: ctl.use_preset(i)); self.pre_btn.append(b)
            pre.addWidget(b, 0, i)
            sv = QPushButton(f"{i + 1}번에"); sv.clicked.connect(lambda _, i=i: ctl.store_preset(i)); svrow.addWidget(sv)
        w = QLabel("지금 설정을 저장:"); w.setObjectName("hint"); svrow.insertWidget(0, w)
        sv_lab.hide(); pre.addLayout(svrow, 1, 0, 1, 3)
        hint = QLabel("자주 쓰는 조합 (Ctrl+Alt+1 · 2 · 3)"); hint.setObjectName("hint")
        pv = QHBoxLayout(); pv.addStretch(); pv.addWidget(self.prev); pv.addStretch()
        self.syncers.append(lambda: (self.shape.blockSignals(True),
                                     self.shape.setCurrentIndex(max(0, self.shape.findData(ctl.cfg["cursor"]["shape"]))),
                                     self.shape.blockSignals(False), self.preview_cursor()))
        return self.form(QGroupBox("포인터 꾸미기"), [(pv,), ("모양", self.shape), ("색", colb), ("크기", size),
                                                 (self.scale_hint,), (btns,), (self.state,), (hint,), (pre,)])

    def preview_cursor(self):
        c = self.ctl.cfg["cursor"]
        img, _, _ = draw_cursor(c["shape"], c["color"], max(16, min(c["size"], 104)))
        self.prev.setPixmap(QPixmap.fromImage(img))

    def box_halo(self):
        return self.form(QGroupBox("포인터 뒤 동그라미"), [
            (self.check("켜기 (Ctrl+Alt+H)", "halo"),), ("색", self.color("halo", "color")),
            ("크기", self.slider("halo", "size", 30, 300)), ("진하기", self.slider("halo", "opacity", 10, 90, "%"))])

    def box_click(self):
        style = QComboBox(); style.addItem("퍼지는 원", "ring"); style.addItem("발바닥 도장", "paw")
        style.currentIndexChanged.connect(lambda i: self.ctl.set("click", "style", style.itemData(i)))
        self.syncers.append(lambda: (style.blockSignals(True),
                                     style.setCurrentIndex(max(0, style.findData(self.ctl.cfg["click"].get("style", "ring")))),
                                     style.blockSignals(False)))
        return self.form(QGroupBox("클릭 표시"), [
            (self.check("켜기 (Ctrl+Alt+C)", "click"),), ("모양", style), ("왼쪽 클릭 색", self.color("click", "left")),
            ("오른쪽 클릭 색", self.color("click", "right")), ("퍼지는 크기", self.slider("click", "size", 25, 150))])

    def box_spot(self):
        return self.form(QGroupBox("집중 조명 (포인터 주변만 밝게)"), [
            (self.check("켜기 (Ctrl+Alt+S)", "spot"),), ("밝은 원 크기", self.slider("spot", "radius", 60, 500)),
            ("주변 어둡기", self.slider("spot", "dark", 20, 90, "%"))])

    def box_etc(self):
        h = QLabel("글자만 누른 키는 보이지 않아요(비밀번호 보호). 「모든 키」를 켜면 전부 보입니다.")
        h.setObjectName("hint"); h.setWordWrap(True)
        return self.form(QGroupBox("십자선 · 누른 단축키 보여 주기"), [
            (self.check("십자선 (Ctrl+Alt+X)", "cross"),), ("십자선 색", self.color("cross", "color")),
            (self.check("누른 단축키를 화면 아래에 표시 (Ctrl+Alt+K)", "keys"),),
            (self.check("모든 키 표시", "keys", "all"),), (h,)])

    def box_draw(self):
        ctl = self.ctl
        self.draw_btn = QPushButton(); self.draw_btn.setObjectName("main"); self.draw_btn.clicked.connect(ctl.toggle_draw)
        cl = QPushButton("그린 것 모두 지우기 (Ctrl+Alt+E)"); cl.clicked.connect(ctl.clear_items)
        h = QLabel("펜·형광펜·선·화살표·네모·동그라미·글자·지우개·칠판. 쓰기를 끝내도 그림은 화면에 남아요. "
                   "Esc 또는 오른쪽 클릭 = 쓰기 끝, Ctrl+Z = 되돌리기.")
        h.setObjectName("hint"); h.setWordWrap(True)
        return self.form(QGroupBox("화면에 쓰기"), [(self.draw_btn,), (cl,), (h,)])

    def box_timer(self):
        ctl = self.ctl
        sp = QSpinBox(); sp.setRange(1, 180); sp.setSuffix(" 분")
        sp.valueChanged.connect(lambda v: (ctl.cfg.__setitem__("timer_min", v), ctl.save_timer.start(400)))
        self.syncers.append(lambda: (sp.blockSignals(True), sp.setValue(ctl.cfg["timer_min"]), sp.blockSignals(False)))
        self.timer_btn = QPushButton(); self.timer_btn.setObjectName("main"); self.timer_btn.clicked.connect(ctl.toggle_timer)
        h = QLabel("화면 오른쪽 위에 남은 시간이 크게 보입니다."); h.setObjectName("hint")
        return self.form(QGroupBox("쉬는 시간 타이머"), [("시간", sp), (self.timer_btn,), (h,)])

    def sync(self):
        ctl = self.ctl
        for f in self.syncers:
            f()
        for i, b in enumerate(self.pre_btn):
            b.setText(f"{i + 1} {ctl.cfg['presets'][i]['name']}")
        self.state.setText("지금: 이지포인터 모양 적용 중" if ctl.cursor_on else ("지금: 맥에 설정된 원래 포인터" if IS_MAC else "지금: 윈도우에 설정된 원래 포인터"))
        self.draw_btn.setText("쓰기 끝내기 (Ctrl+Alt+D)" if ctl.drawing else "쓰기 시작 (Ctrl+Alt+D)")
        self.timer_btn.setText("타이머 멈추기 (Ctrl+Alt+T)" if (ctl.timer_end or ctl.timer_done_until) else "타이머 시작 (Ctrl+Alt+T)")
        self.warn.setText("⚠ 다른 프로그램이 먼저 쓰고 있어 등록되지 않은 단축키: Ctrl+Alt+" + ", ".join(ctl.failed_hotkeys)
                          + "  (패널 버튼으로는 그대로 쓸 수 있어요)" if ctl.failed_hotkeys else "")
        self.warn.setVisible(bool(ctl.failed_hotkeys))
        if IS_MAC:
            for w in self.findChildren(QCheckBox) + self.findChildren(QPushButton) + self.findChildren(QLabel):
                if "Ctrl+Alt" in w.text():
                    w.setText(w.text().replace("Ctrl+Alt", HK))
            if ctl.cursor_on:
                self.state.setText("지금: 큰 포인터를 덧그리는 중 (원래 포인터도 작게 보여요)")

    def show_front(self):
        self.show(); self.raise_(); self.activateWindow()

    def closeEvent(self, e):
        e.ignore(); self.hide()


def make_icon():
    pm = QPixmap(64, 64); pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor("#FFE000")); p.drawEllipse(2, 2, 60, 60)
    img, _, _ = draw_cursor("arrow", "#FF4F8B", 46)
    p.drawImage(15, 11, img); p.end()
    return QIcon(pm)


def build_tray(app, ctl, panel):
    tray = QSystemTrayIcon(make_icon(), app); tray.setToolTip(APP_NAME)
    m = QMenu()
    m.addAction("설정 패널 열기", panel.show_front)
    m.addSeparator()
    acts = {}
    for key, name in (("halo", "포인터 뒤 동그라미"), ("click", "클릭 표시"), ("spot", "집중 조명"),
                      ("cross", "십자선"), ("keys", "누른 단축키 표시")):
        a = QAction(name, m, checkable=True); a.triggered.connect(lambda _, k=key: ctl.toggle(k)); m.addAction(a); acts[key] = a
    m.addSeparator()
    m.addAction("화면에 쓰기 시작/끝", ctl.toggle_draw)
    m.addAction("그린 것 모두 지우기", ctl.clear_items)
    m.addAction("포인터 원래대로", ctl.restore_cursor_now)
    m.addSeparator()
    m.addAction("끝내기", app.quit)
    tray.setContextMenu(m)
    ctl.changed.connect(lambda: [a.setChecked(ctl.cfg[k]["on"]) for k, a in acts.items()])
    ctl.changed.emit()
    tray.activated.connect(lambda r: panel.show_front() if r == QSystemTrayIcon.ActivationReason.Trigger else None)
    tray.show()
    app._tray = tray; app._menu = m
    return tray


def main():
    selftest = "--selftest" in sys.argv
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName(APP_NAME)
    pal = app.palette()
    for role in (QPalette.ColorRole.Highlight, QPalette.ColorRole.Accent):
        pal.setColor(role, QColor("#FF4F8B"))
    app.setPalette(pal)
    if not selftest:
        if IS_WIN:
            kernel32.CreateMutexW(None, False, "EasyPointer_SingleInstance")
            already = ctypes.get_last_error() == 183
        else:
            app._lock = QLockFile(str(Path(tempfile.gettempdir()) / "easypointer.lock"))
            app._lock.setStaleLockTime(0)
            already = not app._lock.tryLock(100)
        if already:
            QMessageBox.information(None, APP_NAME, "이지포인터가 이미 켜져 있어요.\n시계 근처의 노란 동그라미 아이콘을 눌러 보세요.")
            return 0
    ctl = Controller(app)
    panel = Panel(ctl); app.panel = panel
    build_tray(app, ctl, panel)
    app.aboutToQuit.connect(ctl.shutdown)
    if selftest:
        import selftest as st
        st.run(app, ctl, panel, sys.argv[sys.argv.index("--selftest") + 1])
    elif "--hidden" not in sys.argv:
        panel.show_front()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
