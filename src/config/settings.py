import os
import json
from pathlib import Path
from dotenv import load_dotenv

# Carrega as variáveis do arquivo .env
load_dotenv()

# Caminhos Base
# Sobe dois níveis: de src/config/settings.py para a raiz do projeto
BASE_DIR = Path(__file__).resolve().parent.parent.parent

# --- Configurações de Áudio ---
SAMPLE_RATE = int(os.getenv("SAMPLE_RATE", 16000))
CHANNELS = int(os.getenv("CHANNELS", 1))
BLOCK_SIZE = int(os.getenv("BLOCK_SIZE", 1024))
VOLUME_THRESHOLD = float(os.getenv("VOLUME_THRESHOLD", 0.02))
SILENCE_DURATION_SEC = float(os.getenv("SILENCE_DURATION_SEC", 1.5))

# --- Configurações de IA (Whisper & Cérebro) ---
WHISPER_MODEL_SIZE = os.getenv("WHISPER_MODEL_SIZE", "small")
WHISPER_COMPUTE_TYPE = os.getenv("WHISPER_COMPUTE_TYPE", "int8")
KOBOLD_API_URL = os.getenv("KOBOLD_API_URL", "http://localhost:5001/api/v1/generate")

# --- Configurações de Voz (Piper) ---
# Resolve o caminho para ser absoluto, evitando erros de "arquivo não encontrado"
PIPER_MODEL_PATH = str(BASE_DIR / os.getenv("PIPER_MODEL_PATH", "modelos_piper/pt_BR-cadu-medium.onnx"))

# --- Lógica de Domótica ---
# Converte a string do .env em lista de Python
DISPOSITIVOS_CONHECIDOS = os.getenv("DISPOSITIVOS_CONHECIDOS", "ventilador,quarto robert,quarto juliana,corredor,escada,garagem,varanda").split(", ")
# Caso o split por ", " falhe devido a formatação no .env, fazemos um fallback simples
if len(DISPOSITIVOS_CONHECIDOS) == 1 and "," in DISPOSITIVOS_CONHECIDOS[0]:
    DISPOSITIVOS_CONHECIDOS = DISPOSITIVOS_CONHECIDOS[0].split(",")

FUZZY_THRESHOLD = float(os.getenv("FUZZY_THRESHOLD", 70.0))
HARDWARE_RETRIES = int(os.getenv("HARDWARE_RETRIES", 4))
HARDWARE_RETRY_DELAY = float(os.getenv("HARDWARE_RETRY_DELAY", 0.4))

# Arquivos Temporários
TEMP_AUDIO_FILE = "resposta_mesa_temp.wav"

# --- Banco de Dados de Hardware (JSON) ---
# Carrega os dispositivos do arquivo devices.json
def load_hardware_devices():
    devices_path = BASE_DIR / "devices.json"
    try:
        with open(devices_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(f"Erro ao carregar devices.json: {e}")
        return []

HARDWARE_DEVICES = load_hardware_devices()
