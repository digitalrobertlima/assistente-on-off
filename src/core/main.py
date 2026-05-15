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

# Fila para processamento de áudio
audio_queue = queue.Queue()

def audio_callback(indata, frames, time_info, status):
    if status:
        logger.warning(f"Erro no stream de áudio: {status}")
    audio_queue.put(indata.copy())

def parse_json(texto_bruto: str) -> list:
    # Tenta encontrar o primeiro '[' e o último ']' para extrair a lista,
    # ignorando qualquer lixo que a IA coloque antes ou depois (como "Output: ..." ou "ERRO")
    start = texto_bruto.find('[')
    end = texto_bruto.rfind(']')
    
    if start == -1 or end == -1:
        return []
        
    json_str = texto_bruto[start:end+1]
    try:
        dados = json.loads(json_str)
        if isinstance(dados, list):
            return dados
        return []
    except json.JSONDecodeError:
        logger.warning(f"Falha ao decodificar JSON extraído: {json_str}")
        return []

def enviar_para_cerebro(transcricao: str) -> list:
    lista_dispositivos = ", ".join(config.DISPOSITIVOS_CONHECIDOS)
    
    system_prompt = (
        "Você é o motor de decisão JSON do sistema M.E.S.A. Sua única função é converter fala em JSON.\n"
        "Instrução Absoluta: Retorne APENAS a lista JSON. Proibido qualquer texto fora do JSON.\n"
        f"DISPOSITIVOS: {lista_dispositivos}, TODOS.\n\n"
        "SISTEMA de PRIORIDADE e LÓGICA:\n"
        "1. GLOBAL TOTAL: (Tudo/Casa Toda) $\rightarrow$ Use UNICAMENTE alvo 'TODOS'.\n"
        "2. GLOBAL COM EXCEÇÃO: (Tudo menos X / Apaga tudo deixa Y) $\rightarrow$ É PROIBIDO usar 'TODOS'. Você DEVE listar cada dispositivo da lista que deve ser alterado, UM POR UM.\n"
        "3. INDIVIDUAL: Use o nome exato do dispositivo.\n"
        "4. CONVERSA: [{\"alvo\": \"CONVERSA\", \"acao\": \"none\", \"resposta\": \"...\"}]\n"
        "5. RUÍDO: []\n\n"
        "Exemplo de Exceção: 'Apaga tudo menos ventilador' $\rightarrow$ [{\"alvo\": \"garagem\", \"acao\": \"off\", \"resposta\": \"...\"}, {\"alvo\": \"corredor\", \"acao\": \"off\", \"resposta\": \"...\"}, ... (todos os outros)]\n"
        "Exemplo Global: 'Liga tudo' $\rightarrow$ [{\"alvo\": \"TODOS\", \"acao\": \"on\", \"resposta\": \"Tudo ligado!\"}]\n\n"
    )
    
    prompt_completo = f"{system_prompt}Usuário: {transcricao}\nAssistente: ["
    
    payload = {
        "prompt": prompt_completo,
        "max_context_length": 2048,
        "max_length": 250, # Reduzido drasticamente para evitar que a IA liste tudo e trave o sistema
        "temperature": 0.1,
        "stop_sequence": ["\n\n", "]", "}]"] # Stop sequences mais agressivas
    }

    try:
        response = requests.post(config.KOBOLD_API_URL, json=payload, timeout=125)
        response.raise_for_status()
        resultado = response.json()["results"][0]["text"].strip()
        
        if not resultado.startswith(" ") and not resultado.startswith("{") and not resultado.startswith("["):
             if "{" in resultado:
                 resultado = resultado[resultado.find("{"):]
             else:
                 return []
                 
        return parse_json(f"[{resultado}]")
    except requests.exceptions.RequestException as e:
        logger.error(f"Erro de conexão com o Cérebro (Kobold): {e}")
        return []

def executar_hardware(hw_manager, alvo: str, acao: str):
    # Normalização agressiva para evitar erros de Case Sensitive
    alvo_norm = alvo.lower().strip()
    
    if alvo_norm == "todos":
        logger.info(f"Ação GLOBAL confirmada: TODOS -> {acao.upper()}")
        for tentativa in range(config.HARDWARE_RETRIES):
            logger.info(f"Disparando sinal físico global ({tentativa + 1}/{config.HARDWARE_RETRIES})...")
            try:
                hw_manager.executar_acao("todos", acao)
                time.sleep(config.HARDWARE_RETRY_DELAY) 
            except Exception as e:
                logger.error(f"Erro no disparo global {tentativa + 1}: {e}")
        return

    # Comparamos alvo_norm (minúsculo) com a lista de conhecidos (também em minúsculo)
    melhor_match = process.extractOne(alvo_norm, [d.lower() for d in config.DISPOSITIVOS_CONHECIDOS])
    
    if melhor_match and melhor_match[1] >= config.FUZZY_THRESHOLD:
        dispositivo_validado = melhor_match[0]
        logger.info(f"Ação confirmada: {dispositivo_validado.upper()} -> {acao.upper()} (Score: {melhor_match[1]:.1f})")
        
        for tentativa in range(config.HARDWARE_RETRIES):
            logger.info(f"Disparando sinal físico ({tentativa + 1}/{config.HARDWARE_RETRIES})...")
            try:
                # Passamos o nome validado original da lista de config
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
        with wave.open(audio_file, "wb") as wav_file:
            voz_piper.synthesize_wav(texto_limpo, wav_file)
            
        dados_audio, taxa_amostragem = sf.read(audio_file)
        sd.play(dados_audio, taxa_amostragem)
        sd.wait()
        
    except Exception as e:
        logger.exception(f"Falha na reprodução de áudio: {e}")

def carregar_piper():
    logger.info(f"Carregando motor de voz Piper em: {config.PIPER_MODEL_PATH}")
    if not os.path.exists(config.PIPER_MODEL_PATH):
        logger.critical(f"Modelo Piper não encontrado em: {config.PIPER_MODEL_PATH}")
        sys.exit(1)
    return PiperVoice.load(config.PIPER_MODEL_PATH)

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
                        cycle_start_time = time.perf_counter()
                        logger.info("[ Capturando áudio... ]")
                        gravando = True
                    buffer_audio.append(bloco)
                    silencio_start_time = None
                elif gravando:
                    buffer_audio.append(bloco)
                    if silencio_start_time is None:
                        silencio_start_time = time.time()
                    
                    if (time.time() - silencio_start_time) > config.SILENCE_DURATION_SEC:
                        gravando = False
                        logger.info("[ Processando fala... ]")
                        
                        audio_processado = np.concatenate(buffer_audio).flatten()
                        buffer_audio.clear()
                        silencio_start_time = None
                        
                        segmentos, _ = whisper.transcribe(audio_processado, beam_size=1, language="pt")
                        texto_transcrito = " ".join([segmento.text for segmento in segmentos]).strip()
                        
                        if texto_transcrito:
                            WAKE_WORDS = ["mesa", "sistema", "assistente", "lig", "deslig", "acend", "apag"]
                            texto_lower = texto_transcrito.lower()
                            
                            if any(word in texto_lower for word in WAKE_WORDS):
                                logger.info(f"Usuário: {texto_transcrito} [Gatilho Detectado]")
                                comandos_lista = enviar_para_cerebro(texto_transcrito)
                                
                                if comandos_lista:
                                    texto_falado = ""
                                    
                                    # --- DEDUPLICAÇÃO DE INTENÇÃO ---
                                    # Se a IA retornou 'TODOS', ignoramos a lista individual para evitar redundância
                                    possui_global = any(c.get("alvo", "").upper() == "TODOS" for c in comandos_lista)
                                    
                                    for comando in comandos_lista:
                                        alvo = comando.get("alvo", "").upper()
                                        acao = comando.get("acao")
                                        resposta = comando.get("resposta", "")
                                        
                                        if alvo == "TODOS" and possui_global:
                                            executar_hardware(hw_manager, "todos", acao)
                                        elif not possui_global and alvo != "CONVERSA" and acao:
                                            executar_hardware(hw_manager, alvo, acao)
                                        
                                        if resposta:
                                            texto_falado += resposta + " "
                                    
                                    if texto_falado.strip():
                                        falar(texto_falado.strip(), voz_piper)
                                    
                                    cycle_end_time = time.perf_counter()
                                    total_ms = int((cycle_end_time - cycle_start_time) * 1000)
                                    logger.info(f"⏱️ LATÊNCIA TOTAL: {total_ms}ms (da detecção à resposta)")
                                else:
                                    logger.info("Gatilho detectado, mas a IA classificou como irrelevante.")
                            else:
                                logger.info(f"Conversa ignorada (sem gatilho): {texto_transcrito}")
                        
                        logger.info("Aguardando novos comandos...")
                        while not audio_queue.empty():
                            try: audio_queue.get_nowait()
                            except: pass
                        
                time.sleep(0.001)

    except KeyboardInterrupt:
        logger.info("Sinal de interrupção recebido. Desligando M.E.S.A. com segurança...")
    finally:
        logger.info("Sistema encerrado.")

if __name__ == "__main__":
    iniciar_sistema()
