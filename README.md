# PhoneDeck

Transforme um celular antigo num painel ao lado do computador:

- **Monitoramento**: CPU (total e por núcleo), memória, GPU, rede, disco, bateria e processos que mais consomem.
- **Consumo das IAs**: Claude Code e Codex (várias contas), separados em **Trabalho** e **Pessoal**, com tokens de hoje, últimas 5h, últimos 7 dias e limites de uso do Codex.
- **Launcher**: botões grandes que abrem apps no computador com um toque, como um controle de streaming.

Funciona em **macOS, Windows e Linux**. No celular basta um navegador; foi testado num Android 10 com Chrome e Mi Browser.

## Privacidade

Tudo roda na sua rede local. Não existe servidor central, conta ou telemetria: o agente lê os arquivos que as IAs já gravam no seu computador (`~/.claude*`, `~/.codex`) e envia os números só para o seu celular. O código é pequeno, então dá para ler tudo antes de instalar.

---

## Como funciona

```
Computador: agente PhoneDeck  ── Wi-Fi (rede local) ──►  Celular: página em tela cheia
  métricas · consumo das IAs · abre apps                   painel · IAs · botões de apps
```

1. Você instala o **agente** no computador. Ele inicia sozinho junto com o sistema.
2. No computador, abre a **tela de configuração** e escaneia o QR code com o celular.
3. O celular vira o painel.

---

## Instalação no macOS

**1. Instale o git** (se ainda não tiver). Abra o **Terminal** e rode:

```bash
xcode-select --install
```

Se aparecer "already installed", está pronto.

**2. Baixe e instale o PhoneDeck:**

```bash
git clone https://github.com/gdcardoso/phonedeck.git
cd phonedeck
./scripts/install.sh
```

O instalador pergunta se pode instalar o [uv](https://docs.astral.sh/uv), que baixa o Python e as dependências. Responda **S**.

**3. Pronto.** A tela de configuração abre sozinha no navegador. Se não abrir, acesse **http://127.0.0.1:8765/setup**.

Na primeira vez, o macOS pode perguntar se o Python pode **aceitar conexões de entrada**. Clique em **Permitir**, senão o celular não consegue se conectar.

---

## Instalação no Windows

**1. Instale o git** (se ainda não tiver). Abra o **PowerShell** e rode:

```powershell
winget install --id Git.Git -e
```

Feche e abra o PowerShell de novo depois de instalar.

**2. Baixe e instale o PhoneDeck:**

```powershell
git clone https://github.com/gdcardoso/phonedeck.git
cd phonedeck
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
```

O instalador pergunta se pode instalar o [uv](https://docs.astral.sh/uv). Responda **S**.

**3. Libere o firewall.** O Windows bloqueia conexões vindas do celular. Faça uma destas opções:

- Quando aparecer o aviso do **Firewall do Windows**, marque **Redes privadas** e clique em **Permitir acesso**; ou
- Rode o instalador num PowerShell **como administrador** (clique com o botão direito → "Executar como administrador"). Ele cria a regra de firewall sozinho.

Confira também se o seu Wi-Fi está como **rede privada**: Configurações → Rede e Internet → Wi-Fi → (sua rede) → **Rede privada**.

**4. Pronto.** A tela de configuração abre no navegador. Se não abrir, acesse **http://127.0.0.1:8765/setup**.

O agente roda em segundo plano, sem janela, e inicia sozinho quando você entra no Windows (Agendador de Tarefas, tarefa "PhoneDeck").

---

## Instalação no Linux

**1. Instale o git e o curl** (se ainda não tiver):

```bash
# Ubuntu / Debian
sudo apt install -y git curl

# Fedora
sudo dnf install -y git curl

# Arch
sudo pacman -S --needed git curl
```

**2. Baixe e instale o PhoneDeck:**

```bash
git clone https://github.com/gdcardoso/phonedeck.git
cd phonedeck
./scripts/install.sh
```

O instalador pergunta se pode instalar o [uv](https://docs.astral.sh/uv). Responda **S**.

**3. Libere o firewall** (só se ele estiver ativo):

```bash
# Ubuntu (ufw)
sudo ufw allow 8765/tcp

# Fedora (firewalld)
sudo firewall-cmd --add-port=8765/tcp --permanent && sudo firewall-cmd --reload
```

**4. Pronto.** A tela de configuração abre no navegador. Se não abrir, acesse **http://127.0.0.1:8765/setup**.

O agente roda como serviço do usuário no systemd e inicia junto com a sua sessão. Para ver os logs: `journalctl --user -u phonedeck -f`.

---

## Configurar

Na tela de configuração (**http://127.0.0.1:8765/setup**, só abre no próprio computador):

**Conectar o celular**
QR code para parear. O botão **Gerar novo código** desconecta todos os celulares pareados, caso você queira revogar o acesso.

**IAs**
As contas instaladas aparecem sozinhas, com o e-mail de cada uma. Para cada conta você escolhe:

- se ela aparece no celular (botão liga/desliga);
- o nome no painel;
- a **conta**: o e-mail detectado, ou digite se não for detectado;
- o grupo: **Trabalho** ou **Pessoal**.

**Limites de uso (janelas de 5h e semanal)**
O painel mostra quanto de cada janela já foi usado e em quanto tempo ela renova.

- **Codex**: automático. O Codex grava os limites nos próprios logs.
- **Claude**: marque **Mostrar limites (5h e semana)** na conta. O Claude Code só entrega esses números para a [status line](https://code.claude.com/docs/en/statusline), então o PhoneDeck instala um pequeno script de status line que grava os limites e **repassa para a sua status line atual**: ela continua aparecendo igual. Um backup do `settings.json` fica em `settings.json.phonedeck-bak`, e desmarcar a opção (ou desinstalar o PhoneDeck) restaura a configuração original.
- Os números do Claude atualizam enquanto houver uma sessão do Claude Code aberta; sem sessão, o painel mostra o último valor conhecido. Só existem em planos Pro, Max e Ultra.

Usa mais de uma conta do Claude? Cada conta fica em uma pasta própria (por exemplo, `CLAUDE_CONFIG_DIR=~/.claude-trabalho`). Pastas que começam com `~/.claude-` são encontradas sozinhas. Para outras, use **Adicionar conta manualmente** e informe a pasta.

**Apps**
Na primeira execução entram os apps comuns que estiverem instalados (terminais, VS Code, Cursor, Chrome, Slack…). Use a busca para adicionar outros, renomeie, reordene com as setas e, se quiser, passe argumentos (ex.: `--incognito` para abrir o Chrome em janela anônima).

As alterações salvam sozinhas e chegam ao celular na hora.

---

## Configurar o celular

1. Conecte o celular ao **mesmo Wi-Fi** do computador.
2. Escaneie o QR code da tela de configuração com a câmera do celular.
3. Abra o link no **Google Chrome**. O navegador embutido do leitor de QR às vezes bloqueia a tela cheia.
4. Toque em **Tela cheia** na barra lateral.
5. Deixe o celular **deitado** (na horizontal). Se o painel aparecer de cabeça para baixo, **toque no relógio** para girar.

Dicas para Android:

- **Tela sempre ligada**: Configurações → Sobre o telefone → toque 7× em "Número da versão" (na Xiaomi, "Versão do MIUI") para liberar as opções de desenvolvedor. Depois ative **Opções do desenvolvedor → Permanecer ativo**. A tela fica ligada enquanto o celular estiver carregando.
- **Sem barra de navegação**: ative a navegação por **gestos em tela cheia** nas configurações de tela.
- **Atalho**: no Chrome, menu ⋮ → **Adicionar à tela inicial**.

---

## Uso no dia a dia

| Quero… | Como |
|---|---|
| Abrir a configuração | http://127.0.0.1:8765/setup |
| Mudei de rede Wi-Fi | O IP do computador muda: escaneie o QR de novo (o código continua o mesmo) |
| Atualizar o PhoneDeck | `git pull` e rode o instalador de novo |
| Rodar sem início automático | `uv run phonedeck` (para com Ctrl+C) |
| Usar outra porta | `uv run phonedeck --port 8791` e rode o instalador de novo |
| Remover o início automático | macOS/Linux: `./scripts/install.sh --uninstall` · Windows: `install.ps1 -Uninstall` |

Onde ficam as suas configurações (fora do repositório):

| macOS e Linux | Windows |
|---|---|
| `~/.config/phonedeck/` | `%APPDATA%\PhoneDeck\` |

---

## Problemas comuns

**O celular mostra "página inacessível"**

- Celular e computador estão no mesmo Wi-Fi? Desligue os dados móveis do celular para testar.
- O endereço começa com `http://` (sem "s") e termina com `:8765`?
- O firewall está liberado? Veja o passo de firewall do seu sistema.
- Redes de visitantes ("guest") e algumas redes corporativas isolam os aparelhos entre si. Nesses casos não funciona.

**`http://localhost:8765/setup` mostra outra coisa ou erro 404**
Outro programa está usando a porta 8765. Use **http://127.0.0.1:8765/setup** ou troque a porta (veja "Usar outra porta").

**O painel não carrega no navegador da Xiaomi (Mi Browser)**
Recarregue a página. Se continuar, abra o link no Google Chrome.

**A GPU aparece como "Não disponível"**
A leitura de GPU funciona em Apple Silicon (macOS), NVIDIA (Windows e Linux, com `nvidia-smi`) e AMD (Linux). Em outras placas o card fica sem leitura.

**Logs**

- macOS: `~/Library/Logs/phonedeck.log`
- Linux: `journalctl --user -u phonedeck -f`
- Windows: `%APPDATA%\PhoneDeck\phonedeck.log`

---

## Segurança

- O celular precisa do código do QR (token) para receber qualquer dado.
- O celular só envia o **id** de um app já configurado; nunca comandos.
- A tela de configuração só responde no próprio computador e exige um cabeçalho próprio, então sites abertos no seu navegador não conseguem alterá-la.
- A conexão com o celular **não é criptografada** (HTTP na rede local). Em Wi-Fi público, alguém na mesma rede poderia ver o painel; prefira redes de confiança.

---

## Para desenvolvedores

```bash
uv sync
uv run phonedeck          # roda em primeiro plano
```

**Adicionar outra IA**

1. Crie `phonedeck/ai/<tipo>.py` com uma classe herdando de `Provider` (veja `claude.py` e `codex.py`). Ela lê os arquivos locais e gera `UsageEvent`.
2. Registre em `PROVIDERS` e, para detectar sozinho, em `_candidates()` (`phonedeck/ai/__init__.py`).

**Estrutura**

```
phonedeck/
  __main__.py      inicialização
  server.py        painel (WebSocket), tela de configuração e API
  config.py        configuração do usuário (JSON) e token
  metrics.py       métricas do sistema (psutil)
  launcher.py      apps configurados e inventário de apps instalados
  ai/              leitores de consumo (claude, codex) e descoberta de contas
  statusline.py    status line do Claude Code que captura os limites de 5h e 7 dias
  platforms/       macos.py, windows.py, linux.py e catalog.py (apps sugeridos)
  web/             painel do celular (index.html, app.js, style.css) e configuração (setup.*)
scripts/
  install.sh       instalador macOS e Linux
  install.ps1      instalador Windows
```

**Por sistema**

| | macOS | Windows | Linux |
|---|---|---|---|
| GPU | Apple Silicon (ioreg) | NVIDIA (nvidia-smi) | NVIDIA ou AMD |
| Apps | `.app` em /Applications | Menu Iniciar e Microsoft Store | atalhos `.desktop` (inclui Flatpak e Snap) |
| Início automático | launchd | Agendador de Tarefas | systemd (usuário) |
