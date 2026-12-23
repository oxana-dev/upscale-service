import threading

import cv2
from cv2 import dnn_superres

_scaler = None
_lock = threading.Lock()


def _get_scaler(model_path: str = 'EDSR_x2.pb') -> "dnn_superres.DnnSuperResImpl":
    """Create the DnnSuperRes object once and reuse it (thread-safe)."""
    global _scaler
    if _scaler is None:
        with _lock:
            if _scaler is None:
                scaler = dnn_superres.DnnSuperResImpl_create()
                scaler.readModel(model_path)
                scaler.setModel("edsr", 2)
                _scaler = scaler
    return _scaler


def upscale(input_path: str, output_path: str, model_path: str = 'EDSR_x2.pb') -> None:
    """
    :param input_path: path to the input image
    :param output_path: path to the output image
    :param model_path: path to the EDSR model (.pb)
    :return:
    """

    scaler = _get_scaler(model_path)
    image = cv2.imread(input_path)
    result = scaler.upsample(image)
    cv2.imwrite(output_path, result)


def example():
    upscale('lama_300px.png', 'lama_600px.png')


if __name__ == '__main__':
    example()