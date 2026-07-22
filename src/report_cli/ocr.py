import cv2
import numpy as np
import pytesseract


def recognize_text(img, scale=4, lang='chi_sim+eng', psm=7):
    """对图片做OCR识别

    Args:
        img: 图片数组（BGR）
        scale: 放大倍数，提高小图识别率
        lang: Tesseract语言，如 chi_sim+eng
        psm: Tesseract页面分割模式，7=单行文本

    Returns:
        识别的文字（空字符串表示失败）
    """
    if img is None:
        return ""

    h, w = img.shape[:2]
    if h < 5 or w < 5:
        return ""

    try:
        img_big = cv2.resize(img, (w * scale, h * scale), interpolation=cv2.INTER_CUBIC)
        gray_big = cv2.cvtColor(img_big, cv2.COLOR_BGR2GRAY)
        _, binary_big = cv2.threshold(gray_big, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

        config = f'--psm {psm}'
        text = pytesseract.image_to_string(binary_big, lang=lang, config=config)
        return text.strip()
    except pytesseract.TesseractNotFoundError:
        return ""
    except Exception:
        return ""


def set_tesseract_path(path):
    """设置Tesseract可执行文件路径"""
    pytesseract.pytesseract.tesseract_cmd = path


def is_tesseract_available():
    """检查Tesseract是否可用"""
    try:
        pytesseract.get_tesseract_version()
        return True
    except pytesseract.TesseractNotFoundError:
        return False
    except Exception:
        return False
