import importlib.util
import os
import sys

_COMMON_LAYER_PATH = os.path.join(
    os.path.dirname(__file__), "..", "src", "layers", "common", "python"
)
sys.path.insert(0, os.path.abspath(_COMMON_LAYER_PATH))

_FUNCTIONS_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "functions"))


def load_function_module(function_dir_name: str):
    """Carga functions/<function_dir_name>/app.py como módulo, sin necesitar que sea un paquete instalado."""
    module_path = os.path.join(_FUNCTIONS_ROOT, function_dir_name, "app.py")
    spec = importlib.util.spec_from_file_location(f"fn_{function_dir_name}", module_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
