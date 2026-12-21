import sys
from pathlib import Path

# permite importar el paquete fantasma, api y los scripts desde las pruebas
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
