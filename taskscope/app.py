"""Ponto de entrada do TaskScope."""
import os
import sys


def main() -> int:
    os.environ.setdefault("QT_AUTO_SCREEN_SCALE_FACTOR", "1")
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtWidgets import QApplication

    QCoreApplication.setOrganizationName("TaskScope")
    QCoreApplication.setApplicationName("TaskScope")
    app = QApplication(sys.argv)
    app.setDesktopFileName("taskscope")
    app.setStyle("Fusion")
    from .ui import icons, theme
    from .ui.window import MainWindow
    icons.setup_icon_theme()
    from PySide6.QtCore import QSettings
    s = QSettings()
    theme.install(app, str(s.value("theme", "system")), float(s.value("list_pt", 10.0)))
    app.setWindowIcon(icons.app_icon())
    w = MainWindow()
    w.show()
    shot = os.environ.get("TASKSCOPE_SHOT")     # diagnóstico: salva uma captura e sai
    if shot:
        from PySide6.QtCore import QTimer
        w.show_page(int(os.environ.get("TASKSCOPE_PAGE", "0")))
        QTimer.singleShot(5000, lambda: (w.grab().save(shot), w.close(), app.quit()))
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
