from io import BytesIO

import cv2
import numpy as np
from PIL import Image, ImageOps


def preprocess_image_for_ocr(image_bytes: bytes) -> np.ndarray:
    """Prepare image for neural OCR without destructive binarization."""
    with Image.open(BytesIO(image_bytes)) as pil_img:
        oriented = ImageOps.exif_transpose(pil_img).convert("RGB")
        rgb = np.array(oriented)

    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)

    # Upscale small/low-resolution scans so thin strokes and form labels stay legible.
    h, w = bgr.shape[:2]
    max_dim = max(h, w)
    if max_dim < 1600:
        scale = min(2.5, 1600.0 / max(max_dim, 1))
        bgr = cv2.resize(bgr, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)

    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    bgr = _deskew_small_angle(bgr, gray)

    if gray.std() < 45.0:
        bgr = _apply_clahe(bgr)
    return bgr


def preprocess_variants(image_bytes: bytes) -> list[tuple[str, np.ndarray]]:
    """Return primary enhanced BGR plus an alternate CLAHE contrast variant for multi-pass OCR."""
    enhanced = preprocess_image_for_ocr(image_bytes)
    clahe_variant = _apply_clahe(enhanced)
    return [("enhanced_bgr", enhanced), ("clahe_bgr", clahe_variant)]


def _apply_clahe(bgr: np.ndarray) -> np.ndarray:
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=1.8, tileGridSize=(8, 8))
    lab = cv2.merge((clahe.apply(l_ch), a_ch, b_ch))
    return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)


def _deskew_small_angle(image: np.ndarray, gray: np.ndarray) -> np.ndarray:
    inverted = cv2.bitwise_not(gray)
    _, thresh = cv2.threshold(inverted, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    coords = np.column_stack(np.where(thresh > 0))
    if coords.shape[0] < 50:
        return image

    angle = cv2.minAreaRect(coords)[-1]
    if angle < -45:
        angle = -(90 + angle)
    elif angle > 45:
        angle = 90 - angle
    else:
        angle = -angle

    if abs(angle) < 0.5 or abs(angle) > 25.0:
        return image

    h, w = image.shape[:2]
    matrix = cv2.getRotationMatrix2D((w // 2, h // 2), angle, 1.0)
    return cv2.warpAffine(
        image,
        matrix,
        (w, h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )
