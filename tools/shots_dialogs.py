"""Capturas dos diálogos e da seleção com painel lateral (modo offscreen)."""
import os as _o; _o.environ.setdefault("TASKSCOPE_NO_ANIM", "1"); _o.environ.setdefault("TASKSCOPE_NO_UPDATE", "1")
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
out = sys.argv[1]; os.makedirs(out, exist_ok=True)
from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication
QCoreApplication.setOrganizationName("TaskScopeShots"); QCoreApplication.setApplicationName("TaskScopeShots")
app = QApplication(sys.argv); app.setStyle("Fusion")
from taskscope.ui import icons, theme
from taskscope.ui.window import MainWindow
from taskscope.ui.dialogs import AffinityDialog, ProcessProperties, RunTaskDialog, AddStartupDialog, TextDialog
from taskscope.ui.kit import MessageDialog
icons.setup_icon_theme(); theme.install(app, os.environ.get("TASKSCOPE_THEME", "dark"))
w = MainWindow(); w.resize(1440, 860); w.show()
def tick(n=3):
    for _ in range(n):
        w.on_snapshot(w.sampler.sample()); app.processEvents(); time.sleep(0.35)
tick(4)
# Processos com o app selecionado (painel lateral preenchido)
w.show_page(0); tick(1)
v = w.processes.view
v.select_key(next(k for k in ["a%d" % g.root for g in w.last.apps]))
app.processEvents(); tick(2)
w.grab().save(f"{out}/01_processos_selecionado.png")
# Detalhes com seleção
w.goto_details(os.getpid()); tick(2); w.grab().save(f"{out}/02_detalhes.png")
w.show_page(1); tick(1); w.grab().save(f"{out}/03_desempenho.png")
w.show_page(2); tick(1); w.grab().save(f"{out}/04_inicializacao.png")
w.show_page(5); tick(2); app.processEvents(); time.sleep(1); app.processEvents(); w.grab().save(f"{out}/05_servicos_aviso.png")
w.show_page(6); tick(1); w.grab().save(f"{out}/06_configuracoes.png")
w.show_page(0); w._pause(True); tick(1); w.grab().save(f"{out}/07_pausado.png"); w._pause(False)
def dlg(d, name, size=None):
    if size: d.resize(*size)
    d.show(); app.processEvents(); time.sleep(0.2); app.processEvents()
    d.grab().save(f"{out}/{name}.png"); d.close()
dlg(RunTaskDialog(w), "10_dlg_nova_tarefa")
dlg(MessageDialog(w, "warn", "Finalizar processo", "Forçar a finalização de \"Editor de Texto\" (SIGKILL)?",
                  ok_text="Finalizar", ok_kind="danger", cancel=True,
                  danger_text="Dados não salvos nesse programa serão perdidos.",
                  check="Entendo que o processo será encerrado na hora, sem salvar nada"), "11_dlg_confirmar_destrutivo")
dlg(MessageDialog(w, "error", "TaskScope", "Não foi possível concluir a ação.",
                  detail="Não foi possível obter privilégios de administrador (pkexec)."), "12_dlg_erro")
dlg(AffinityDialog([os.getpid()], "python3", w), "13_dlg_afinidade")
dlg(ProcessProperties(os.getpid(), w), "14_dlg_propriedades")
dlg(AddStartupDialog(w), "15_dlg_inicializacao")
dlg(TextDialog("Status — sshd.service", "● sshd.service - OpenSSH Daemon\n     Loaded: loaded (/usr/lib/systemd/system/sshd.service; enabled)\n     Active: active (running) since Tue 2026-11-24 07:40:12 -03; 1h 30min ago\n   Main PID: 812 (sshd)\n      Tasks: 1 (limit: 18977)\n     Memory: 4.2M\n\nnov 24 07:40:12 arch systemd[1]: Started OpenSSH Daemon.\nnov 24 07:40:12 arch sshd[812]: Server listening on 0.0.0.0 port 22.", w, "Saída do systemctl status"), "16_dlg_log", (760, 420))
# menu de contexto
from taskscope.ui.common import process_menu
m = process_menu(w, [os.getpid()], os.getpid(), "python3"); m.popup(w.mapToGlobal(w.rect().center()))
app.processEvents(); time.sleep(0.2); app.processEvents(); m.grab().save(f"{out}/17_menu_contexto.png"); m.close()
w.close()
print("ok", sorted(os.listdir(out)))
