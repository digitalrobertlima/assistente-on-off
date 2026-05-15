import os
import sys
import time
import queue
import json
import re
import wave
import requests
import logging
import numpy as np
import sounddevice as sd
import soundfile as sf
from faster_whisper import WhisperModel
from rapidfuzz import process
from piper import PiperVoice
from src.config import settings as config
from src.hardware.manager import HardwareManager

# Configuração de Logging para Produção
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.FileHandler("mesa_system.log", encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger("MESA")

audio_queue = queue.Queue()

# ==========================================
# FUNÇÕES CORE
# ==========================================

def audio_callback(indata, frames, time_info, status):
    if status:
        pass
    audio_queue.put(indata.copy())

def enviar_para_cerebro(transcricao: str) -> list:
    lista_dispositivos = ", ".join(config.DISPOSITIVOS_CONHECIDOS)
    
    system_prompt = (
        "Você é o sistema M.E.S.A., um assistente residencial de IA. "
        "O usuário pedirá para ligar/desligar dispositivos. Retorne uma LISTA de objetos JSON puros.\n"
        f"DISPOSITIVOS DISPONÍVEIS: {lista_dispositivos}.\n"
        "REGRAS IMPORTANTES:\n"
        "- O campo 'alvo' DEVE ser EXATAMENTE um dos dispositivos da lista acima. Adapte o que o usuário pedir para a lista.\n"
        "- Se o usuário falar 'luz do quarto hobbit', entenda como 'quarto robert'.\n"
        "- Se o usuário pedir para ligar 2 coisas, retorne 2 objetos na lista.\n"
        "- Se for apenas conversa, retorne []\n"
        "Exemplo: [{\"alvo\": \"quarto robert\", \"acao\": \"off\", \"resposta\": \"Luz do quarto desligada.\"}, {\"alvo\": \"ventilador\", \"acao\": \"on\", \"resposta\": \"Ventilador ligado.\"}]\n\n"
    )
    
    prompt_completo = f"{system_prompt}Usuário: {transcricao}\nAssistente: ["
    
    payload = {
        "prompt": prompt_completo,
        "max_context_length": 2048,
        "max_length": 200,
        "temperature": 0.1,
        "stop_sequence": ["]"]
    }

    try:
        response = requests.post(config.KOBOLD_API_URL, json=payload, timeout=60)
        response.raise_for_status()
        resultado = response.json()["results"][0]["text"]
        return parse_json(f"[{resultado}]")
    except requests.exceptions.RequestException as e:
        logger.error(f"Erro de conexão com o Cérebro (Kobold): {e}")
        return []

def parse_json(texto_bruto: str) -> list:
    match = re.search(r'\[.*?\]', texto_bruto, re.DOTALL)
    if not match:
        return []
    json_str = match.group(0)
    try:
        dados = json.loads(json_str)
        if isinstance(dados, list):
            return dados
        return []
    except json.JSONDecodeError:
        logger.warning("A IA gerou um JSON inválido.")
        return []

def executar_hardware(hw_manager, alvo: str, acao: str):
    melhor_match = process.extractOne(alvo, config.DISPOSITIVOS_CONHECIDOS)
    
    if melhor_match and melhor_match[1] >= config.FUZZY_THRESHOLD:
        dispositivo_validado = melhor_match[0]
        logger.info(f"Ação confirmada: {dispositivo_validado.upper()} -> {acao.upper()} (Score: {melhor_match[1]:.1f})")
        
        # --- REDUNDÂNCIA IMPLEMENTADA AQUI ---
        for tentativa in range(config.HARDWARE_RETRIES):
            logger.info(f"Disparando sinal físico ({tentativa + 1}/{config.HARDWARE_RETRIES})...")
            try:
                # Chamada direta via objeto em memória (Performance Máxima)
                hw_manager.executar_acao(dispositivo_validado, acao)
                time.sleep(config.HARDWARE_RETRY_DELAY) 
            except Exception as e:
                logger.error(f"Erro no disparo {tentativa + 1}: {e}")
    else:
        logger.warning(f"Dispositivo '{alvo}' desconhecido na lista. Ignorando.")

def falar(texto: str, voz_piper):
    if not texto:
        return

    logger.info(f"Voz M.E.S.A.: {texto}")
    texto_limpo = texto.replace('"', '').replace('*', '')
    audio_file = config.TEMP_AUDIO_FILE
    
    try:
        # Abrimos o arquivo wave explicitamente para passar o objeto handle ao Piper
        with wave.open(audio_file, "wb") as wav_file:
            voz_piper.synthesize_wav(texto_limpo, wav_file)
            
        dados_audio, taxa_amostragem = sf.read(audio_file)
        sd.play(dados_audio, taxa_amostragem)
        sd.wait()
        
    except Exception as e:
        logger.exception(f"Falha na reprodução de áudio: {e}")
    finally:
        with audio_queue.mutex:
            audio_queue.queue.clear()

def carregar_piper():
    logger.info(f"Carregando motor de voz Piper em: {config.PIPER_MODEL_PATH}")
    if not os.path.exists(config.PIPER_MODEL_PATH):
        logger.critical(f"Modelo Piper não encontrado em: {config.PIPER_MODEL_PATH}")
        sys.exit(1)
    return PiperVoice.load(config.PIPER_MODEL_PATH)

# ==========================================
# LOOP PRINCIPAL DO SISTEMA
# ==========================================

def iniciar_sistema():
    logger.info("Inicializando M.E.S.A. v6.4...")
    
    hw_manager = HardwareManager()
    voz_piper = carregar_piper()
    logger.info("Carregando modelo Whisper...")
    whisper = WhisperModel(config.WHISPER_MODEL_SIZE, device="cpu", compute_type=config.WHISPER_COMPUTE_TYPE)
    
    logger.info("Sistema M.E.S.A. online e escutando!")
    
    gravando = False
    buffer_audio = []
    silencio_start_time = None

    stream = sd.InputStream(
        samplerate=config.SAMPLE_RATE,
        channels=config.CHANNELS,
        blocksize=config.BLOCK_SIZE,
        dtype='float32',
        callback=audio_callback
    )

    try:
        with stream:
            while True:
                bloco = audio_queue.get()
                volume_atual = np.sqrt(np.mean(bloco**2))
                is_falando = volume_atual > config.VOLUME_THRESHOLD

                if is_falando:
                    if not gravando:
                        print("\n[ Capturando áudio... ]")
                        gravando = True
                    buffer_audio.append(bloco)
                    silencio_start_time = None
                elif gravando:
                    buffer_audio.append(bloco)
                    if silencio_start_time is None:
                        silencio_start_time = time.time()
                    
                    if (time.time() - silencio_start_time) > config.SILENCE_DURATION_SEC:
                        gravando = False
                        print("[ Processando fala... ]")
                        
                        audio_processado = np.concatenate(buffer_audio).flatten()
                        buffer_audio.clear()
                        silencio_start_time = None
                        
                        segmentos, _ = whisper.transcribe(audio_processado, beam_size=1, language="pt")
                        texto_transcrito = " ".join([segmento.text for segmento in segmentos]).strip()
                        
                        if texto_transcrito:
                            logger.info(f"Usuário: {texto_transcrito}")
                            comandos_lista = enviar_para_cerebro(texto_transcrito)
                            
                            if comandos_lista:
                                texto_falado = ""
                                for comando in comandos_lista:
                                    alvo = comando.get("alvo")
                                    acao = comando.get("acao")
                                    resposta = comando.get("resposta", "")
                                    
                                    if alvo and acao:
                                        executar_hardware(hw_manager, alvo, acao)
                                    if resposta:
                                        texto_falado += resposta + " "
                                
                                if texto_falado.strip():
                                    falar(texto_falado.strip(), voz_piper)
                            else:
                                logger.info("Nenhum comando reconhecido no contexto.")
                        
                        logger.info("Aguardando novos comandos...")
                        with audio_queue.mutex:
                            audio_queue.queue.clear()
                        
                time.sleep(0.001)

    except KeyboardInterrupt:
        logger.info("Sinal de interrupção recebido. Desligando M.E.S.A. com segurança...")
    finally:
        #if os.path.exists(config.TEMP_AUDIO_FILE):
            #try: os.remove(config.TEMP_AUDIO_FILE)
            #except Exception as e:
                #logger.error(f"Erro ao remover arquivo temporário: {e}")
        logger.info("Sistema encerrado.")

if __name__ == "__main__":
    iniciar_sistema()