import tinytuya
import logging
from src.config import settings as config

logger = logging.getLogger("MESA.Hardware")

class HardwareManager:
    """
    Gerencia a comunicação com os dispositivos de hardware da residência.
    Encapsula a lógica de controle de dispositivos Tuya e validação de alvos.
    """
    
    def __init__(self):
        self.devices_config = config.HARDWARE_DEVICES
        logger.info(f"HardwareManager inicializado com {len(self.devices_config)} dispositivos.")

    def _get_device_connection(self, device_info):
        """Cria e retorna uma instância de conexão com o dispositivo Tuya."""
        try:
            device = tinytuya.Device(
                device_info['id'], 
                device_info['ip'], 
                device_info['key']
            )
            device.set_version(device_info['ver'])
            device.set_socketRetryLimit(1) 
            device.set_socketTimeout(2)
            return device
        except Exception as e:
            logger.error(f"Erro ao criar conexão com dispositivo {device_info['nome']}: {e}")
            return None

    def executar_acao(self, alvo_digitado: str, acao: str):
        """
        Executa a ação solicitada em todos os dispositivos que correspondam ao alvo.
        :param alvo_digitado: Nome do dispositivo ou parte dele.
        :param acao: 'on', 'off' ou 'toggle'
        """
        alvo_norm = alvo_digitado.lower().strip()
        alvos_finais = []

        # --- INTELIGÊNCIA de COMANDO GLOBAL ---
        if alvo_norm == "todos":
            alvos_finais = self.devices_config
            nome_exibicao = "SISTEMA COMPLsunsetO (TODOS)"
        elif not alvo_norm:
            alvos_finais = self.devices_config
            nome_exibicao = "TODOS OS DISPOSITIVOS"
        else:
            for dev in self.devices_config:
                if alvo_norm in dev['nome'].lower():
                    alvos_finais.append(dev)
            nome_exibicao = alvo_norm.upper()

        if not alvos_finais:
            logger.warning(f"Nenhum dispositivo correspondente encontrado para '{alvo_digitado}'.")
            return False

        logger.info(f"Executando Hardware -> Alvo: [{nome_exibicao}] | Ação: [{acao.upper()}]")

        import concurrent.futures

        def disparar_dispositivo(dev):
            try:
                device = self._get_device_connection(dev)
                if not device: return False
                dps_index = dev['dps']
                if acao == "on":
                    device.set_value(dps_index, True)
                    logger.info(f" {dev['nome']} -> LIGADO")
                elif acao == "off":
                    device.set_value(dps_index, False)
                    logger.info(f" {dev['nome']} -> DESLIGADO")
                elif acao == "toggle":
                    status = device.status()
                    if status and 'dps' in status and dps_index in status['dps']:
                        novo_estado = not status['dps'][dps_index]
                        device.set_value(dps_index, novo_estado)
                        logger.info(f" {dev['nome']} -> {'LIGADO' if novo_estado else 'DESLIGADO'} (Toggle)")
                    else: return False
                return True
            except Exception as e:
                logger.error(f" Falha em {dev['nome']}: {e}")
                return False

        # Execução paralela para eliminar a latência de rede
        with concurrent.futures.ThreadPoolExecutor() as executor:
            results = list(executor.map(disparar_dispositivo, alvos_finais))
        
        return any(results)

# Mantém a compatibilidade caso o script seja chamado via CLI por algum motivo
if __name__ == "__main__":
    import sys
    # Simula o comportamento original para testes rápidos via terminal
    args = sys.argv[1:]
    action = "toggle"
    if args and args[-1].lower() in ["on", "off", "toggle"]:
        action = args.pop().lower()
    
    target = " ".join(args)
    manager = HardwareManager()
    manager.executar_acao(target, action)
