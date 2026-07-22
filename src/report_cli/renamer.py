import os
import shutil
import threading

from .utils import sanitize_filename


class ConflictError(Exception):
    """文件冲突跳过"""


class RenameError(Exception):
    """重命名失败"""


class ConflictStrategy:
    RENAME = 'rename'
    SKIP = 'skip'
    OVERWRITE = 'overwrite'


class OperationMode:
    MOVE = 'move'
    COPY = 'copy'


# 全局重命名锁，保护"冲突检测 + 移动/复制"临界区
_rename_lock = threading.Lock()


def resolve_conflict(new_path, on_conflict):
    """解决文件冲突，返回最终路径或None（skip）"""
    if not os.path.exists(new_path):
        return new_path

    if on_conflict == ConflictStrategy.SKIP:
        return None

    if on_conflict == ConflictStrategy.OVERWRITE:
        return new_path

    if on_conflict == ConflictStrategy.RENAME:
        name, ext = os.path.splitext(os.path.basename(new_path))
        dir_path = os.path.dirname(new_path)
        counter = 1
        while os.path.exists(os.path.join(dir_path, f"{name}_{counter}{ext}")):
            counter += 1
        return os.path.join(dir_path, f"{name}_{counter}{ext}")

    return None


def rename_file(src_path, text, output_dir, on_conflict='rename', mode='move'):
    """根据OCR结果重命名/另存为文件

    Args:
        src_path: 源文件路径
        text: OCR识别的文字
        output_dir: 输出目录
        on_conflict: 冲突策略 rename|skip|overwrite
        mode: 操作模式 move|copy

    Returns:
        (new_path, None) 成功
        (None, ConflictError) 冲突跳过
        (None, RenameError) 其他失败
    """
    if not text:
        return None, RenameError("OCR识别结果为空")

    safe_name = sanitize_filename(text)
    if not safe_name or safe_name == "unnamed":
        return None, RenameError("文件名清理后为空")

    ext = os.path.splitext(src_path)[1]
    new_name = f"{safe_name}{ext}"
    new_path = os.path.realpath(os.path.join(output_dir, new_name))
    src_abspath = os.path.realpath(src_path)

    os.makedirs(output_dir, exist_ok=True)

    if new_path == src_abspath:
        return None, RenameError("源文件与目标文件相同")

    try:
        with _rename_lock:
            final_path = resolve_conflict(new_path, on_conflict)
            if final_path is None:
                return None, ConflictError(f"文件已存在，跳过: {os.path.basename(new_path)}")

            if on_conflict == ConflictStrategy.OVERWRITE and os.path.exists(final_path):
                os.remove(final_path)

            if mode == OperationMode.COPY:
                shutil.copy2(src_path, final_path)
            else:
                shutil.move(src_path, final_path)

        return final_path, None
    except ConflictError as e:
        return None, e
    except Exception as e:
        return None, RenameError(str(e))


def generate_new_path(output_dir, filename, on_conflict='rename'):
    """生成新路径（不实际执行移动）"""
    new_path = os.path.realpath(os.path.join(output_dir, filename))
    final_path = resolve_conflict(new_path, on_conflict)

    if final_path is None:
        return None, "文件已存在"

    return final_path, None
