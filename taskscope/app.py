"""Ponto de entrada do TaskScope."""
import os
import sys


def _check_updates_cli() -> int:
    """taskscope --check-updates: consulta o GitHub e mostra o resultado no terminal."""
    from .core import updater as U
    try:
        rel = U.fetch_latest()
    except U.UpdateError as e:
        print(f"Não foi possível verificar: {e}")
        return 2
    print(f"Versão em uso: {U.current_version()}  |  última no GitHub: {rel.version}  ({rel.page})")
    if not U.is_newer(rel.tag):
        print("Você está usando a versão mais recente.")
        return 0
    print(f"Nova versão disponível: {rel.version}" + (f"  →  {rel.asset_name}" if rel.asset_name else ""))
    print("AppImage atualizável:", "sim" if U.can_self_update(rel) else "não", f"({U.appimage_path() or 'código-fonte'})")
    return 1


def main() -> int:
    if "--check-updates" in sys.argv[1:]:
        return _check_updates_cli()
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
