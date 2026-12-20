from io import BytesIO

import cv2
import numpy as np
from PIL import Image, ImageOps


def preprocess_image_for_ocr(image_bytes: bytes) -> np.ndarray:
    """Apply EXIF orientation fix, grayscale conversion, light denoise, deskew, and contrast boost."""
    with Image.open(BytesIO(image_bytes)) as pil_img:
        oriented = ImageOps.exif_transpose(pil_img).convert("RGB")
        rgb = np.array(oriented)

    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    denoised = cv2.fastNlMeansDenoising(gray, h=10)
    deskewed = _deskew_small_angle(denoised)
    # Adaptive threshold produces crisp dark text on uneven phone lighting.
    enhanced = cv2.adaptiveThreshold(
        deskewed,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        31,
        11,
    )
    return enhanced


def _deskew_small_angle(gray: np.ndarray) -> np.ndarray:
    inverted = cv2.bitwise_not(gray)
    _, thresh = cv2.threshold(inverted, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    coords = np.column_stack(np.where(thresh > 0))
    if coords.shape[0] < 50:
        return gray

    angle = cv2.minAreaRect(coords)[-1]
    if angle < -45:
        angle = -(90 + angle)
    elif angle > 45:
        angle = 90 - angle
    else:
        angle = -angle

    # Skip tiny jitter and avoid wild 90-degree flips on sparse layouts.
    if abs(angle) < 0.5 or abs(angle) > 25.0:
        return gray

    h, w = gray.shape[:2]
    center = (w // 2, h // 2)
    matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
    return cv2.warpAffine(
        gray,
        matrix,
        (w, h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )
