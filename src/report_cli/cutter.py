import cv2
import numpy as np


def cut_title(img, dark_ratio_threshold=0.5, search_range=500, min_title_height=10):
    """从图片中裁剪标题区域

    Args:
        img: 图片数组（BGR）
        dark_ratio_threshold: 深色像素占比阈值，用于判断是否为分隔线
        search_range: 从顶部搜索分隔线的像素范围
        min_title_height: 标题区域最小高度，低于此值视为检测失败
    """
    if img is None:
        return None

    try:
        if len(img.shape) != 3 or img.shape[2] != 3:
            return None

        height, width = img.shape[:2]
        if height < min_title_height or width < 10:
            return None

        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

        top_height = min(search_range, height)
        gray_top = gray[:top_height]
        dark_ratio = np.sum(gray_top < 128, axis=1) / width

        title_bottom = None
        for y in range(5, top_height):
            if dark_ratio[y] > dark_ratio_threshold:
                title_bottom = y
                break

        if title_bottom is None:
            edges = cv2.Canny(gray, 50, 150, apertureSize=3)
            lines = cv2.HoughLinesP(edges, rho=1, theta=np.pi / 180,
                                    threshold=30, minLineLength=width * 0.3, maxLineGap=20)
            y_coords = []
            if lines is not None:
                for line in lines:
                    x1, y1, x2, y2 = line[0] if line.ndim > 1 else line
                    if abs(y1 - y2) <= 5:
                        y_coords.append(y1)
            y_coords = sorted(set(y for y in y_coords if y > 20 and y < height - 50))
            if y_coords:
                title_bottom = y_coords[0]

        if title_bottom is None or title_bottom < min_title_height:
            return None

        title_img = img[0:title_bottom, 0:width]

        gray_crop = cv2.cvtColor(title_img, cv2.COLOR_BGR2GRAY)
        _, binary = cv2.threshold(gray_crop, 240, 255, cv2.THRESH_BINARY_INV)
        x_min, y_min, w, h = cv2.boundingRect(binary)
        if w > 0 and h > 0:
            title_img = title_img[y_min:y_min + h, x_min:x_min + w]

        return title_img
    except Exception:
        return None
