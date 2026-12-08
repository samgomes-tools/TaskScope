"""Abre o TaskScope em modo offscreen e salva capturas de todas as páginas."""
import os as _o; _o.environ.setdefault("TASKSCOPE_NO_ANIM", "1"); _o.environ.setdefault("TASKSCOPE_NO_UPDATE", "1")
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
out = sys.argv[1] if len(sys.argv) > 1 else "/tmp/shots"
os.makedirs(out, exist_ok=True)
from PySide6.QtCore import QCoreApplication, QTimer
from PySide6.QtWidgets import QApplication
QCoreApplication.setOrganizationName("TaskScopeTest"); QCoreApplication.setApplicationName("TaskScopeTest")
app = QApplication(sys.argv); app.setStyle("Fusion")
from taskscope.ui import icons, theme
from taskscope.ui.window import MainWindow
icons.setup_icon_theme(); theme.install(app, os.environ.get("TASKSCOPE_THEME", "dark"))
w = MainWindow(); w.resize(1360, 820); w.show(); w.show_page(0)
seq = [(0, "processes"), (1, "performance"), (2, "startup"), (3, "users"),
       (4, "details"), (5, "services"), (6, "settings")]
state = {"i": 0, "t": 0}
def step():
    state["t"] += 1
    if state["t"] < 6: return
    i = state["i"]
    if i >= len(seq):
        # extras: núcleos e memória
        w.show_page(1); w.performance.list.setCurrentRow(1); app.processEvents()
        w.grab().save(f"{out}/perf_mem.png")
        w.performance.list.setCurrentRow(0); w.performance.cpu_toggle.setChecked(True); app.processEvents()
        w.grab().save(f"{out}/perf_cores.png")
        w.performance.list.setCurrentRow(2); app.processEvents(); w.grab().save(f"{out}/perf_disk.png")
        rows = w.performance.list.count()
        w.performance.list.setCurrentRow(rows - 1); app.processEvents(); w.grab().save(f"{out}/perf_last.png")
        app.quit(); return
    idx, name = seq[i]
    if state["t"] == 6:
        w.show_page(idx)
    if state["t"] >= 8:
        w.grab().save(f"{out}/{i}_{name}.png"); state["i"] += 1; state["t"] = 5
t = QTimer(); t.timeout.connect(step); t.start(700)
QTimer.singleShot(90000, app.quit)
app.exec()
print("ok", sorted(os.listdir(out)))
