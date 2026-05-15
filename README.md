# 🎙️ M.E.S.A. v6.4 (Modular Electronic Smart Assistant)

**M.E.S.A.** é um ecossistema de assistência residencial de última geração que integra Processamento de Linguagem Natural (NLP), Reconhecimento de Voz em tempo real e controle de hardware via protocolo Tuya. O sistema foi projetado sob os pilares de **baixa latência, alta resiliência e total separação de segredos**.

---

## 🚀 Arquitetura do Sistema

O software foi refatorado para seguir o padrão de **Separação de Responsabilidades (SoC)**, dividindo-se em três camadas principais:

### 1. Core (`src.core.main`)
O coração do sistema. Gerencia o loop de eventos:
- **Captura de Áudio**: Monitoramento de volume via `sounddevice`.
- **Transcrição**: Conversão de fala em texto utilizando `faster-whisper` (modelo *small*).
- **Inteligência (Cérebro)**: Interface via API com KoboldAI para interpretação de intenções e geração de JSON de comando.
- **Síntese de Voz**: Resposta sonora humana via `piper-tts`.

### 2. Hardware Manager (`src.hardware.manager`)
Camada de abstração para controle físico:
- **Protocolo Tuya**: Comunicação direta via `tinytuya`.
- **Resiliência**: Implementação de redundância (multi-disparos) para garantir a execução do comando em redes instáveis.
- **Validação Fuzzy**: Utilização de `rapidfuzz` para que o sistema entenda "quarto do robô" como "QUARTO ROBERT".

### 3. Configurações (`src.config.settings`)
Camada de persistência e ambiente:
- **`.env`**: Variáveis de ambiente para segredos e parâmetros de performance.
- **`devices.json`**: Banco de dados estruturado de IDs, IPs e Keys dos dispositivos.

---

## 🛠️ Fluxo de Execução (Data Pipeline)

`Voz Humana` $\rightarrow$ `Audio Buffer` $\rightarrow$ `Faster-Whisper` $\rightarrow$ `Texto` $\rightarrow$ `KoboldAI (JSON)` $\rightarrow$ `HardwareManager` $\rightarrow$ `Tuya Device` $\rightarrow$ `Piper TTS` $\rightarrow$ `Resposta Sonora`

---

## 📦 Instalação e Setup

### Pré-requisitos
- Python 3.10+
- Dispositivos Tuya com Local Key habilitada.
- Modelos do Piper instalados em `models/piper/`.

### Passo a Passo
1. **Clonar o repositório:**
   ```bash
   git clone https://github.com/seu-usuario/assistente-on-off.git
   cd assistente-on-off
   ```

2. **Configurar ambiente virtual:**
   ```bash
   python -m venv venv
   ./venv/Scripts/activate
   pip install -r requirements.txt
   ```

3. **Configurar Variáveis de Ambiente:**
   Crie um arquivo `.env` na raiz seguindo o modelo de configurações de áudio e URLs de API.

4. **Configurar Hardware:**
   Edite o arquivo `devices.json` com as credenciais dos seus dispositivos:
   ```json
   [
     {"nome": "NOME_DO_SALA", "id": "id_dispositivo", "ip": "192.168.x.x", "key": "chave_local", "ver": 3.5, "dps": "20"}
   ]
   ```

### Execução
O sistema deve ser executado como um módulo a partir da raiz:
```bash
python -m src.core.main
```

---

## 🛡️ Segurança e Produção

- **Zero Hardcoding**: Nenhuma credencial de hardware ou URL de API está exposta no código fonte.
- **Log System**: Todas as operações, falhas de conexão e ações de hardware são registradas em `mesa_system.log`.
- **GitIgnore**: Binários de modelos (`.onnx`) e arquivos sensíveis (`.env`) são automaticamente ignorados para evitar vazamentos de dados.

---
**Desenvolvido sob a supervisão de Engenharia de Software Sênior (M.E.S.A. System).**
