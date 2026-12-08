# TaskScope

Gerenciador de tarefas para Linux no estilo do Gerenciador de Tarefas do Windows, com visual no padrão
do KDE (Breeze): segue o esquema de cores, a cor de destaque e a fonte do Plasma, e também tem os temas
Breeze Escuro e Breeze Claro. Feito em Python + Qt (PySide6) e distribuído como AppImage.

![Processos](docs/screenshots/01-processos.png)

## Capturas de tela

| | |
|---|---|
| ![Processos com painel de detalhes](docs/screenshots/02-processos-painel-detalhes.png) | ![Desempenho — CPU](docs/screenshots/04-desempenho-cpu.png) |
| **Processos** com o painel de detalhes aberto | **Desempenho**: CPU com temperatura |
| ![Desempenho — GPU](docs/screenshots/06-desempenho-gpu.png) | ![Desempenho — Rede](docs/screenshots/07-desempenho-rede.png) |
| **GPU**: uso, memória de vídeo, temperatura, clock e energia | **Rede**: envio e recebimento |
| ![Desempenho — Memória](docs/screenshots/05-desempenho-memoria.png) | ![CPU por núcleo](docs/screenshots/08-desempenho-cpu-por-nucleo.png) |
| **Memória** com barra de composição | **CPU por núcleo** (processadores lógicos) |
| ![Detalhes](docs/screenshots/09-detalhes.png) | ![Serviços](docs/screenshots/12-servicos.png) |
| **Detalhes**: lista completa com colunas configuráveis | **Serviços** do systemd (sistema e usuário) |
| ![Inicialização](docs/screenshots/10-inicializacao.png) | ![Configurações](docs/screenshots/13-configuracoes.png) |
| **Inicialização** (autostart) | **Configurações** |
| ![Usuários](docs/screenshots/11-usuarios.png) | ![Tema Breeze Claro](docs/screenshots/14-tema-claro.png) |
| **Usuários** e sessões | Tema **Breeze Claro** |

<p align="center"><img src="docs/screenshots/03-menu-botao-direito.png" alt="Menu do botão direito" width="300"></p>
<p align="center"><b>Menu do botão direito</b></p>

## Como usar

```bash
chmod +x TaskScope-*-x86_64.AppImage
./TaskScope-*-x86_64.AppImage
```

Para abrir com **Ctrl+Shift+Esc**, crie um atalho global no seu ambiente apontando para o AppImage
(no KDE: Configurações do sistema → Atalhos → Adicionar novo → Comando).

## Abas e funções

| Aba | O que faz |
|---|---|
| **Processos** | Aplicativos, processos em segundo plano e do sistema, agrupados (cada app com seus processos filhos). CPU, memória, disco, rede e GPU por processo, com totais no cabeçalho, cores de carga e status colorido (Suspenso, Eficiência). Painel de detalhes opcional com barras de uso e ações. |
| **Desempenho** | Gráficos de 60 segundos de CPU (geral ou por núcleo, com temperatura), memória (com barra de composição), cada disco (tempo ativo e leitura/gravação), cada adaptador de rede e cada GPU (uso, memória dedicada e compartilhada, temperatura, clock, energia). |
| **Inicialização** | Itens do autostart (`~/.config/autostart` e `/etc/xdg/autostart`): habilitar, desabilitar, adicionar, remover, ver se está em execução e quanta memória usa. Itens do sistema são desabilitados só para o seu usuário, sem senha. |
| **Usuários** | Uso de recursos por usuário com os processos de cada um; sessões do `loginctl`; desconectar (bloquear tela) e encerrar sessão. |
| **Detalhes** | Lista completa de processos com 20+ colunas opcionais (PID, status, usuário, CPU, tempo de CPU, memória privada/RSS/virtual/compartilhada, threads, prioridade, bytes lidos/gravados, GPU, PID pai, início, caminho, linha de comando). |
| **Serviços** | Serviços do systemd do sistema e do usuário: iniciar, parar, reiniciar, tipo de inicialização (habilitar, desabilitar, mascarar), status e log, ir para o processo. |
| **Configurações** | Tema (Sistema/KDE, Breeze Escuro, Breeze Claro), velocidade de atualização (0,5 s, 1 s, 4 s, pausada), página inicial, tamanho da fonte das listas, sempre visível, confirmação ao finalizar, threads do kernel, medição de GPU/rede por processo. |

O botão **Diagnóstico** (no topo, ao lado de Configurações) verifica o que o TaskScope usa no seu
sistema — systemd, polkit/pkexec, `ss`, utilitários do util-linux, sensores de temperatura, GPU — e
mostra o que falta. Ele **detecta a distribuição** (Arch/pacman, Debian/Ubuntu/Mint/apt, Fedora/dnf,
openSUSE/zypper) e instala o que falta pelo botão **Instalar agora**, pedindo a senha de administrador
e mostrando o andamento na própria janela (sem polkit, abre um terminal com `sudo`). Quando falta algo importante, o botão fica amarelo ou vermelho com o número de
pendências. "Copiar tudo" copia o relatório completo para pedir ajuda.

A barra lateral mostra um **resumo ao vivo** (CPU com temperatura, memória, disco, rede e GPU com
temperatura). Clicar num item abre o gráfico dele em Desempenho.

### Menu de processo (clique direito)
Finalizar tarefa · Finalizar árvore de processos · Forçar finalização · Modo de eficiência ·
Suspender/Retomar · Definir prioridade (Tempo real, Alta, Acima do normal, Normal, Abaixo do normal, Baixa) ·
Definir afinidade · Criar arquivo de despejo (se o `gdb` estiver instalado) · Ir para detalhes ·
Ir para o serviço · Abrir local do arquivo · Pesquisar online · Propriedades (geral, memória, threads com
"esperando em", arquivos abertos, conexões de rede e variáveis de ambiente).

### Atalhos
`Ctrl+F` pesquisar · `Delete` finalizar · `F5` atualizar agora · `Ctrl+N` executar nova tarefa ·
`Ctrl+1…7` trocar de aba (`Ctrl+7` = Configurações).

### Colunas
Arraste a divisória de qualquer coluna para redimensioná-la; a largura fica salva. Clique no título
para ordenar. Clique direito no cabeçalho para mostrar/ocultar colunas ou voltar ao ajuste automático.

## Tema

Em **Configurações → Aparência → Tema**:

- **Sistema (esquema de cores do KDE)** — padrão. Lê `~/.config/kdeglobals` e usa as cores do esquema
  ativo no Plasma (janela, listas, cabeçalho, seleção, cores de aviso/erro), a **cor de destaque** e a
  fonte do sistema. Fora do KDE, escolhe Breeze Escuro ou Breeze Claro conforme a preferência
  clara/escura do sistema.
- **Breeze Escuro** e **Breeze Claro** — as paletas oficiais do Plasma 6, fixas.

A troca vale na hora, sem reiniciar. Os ícones de apps vêm do tema de ícones do KDE (Breeze ou Breeze
Escuro, acompanhando o tema).

## Atualizações

O TaskScope verifica sozinho se há uma versão nova nas
[releases do GitHub](https://github.com/samgomes-tools/TaskScope/releases) (alguns segundos depois de
abrir e, com o app aberto, a cada 12 h; no máximo uma consulta a cada 6 h). Quando há, aparece uma faixa
no rodapé com **Ver novidades** e **Pular versão**.

- **No AppImage**: o botão **Atualizar agora** baixa o novo AppImage, confere o SHA-256 publicado pelo
  GitHub e o coloca **no mesmo caminho** do atual (atalhos e inicialização automática continuam
  funcionando). Depois é só clicar em **Reiniciar agora**.
- **Pelo código-fonte**: o aviso leva à página da release (atualize com `git pull`).

Em **Configurações → Sobre** dá para verificar na hora ou desligar a verificação automática. Nenhum dado
é enviado: é só uma consulta pública à API do GitHub.

Para publicar uma versão: suba a versão em `taskscope/__init__.py`, gere o AppImage com `./build.sh` e crie
uma release com a tag da versão (ex.: `1.7.0` ou `v1.7.0`) anexando o `.AppImage`.

## Permissões de administrador
O TaskScope roda como usuário comum. Quando uma ação precisa de root (finalizar um processo de outro
usuário, aumentar prioridade, mexer em serviços do sistema), ele abre **um** `pkexec` e o reaproveita
durante a sessão, então a senha é pedida uma vez só. O cabeçalho mostra "Administrador" enquanto ele
está ativo.

## Limitações conhecidas
- **Rede por processo** conta só conexões TCP (via `ss`); tráfego UDP aparece só no total do adaptador.
  Para processos de outros usuários o kernel não informa o dono das conexões sem root.
- **GPU por processo** usa os contadores DRM (`/proc/<pid>/fdinfo`), disponíveis em AMD, Intel e
  Nouveau com kernel recente. No driver proprietário da NVIDIA aparecem o uso geral e a memória de
  vídeo por processo (via `nvidia-smi`).
- **Disco por processo** só é visível para os seus próprios processos (restrição do kernel).
- A velocidade e os slots da RAM exigiriam `dmidecode` como root, por isso não são mostrados.

## Compilar

```bash
./build.sh                 # gera dist/TaskScope-<versão>-x86_64.AppImage
```

Precisa só de `python3` e `curl` (no Arch: `sudo pacman -S python curl`). O script cria um ambiente
virtual em `build/venv` e instala lá o PySide6, o psutil e o PyInstaller — nada é instalado no Python
do sistema. Para usar outra versão do Python: `PYTHON=python3.13 ./build.sh`.

Testes: `build/venv/bin/python -m pip install pytest && build/venv/bin/python -m pytest tests`.

Estrutura: `taskscope/core/` (coleta e ações, sem Qt) e `taskscope/ui/` (interface, tema em
`ui/theme.py`).
