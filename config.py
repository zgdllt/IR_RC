import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

GPIO_RX = 18
GPIO_TX = 17
LIRC_RX_DEV = '/dev/lirc1'
LIRC_TX_DEV = '/dev/lirc0'

DB_PATH = os.path.join(BASE_DIR, 'data', 'remotes.db')
LIRCD_CONFIGS_DIR = os.path.join(BASE_DIR, 'data', 'lircd_configs')
PRESETS_DIR = os.path.join(BASE_DIR, 'presets')

LEARN_TIMEOUT = 15  # seconds waiting for IR signal
