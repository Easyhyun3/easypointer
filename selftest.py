# -*- coding: utf-8 -*-
"""이지포인터 자가 점검: 기능을 차례로 켜고 화면을 찍어 폴더에 저장한다.
실행: python easypointer.pyw --selftest <결과 폴더>   (설정 파일은 건드리지 않음)"""
import time, ctypes
from ctypes import wintypes  # 포인터 크기 확인은 윈도우에서만 쓴다
from pathlib import Path
import __main__ as ep
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter, QColor


class ICONINFO(ctypes.Structure):
    _fields_ = [("fIcon", wintypes.BOOL), ("xHotspot", wintypes.DWORD), ("yHotspot", wintypes.DWORD),
                ("hbmMask", wintypes.HBITMAP), ("hbmColor", wintypes.HBITMAP)]


class BITMAP(ctypes.Structure):
    _fields_ = [("bmType", wintypes.LONG), ("bmWidth", wintypes.LONG), ("bmHeight", wintypes.LONG),
                ("bmWidthBytes", wintypes.LONG), ("bmPlanes", wintypes.WORD), ("bmBitsPixel", wintypes.WORD),
                ("bmBits", ctypes.c_void_p)]


def arrow_info():
    if not ep.IS_WIN:
        return "(맥에서는 시스템 포인터를 바꾸지 않아 확인 생략)"
    u, g = ep.user32, ep.gdi32
    u.LoadCursorW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]; u.LoadCursorW.restype = wintypes.HANDLE
    u.GetIconInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(ICONINFO)]
    g.GetObjectW.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p]
    g.DeleteObject.argtypes = [wintypes.HANDLE]
    h = u.LoadCursorW(None, 32512)
    ii = ICONINFO(); bm = BITMAP()
    if not u.GetIconInfo(h, ctypes.byref(ii)):
        return "GetIconInfo 실패"
    g.GetObjectW(ii.hbmColor or ii.hbmMask, ctypes.sizeof(bm), ctypes.byref(bm))
    res = f"{bm.bmWidth}x{bm.bmHeight} 기준점=({ii.xHotspot},{ii.yHotspot})"
    for b in (ii.hbmMask, ii.hbmColor):
        if b:
            g.DeleteObject(b)
    return res


def run(app, ctl, panel, outdir):
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    ep.CFG_DIR = out; ep.CFG_FILE = out / "settings_test.json"
    log = []
    scr = QGuiApplication.primaryScreen()

    def shot(name):
        scr.grabWindow(0).scaledToWidth(1500, Qt.TransformationMode.SmoothTransformation).save(str(out / name))

    def s1():
        x, y = ctl.pos.x(), ctl.pos.y(); g = scr.geometry(); cx, cy = g.center().x(), g.center().y()
        ctl.cfg["halo"]["on"] = True; ctl.cfg["click"]["on"] = True
        ctl.ripples.append((x + 30, y, time.perf_counter() + 0.35, "L"))
        ctl.ripples.append((x - 40, y + 20, time.perf_counter() + 0.20, "R"))
        ctl.items += [
            {"tool": "pen", "color": "#FF3B30", "width": 6, "pts": [(cx - 300 + i * 6, cy - 200 + 30 * ((i // 5) % 2)) for i in range(60)]},
            {"tool": "hl", "color": "#FFD60A", "width": 6, "pts": [(cx - 300, cy - 120), (cx + 60, cy - 120)]},
            {"tool": "arrow", "color": "#2F80FF", "width": 8, "pts": [(cx - 300, cy - 60), (cx - 80, cy + 20)]},
            {"tool": "rect", "color": "#34C759", "width": 5, "pts": [(cx - 40, cy - 70), (cx + 160, cy + 30)]},
            {"tool": "ellipse", "color": "#FF69B4", "width": 5, "pts": [(cx + 190, cy - 70), (cx + 330, cy + 30)]},
            {"tool": "text", "color": "#FF3B30", "width": 6, "size": 40, "text": "여기를 눌러 보세요", "pts": [(cx - 300, cy + 110)]},
        ]
        ctl.keys_text = "Ctrl + Shift + S"; ctl.keys_until = time.perf_counter() + 30
        ctl.timer_end = time.time() + 600
        ctl.ov_dirty = True; ctl.follow.update()

    def s2():
        shot("1_동그라미_클릭_그림_단축키_타이머.png")
        ctl.cfg["spot"]["on"] = True; ctl.cfg["cross"]["on"] = True; ctl.ov_dirty = True

    def s3():
        shot("2_집중조명_십자선.png")
        ctl.cfg["spot"]["on"] = False; ctl.cfg["cross"]["on"] = False
        ctl.start_draw(); ctl.toggle_board("black")

    def s4():
        shot("3_쓰기모드_도구줄_검은칠판.png")
        log.append(f"쓰기 모드 창: 받는 창 {sum(c.isVisible() for c in ctl.catchers)}개, 도구 줄 보임={ctl.toolbar.isVisible()}")
        ctl.stop_draw(); ctl.clear_items(); ctl.keys_text = ""; ctl.timer_end = None
        panel.show_front()

    def s5():
        panel.grab().save(str(out / "4_설정패널.png"))
        log.append(f"패널 크기: {panel.width()}x{panel.height()} (화면 {scr.geometry().width()}x{scr.geometry().height()})")
        panel.hide()
        sheet = QImage(130 * 6, 150, QImage.Format.Format_ARGB32); sheet.fill(QColor("#8a8f98"))
        p = QPainter(sheet)
        for i, shp in enumerate(["arrow", "laser", "ring", "hand", "cross", "ibeam"]):
            img, hx, hy = ep.draw_cursor(shp, ["#FF69B4", "#FF2D2D", "#2F80FF", "#FFE000", "#34C759", "#FFFFFF"][i], 110)
            p.drawImage(10 + i * 130, 20, img)
            p.setPen(QColor("black")); p.drawEllipse(int(10 + i * 130 + hx) - 2, int(20 + hy) - 2, 4, 4)
        p.end(); sheet.save(str(out / "5_포인터모양.png"))
        log.append("포인터(적용 전): " + arrow_info())
        ctl.cfg["cursor"].update({"shape": "arrow", "color": "#2F80FF", "size": 128}); ctl.apply_cursor_now(); ok = ctl.cursor_on
        log.append(f"포인터 바꾸기 결과={ok}, 적용 후: " + arrow_info())

    def s6():
        shot("6_포인터_파랑128_적용중.png")
        ctl.restore_cursor_now()
        log.append("포인터(원래대로 후): " + arrow_info())
        log.append("등록 실패 단축키: " + (", ".join(ctl.failed_hotkeys) or "없음"))
        before = ctl.cfg["cross"]["on"]
        if ep.IS_WIN:
            ep.user32.PostThreadMessageW(ep.kernel32.GetCurrentThreadId(), ep.WM_HOTKEY, 4, 0)
        else:
            ctl.on_hotkey(4)
        QTimer.singleShot(300, lambda: (log.append(f"단축키 신호 처리: 십자선 {before} → {ctl.cfg['cross']['on']}"), fin()))

    def fin():
        (out / "report.txt").write_text("\n".join(log), encoding="utf-8")
        app.quit()

    for i, f in enumerate([s1, s2, s3, s4, s5, s6]):
        QTimer.singleShot(700 + i * 600, f)
