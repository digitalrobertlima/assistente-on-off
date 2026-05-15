# 🎙️ M.E.S.A. v6.4 (Modular Electronic Smart Assistant)

**M.E.S.A.** é um ecossistema de assistência residencial de última geração que integra Processamento de Linguagem Natural (NLP), Reconhecimento de Voz em tempo real e controle de hardware via protocolo Tuya. O sistema foi projetado sob os pilares de **baixa latência, alta resiliência e total separação de segredos**.

---

## 🚀 Arquitetura do Sistema

O software segue o padrão de **Separação de Responsabilidades (SoC)**:

### 1. Core (`src.core.main`)
O centro de orquestração do sistema:
- **Triagem de Intenção (Wake Word)**: Implementação de filtro local que impede o processamento de conversas irrelevantes, disparando a IA apenas quando palavras-gatilho (ex: "mesa", "ligar", "desligar") são detectadas.
- **Transcrição**: Conversão de fala em texto via `faster-whisper`.
- **Motor de Decisão (IA)**: Interface com KoboldAI utilizando *Few-Shot Prompting* para garantir a geração de JSONs precisos e sem alucinações.
- **Síntese de Voz**: Respostas humanas via `piper-tts`.

### 2. Hardware Manager (`src.hardware.manager`)
Camada de abstração para controle físico:
- **Comando Virtual "TODOS"**: Implementação de alvo virtual que permite a execução de ações globais em milissegundos, sem a necessidade de a IA listar cada dispositivo individualmente.
- **Protocolo Tuya**: Comunicação direta via `tinytuya`.
- **Resiliência**: Sistema de redundância com multi-disparos para garantir a estabilidade em redes instáveis.
- **Validação Fuzzy**: Uso de `rapidfuzz` para tolerância a erros de pronúncia.

### 3. Configurações (`src.config.settings`)
Gestão de ambiente:
- **`.env`**: Segredos e parâmetros de performance.
- **`devices.json`**: Banco de dados estruturado de hardware.

---

## 🛠️ Fluxo de Execução (Data Pipeline)

`Voz Humana` $\rightarrow$ `Filtro de Gatilho` $\rightarrow$ `Faster-Whisper` $\rightarrow$ `Motor Decisor (IA)` $\rightarrow$ `HardwareManager` $\rightarrow$ `Tuya Device` $\rightarrow$ `Piper TTS`

---

## 📦 Instalação e Setup

### Pré-requisitos
- Python 3.10+
- Dispositivos Tuya com Local Key.
- Modelos do Piper em `models/piper/`.

### Execução
```bash
python -m src.core.main
```

---

## 🛡️ Segurança e Produção

- **Zero Hardcoding**: Credenciais totalmente externalizadas.
- **Log System**: Registro completo de operações em `mesa_system.log`.
- **GitIgnore**: Proteção de binários e arquivos sensíveis.

---
**Status: Estado da Arte | Versão: 6.4 | Engenharia: Sênior M.E.S.A.**
