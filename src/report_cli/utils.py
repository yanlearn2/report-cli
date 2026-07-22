import os
import glob
import fnmatch
import re
import cv2
import numpy as np


def cv_imread(file_path):
    """支持中文路径的图片读取"""
    try:
        img_array = np.fromfile(file_path, dtype=np.uint8)
        img = cv2.imdecode(img_array, cv2.IMREAD_COLOR)
        if img is None:
            return None
        return img
    except Exception:
        return None


def cv_imwrite(file_path, img):
    """支持中文路径的图片写入"""
    try:
        ext = os.path.splitext(file_path)[1]
        result, img_array = cv2.imencode(ext, img)
        if result:
            with open(file_path, 'wb') as f:
                img_array.tofile(f)
            return True
        return False
    except Exception:
        return False


def _expand_brace_pattern(pattern):
    """展开 brace 模式，如 '*.{png,jpg}' -> ['*.png', '*.jpg']"""
    brace_start = pattern.find('{')
    if brace_start == -1:
        return [pattern]

    brace_end = pattern.find('}', brace_start)
    if brace_end == -1:
        return [pattern]

    prefix = pattern[:brace_start]
    suffix = pattern[brace_end + 1:]
    options = pattern[brace_start + 1:brace_end].split(',')

    result = []
    for option in options:
        result.append(prefix + option + suffix)

    return result


def scan_images(inputs, recursive=False, exclude_patterns=None):
    """扫描输入，支持文件夹/单文件/通配符

    Args:
        inputs: 输入路径列表
        recursive: 是否递归扫描子目录
        exclude_patterns: 排除模式列表，如 ['*_标题.png', 'temp_*']
    """
    image_extensions = ('.png', '.jpg', '.jpeg', '.bmp', '.tiff', '.gif')
    all_images = []

    for input_path in inputs:
        input_path = os.path.abspath(input_path)

        if os.path.isdir(input_path):
            if recursive:
                for root, dirs, files in os.walk(input_path):
                    for filename in files:
                        if filename.lower().endswith(image_extensions):
                            all_images.append(os.path.join(root, filename))
            else:
                for filename in os.listdir(input_path):
                    if filename.lower().endswith(image_extensions):
                        all_images.append(os.path.join(input_path, filename))

        elif os.path.isfile(input_path):
            if input_path.lower().endswith(image_extensions):
                all_images.append(input_path)

        else:
            patterns = _expand_brace_pattern(input_path)
            for pattern in patterns:
                files = glob.glob(pattern, recursive=recursive)
                for f in files:
                    if f.lower().endswith(image_extensions):
                        all_images.append(os.path.abspath(f))

    if exclude_patterns:
        filtered = []
        for img_path in all_images:
            basename = os.path.basename(img_path)
            excluded = False
            for pattern in exclude_patterns:
                if fnmatch.fnmatch(basename, pattern):
                    excluded = True
                    break
            if not excluded:
                filtered.append(img_path)
        all_images = filtered

    return sorted(set(all_images))


WINDOWS_RESERVED_NAMES = {
    'CON', 'PRN', 'AUX', 'NUL',
    'COM1', 'COM2', 'COM3', 'COM4', 'COM5', 'COM6', 'COM7', 'COM8', 'COM9',
    'LPT1', 'LPT2', 'LPT3', 'LPT4', 'LPT5', 'LPT6', 'LPT7', 'LPT8', 'LPT9'
}


def sanitize_filename(name):
    """清理非法文件名字符

    处理：
    - 非法字符：/\\:*?"<>|
    - 控制字符：\\x00-\\x1f
    - Windows保留名：CON, PRN, AUX, NUL, COM1-9, LPT1-9
    - 尾部空格和点（Windows）
    - 空字符串（返回默认名）
    - 超长文件名截断（200字符）
    """
    if not name:
        return "unnamed"

    invalid_chars = '/\\:*?"<>|'
    for ch in invalid_chars:
        name = name.replace(ch, '_')

    name = re.sub(r'[\x00-\x1f]', '_', name)

    name = name.strip()
    name = name.rstrip('. ')

    if len(name) > 200:
        name = name[:200]

    base_name, ext = os.path.splitext(name)
    if base_name.upper() in WINDOWS_RESERVED_NAMES:
        name = f"{base_name}_file{ext}"

    if not name:
        return "unnamed"

    return name


def get_output_path(output_dir, filename):
    """获取输出路径"""
    os.makedirs(output_dir, exist_ok=True)
    return os.path.join(output_dir, filename)
