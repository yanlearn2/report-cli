import click
import os
import sys
import csv
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

from .utils import cv_imread, cv_imwrite, scan_images, sanitize_filename
from .cutter import cut_title
from .ocr import recognize_text, set_tesseract_path, is_tesseract_available
from .renamer import (
    rename_file, generate_new_path, resolve_conflict,
    ConflictError, RenameError, OperationMode,
)
from . import __version__


class ExitCode:
    SUCCESS = 0
    NO_IMAGES = 1
    ALL_FAILED = 2
    PARTIAL_FAILED = 3
    INTERRUPTED = 130


def process_one(img_path, output_dir, on_conflict='rename', mode='move',
                ocr_opts=None, cut_opts=None):
    """处理单张图片的完整流程：裁剪+OCR+重命名/另存为"""
    if ocr_opts is None:
        ocr_opts = {}
    if cut_opts is None:
        cut_opts = {}

    img = cv_imread(img_path)
    if img is None:
        return (img_path, None, RenameError("图片读取失败"))

    title_img = cut_title(img, **cut_opts)
    if title_img is None:
        return (img_path, None, RenameError("标题检测失败"))

    text = recognize_text(title_img, **ocr_opts)
    if not text:
        return (img_path, None, RenameError("OCR未识别到文字"))

    new_path, error = rename_file(img_path, text, output_dir, on_conflict, mode)
    if new_path:
        base_name = os.path.splitext(os.path.basename(new_path))[0]
        title_save_path = os.path.join(output_dir, f"{base_name}_标题.png")
        if not cv_imwrite(title_save_path, title_img):
            return (img_path, new_path, RenameError(f"标题图保存失败: {title_save_path}"))
        return (img_path, new_path, None)
    else:
        return (img_path, None, error)


def check_tesseract(tesseract_path=None):
    """预检Tesseract是否可用"""
    if tesseract_path:
        set_tesseract_path(tesseract_path)
    if not is_tesseract_available():
        click.echo("❌ Tesseract未安装或不可用，请参考README安装说明")
        click.echo("   Ubuntu: sudo apt install tesseract-ocr tesseract-ocr-chi-sim")
        click.echo("   Windows: 使用 --tesseract-path 指定路径")
        return False
    return True


@click.group()
@click.version_option(version=__version__)
def cli():
    """报表图片标题裁剪+OCR重命名工具"""
    pass


@cli.command()
@click.argument('inputs', nargs=-1, required=True)
@click.option('--output-dir', '-o', default='./output', help='输出目录')
@click.option('--recursive', '-r', is_flag=True, help='递归扫描子目录')
@click.option('--exclude', multiple=True, help='排除文件模式，如 --exclude "*_标题.png"')
@click.option('--dark-ratio', default=0.5, help='分隔线深色像素占比阈值')
@click.option('--search-range', default=500, help='从顶部搜索分隔线的像素范围')
@click.option('--tesseract-path', default=None, help='Tesseract可执行文件路径')
@click.option('--verbose', '-v', is_flag=True, help='详细输出模式')
def cut(inputs, output_dir, recursive, exclude, dark_ratio, search_range,
        tesseract_path, verbose):
    """裁剪标题区域"""
    if tesseract_path:
        set_tesseract_path(tesseract_path)

    os.makedirs(output_dir, exist_ok=True)
    exclude_list = list(exclude) if exclude else None
    images = scan_images(inputs, recursive=recursive, exclude_patterns=exclude_list)
    if not images:
        click.echo("❌ 未找到图片")
        sys.exit(ExitCode.NO_IMAGES)

    cut_opts = {'dark_ratio_threshold': dark_ratio, 'search_range': search_range}
    success_count = 0
    fail_count = 0

    click.echo(f"📁 找到 {len(images)} 张图片")
    click.echo("-" * 60)

    try:
        for img_path in images:
            if verbose:
                click.echo(f"\n处理: {os.path.basename(img_path)}")

            img = cv_imread(img_path)
            if img is None:
                click.echo(f"❌ 图片读取失败: {os.path.basename(img_path)}")
                fail_count += 1
                continue

            title_img = cut_title(img, **cut_opts)
            if title_img is None:
                click.echo(f"❌ 标题检测失败: {os.path.basename(img_path)}")
                fail_count += 1
                continue

            base_name = os.path.splitext(os.path.basename(img_path))[0]
            ext = os.path.splitext(img_path)[1]
            title_path = os.path.join(output_dir, f"{base_name}_标题{ext}")

            final_title_path = resolve_conflict(title_path, 'rename')
            if final_title_path is None:
                click.echo(f"⚠️ 标题文件已存在，跳过: {os.path.basename(title_path)}")
                fail_count += 1
                continue

            write_ok = cv_imwrite(final_title_path, title_img)
            if write_ok:
                click.echo(f"✅ 标题已保存: {os.path.basename(final_title_path)}")
                success_count += 1
            else:
                click.echo(f"❌ 标题保存失败: {os.path.basename(final_title_path)}")
                fail_count += 1
    except KeyboardInterrupt:
        click.echo("\n⚠️ 用户中断")
        sys.exit(ExitCode.INTERRUPTED)

    click.echo("-" * 60)
    click.echo(f"✅ 成功: {success_count}  |  ❌ 失败: {fail_count}")
    click.echo(f"📂 输出目录: {os.path.abspath(output_dir)}")

    if fail_count > 0 and success_count == 0:
        sys.exit(ExitCode.ALL_FAILED)
    elif fail_count > 0:
        sys.exit(ExitCode.PARTIAL_FAILED)


@cli.command()
@click.argument('inputs', nargs=-1, required=True)
@click.option('--output-file', '-o', help='输出文件（默认输出到终端）')
@click.option('--lang', default='chi_sim+eng', help='OCR语言')
@click.option('--psm', default=7, help='Tesseract页面分割模式（7=单行文本）')
@click.option('--scale', default=4, help='图片放大倍数')
@click.option('--recursive', '-r', is_flag=True, help='递归扫描子目录')
@click.option('--exclude', multiple=True, help='排除文件模式')
@click.option('--tesseract-path', default=None, help='Tesseract可执行文件路径')
@click.option('--verbose', '-v', is_flag=True, help='详细输出模式')
def ocr(inputs, output_file, lang, psm, scale, recursive, exclude,
        tesseract_path, verbose):
    """OCR识别图片中的文字"""
    if not check_tesseract(tesseract_path):
        sys.exit(ExitCode.ALL_FAILED)

    exclude_list = list(exclude) if exclude else None
    images = scan_images(inputs, recursive=recursive, exclude_patterns=exclude_list)
    if not images:
        click.echo("❌ 未找到图片")
        sys.exit(ExitCode.NO_IMAGES)

    ocr_opts = {'lang': lang, 'psm': psm, 'scale': scale}
    results = []

    try:
        for img_path in images:
            if verbose:
                click.echo(f"\n处理: {os.path.basename(img_path)}")

            img = cv_imread(img_path)
            if img is None:
                click.echo(f"❌ 图片读取失败: {os.path.basename(img_path)}")
                results.append((os.path.basename(img_path), ""))
                continue

            text = recognize_text(img, **ocr_opts)
            if verbose:
                click.echo(f"识别结果: {text}")
            else:
                click.echo(text)

            results.append((os.path.basename(img_path), text))
    except KeyboardInterrupt:
        click.echo("\n⚠️ 用户中断")
        sys.exit(ExitCode.INTERRUPTED)

    if output_file:
        output_dir = os.path.dirname(output_file)
        if output_dir:
            os.makedirs(output_dir, exist_ok=True)
        with open(output_file, 'w', encoding='utf-8', newline='') as f:
            writer = csv.writer(f, delimiter='\t')
            for filename, text in results:
                writer.writerow([filename, text])
        click.echo(f"\n📄 结果已保存到: {os.path.abspath(output_file)}")


@cli.command()
@click.argument('inputs', nargs=-1, required=True)
@click.option('--output-dir', '-o', default='./output', help='输出目录')
@click.option('--on-conflict', default='rename',
              type=click.Choice(['rename', 'skip', 'overwrite']),
              help='文件冲突处理策略')
@click.option('--copy/--move', default=False,
              help='复制模式（保留原文件）还是移动模式（删除原文件）')
@click.option('--preview/--no-preview', default=False, help='预览模式（不实际执行）')
@click.option('--lang', default='chi_sim+eng', help='OCR语言')
@click.option('--psm', default=7, help='Tesseract页面分割模式')
@click.option('--scale', default=4, help='图片放大倍数')
@click.option('--dark-ratio', default=0.5, help='分隔线深色像素占比阈值')
@click.option('--search-range', default=500, help='从顶部搜索分隔线的像素范围')
@click.option('--recursive', '-r', is_flag=True, help='递归扫描子目录')
@click.option('--exclude', multiple=True, help='排除文件模式，如 --exclude "*_标题.png"')
@click.option('--tesseract-path', default=None, help='Tesseract可执行文件路径')
@click.option('--verbose', '-v', is_flag=True, help='详细输出模式')
def rename(inputs, output_dir, on_conflict, copy, preview, lang, psm, scale,
           dark_ratio, search_range, recursive, exclude, tesseract_path, verbose):
    """完整流程：裁剪+OCR+重命名/另存为"""
    if preview:
        if tesseract_path:
            set_tesseract_path(tesseract_path)
    else:
        if not check_tesseract(tesseract_path):
            sys.exit(ExitCode.ALL_FAILED)

    os.makedirs(output_dir, exist_ok=True)
    exclude_list = list(exclude) if exclude else None
    images = scan_images(inputs, recursive=recursive, exclude_patterns=exclude_list)
    if not images:
        click.echo("❌ 未找到图片")
        sys.exit(ExitCode.NO_IMAGES)

    ocr_opts = {'lang': lang, 'psm': psm, 'scale': scale}
    cut_opts = {'dark_ratio_threshold': dark_ratio, 'search_range': search_range}
    mode = OperationMode.COPY if copy else OperationMode.MOVE

    success_count = 0
    fail_count = 0
    skip_count = 0
    # 预览模式下跟踪已模拟创建的文件名
    preview_created = set()

    click.echo(f"📁 找到 {len(images)} 张图片")
    click.echo(f"🔄 模式: {'复制' if copy else '移动'}")
    click.echo("-" * 60)

    try:
        for img_path in images:
            if verbose:
                click.echo(f"\n处理: {os.path.basename(img_path)}")

            img = cv_imread(img_path)
            if img is None:
                click.echo(f"❌ 图片读取失败: {os.path.basename(img_path)}")
                fail_count += 1
                continue

            title_img = cut_title(img, **cut_opts)
            if title_img is None:
                click.echo(f"❌ 标题检测失败: {os.path.basename(img_path)}")
                fail_count += 1
                continue

            text = recognize_text(title_img, **ocr_opts)
            if not text:
                click.echo(f"❌ OCR未识别到文字: {os.path.basename(img_path)}")
                fail_count += 1
                continue

            if verbose:
                click.echo(f"OCR识别: {text}")

            safe_name = sanitize_filename(text)
            ext = os.path.splitext(img_path)[1]
            new_name = f"{safe_name}{ext}"

            if preview:
                # 模拟文件存在性检查
                base_path = os.path.join(output_dir, new_name)
                if base_path in preview_created or os.path.exists(base_path):
                    if on_conflict == 'skip':
                        click.echo(f"🔍 预览: {os.path.basename(img_path)} -> 跳过（文件已存在）")
                        skip_count += 1
                        continue
                    elif on_conflict == 'rename':
                        counter = 1
                        while os.path.join(output_dir, f"{safe_name}_{counter}{ext}") in preview_created or \
                              os.path.exists(os.path.join(output_dir, f"{safe_name}_{counter}{ext}")):
                            counter += 1
                        new_name = f"{safe_name}_{counter}{ext}"
                preview_created.add(os.path.join(output_dir, new_name))
                click.echo(f"🔍 预览: {os.path.basename(img_path)} -> {new_name}")
                success_count += 1
                continue

            new_path, error = rename_file(img_path, text, output_dir, on_conflict, mode)
            if new_path and error is None:
                click.echo(f"✅ {os.path.basename(img_path)} -> {os.path.basename(new_path)}")
                success_count += 1
            elif new_path and error is not None:
                click.echo(f"⚠️ {os.path.basename(img_path)} -> {os.path.basename(new_path)}（{error}）")
                success_count += 1
            elif isinstance(error, ConflictError):
                click.echo(f"⚠️ {error}")
                skip_count += 1
            else:
                click.echo(f"❌ {error}")
                fail_count += 1
    except KeyboardInterrupt:
        click.echo("\n⚠️ 用户中断")
        sys.exit(ExitCode.INTERRUPTED)

    click.echo("-" * 60)
    click.echo(f"✅ 成功: {success_count}  |  ⚠️ 跳过: {skip_count}  |  ❌ 失败: {fail_count}")
    click.echo(f"📂 输出目录: {os.path.abspath(output_dir)}")

    if fail_count > 0 and success_count == 0:
        sys.exit(ExitCode.ALL_FAILED)
    elif fail_count > 0:
        sys.exit(ExitCode.PARTIAL_FAILED)


@cli.command()
@click.argument('input_dir', required=True)
@click.option('--output-dir', '-o', default='./output', help='输出目录')
@click.option('--pattern', default='*.{png,jpg,jpeg}', help='文件匹配模式')
@click.option('--on-conflict', default='rename',
              type=click.Choice(['rename', 'skip', 'overwrite']),
              help='文件冲突处理策略')
@click.option('--copy/--move', default=False,
              help='复制模式（保留原文件）还是移动模式（删除原文件）')
@click.option('--workers', default=4, help='并发线程数')
@click.option('--lang', default='chi_sim+eng', help='OCR语言')
@click.option('--psm', default=7, help='Tesseract页面分割模式')
@click.option('--scale', default=4, help='图片放大倍数')
@click.option('--dark-ratio', default=0.5, help='分隔线深色像素占比阈值')
@click.option('--search-range', default=500, help='从顶部搜索分隔线的像素范围')
@click.option('--recursive', '-r', is_flag=True, help='递归扫描子目录')
@click.option('--exclude', multiple=True, help='排除文件模式，如 --exclude "*_标题.png"')
@click.option('--tesseract-path', default=None, help='Tesseract可执行文件路径')
@click.option('--verbose', '-v', is_flag=True, help='详细输出模式')
def batch(input_dir, output_dir, pattern, on_conflict, copy, workers, lang, psm, scale,
          dark_ratio, search_range, recursive, exclude, tesseract_path, verbose):
    """批量处理目录中的图片（支持多线程）"""
    if not check_tesseract(tesseract_path):
        sys.exit(ExitCode.ALL_FAILED)

    if not os.path.isdir(input_dir):
        click.echo(f"❌ 目录不存在: {input_dir}")
        sys.exit(ExitCode.NO_IMAGES)

    os.makedirs(output_dir, exist_ok=True)
    exclude_list = list(exclude) if exclude else None

    if recursive and not pattern.startswith('**/'):
        pattern = f"**/{pattern}"

    images = scan_images([os.path.join(input_dir, pattern)], recursive=recursive,
                         exclude_patterns=exclude_list)
    if not images:
        click.echo("❌ 未找到图片")
        sys.exit(ExitCode.NO_IMAGES)

    ocr_opts = {'lang': lang, 'psm': psm, 'scale': scale}
    cut_opts = {'dark_ratio_threshold': dark_ratio, 'search_range': search_range}
    mode = OperationMode.COPY if copy else OperationMode.MOVE

    click.echo(f"📁 目录: {os.path.abspath(input_dir)}")
    click.echo(f"🔍 模式: {pattern}")
    click.echo(f"⚙️  线程数: {workers}")
    click.echo(f"🔄 模式: {'复制' if copy else '移动'}")
    click.echo(f"📂 输出目录: {os.path.abspath(output_dir)}")
    click.echo("-" * 60)

    success_count = 0
    fail_count = 0
    skip_count = 0
    total = len(images)
    output_lock = threading.Lock()

    try:
        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = {
                executor.submit(process_one, img_path, output_dir, on_conflict, mode, ocr_opts, cut_opts): img_path
                for img_path in images
            }

            completed_count = 0
            for future in as_completed(futures):
                completed_count += 1
                img_path, new_path, error = future.result()
                progress = f"[{completed_count}/{total}]"

                if new_path and error is None:
                    with output_lock:
                        click.echo(f"{progress} ✅ {os.path.basename(img_path)} -> {os.path.basename(new_path)}")
                    success_count += 1
                elif new_path and error is not None:
                    with output_lock:
                        click.echo(f"{progress} ⚠️ {os.path.basename(img_path)} -> {os.path.basename(new_path)}（{error}）")
                    success_count += 1
                elif isinstance(error, ConflictError):
                    with output_lock:
                        click.echo(f"{progress} ⚠️ {error}")
                    skip_count += 1
                elif error is not None:
                    with output_lock:
                        click.echo(f"{progress} ❌ {os.path.basename(img_path)}: {error}")
                    fail_count += 1
    except KeyboardInterrupt:
        with output_lock:
            click.echo("\n⚠️ 用户中断，等待已提交任务完成...")

    click.echo("-" * 60)
    click.echo(f"✅ 成功: {success_count}  |  ⚠️ 跳过: {skip_count}  |  ❌ 失败: {fail_count}")
    click.echo(f"📂 输出目录: {os.path.abspath(output_dir)}")

    if fail_count > 0 and success_count == 0:
        sys.exit(ExitCode.ALL_FAILED)
    elif fail_count > 0:
        sys.exit(ExitCode.PARTIAL_FAILED)


@cli.command()
@click.argument('inputs', nargs=-1, required=True)
@click.option('--output-dir', '-o', default='./output', help='输出目录')
@click.option('--dark-ratio', default=0.5, help='分隔线深色像素占比阈值')
@click.option('--search-range', default=500, help='从顶部搜索分隔线的像素范围')
@click.option('--recursive', '-r', is_flag=True, help='递归扫描子目录')
@click.option('--exclude', multiple=True, help='排除文件模式')
@click.option('--tesseract-path', default=None, help='Tesseract可执行文件路径')
@click.option('--verbose', '-v', is_flag=True, help='详细输出模式')
def preview(inputs, output_dir, dark_ratio, search_range, recursive, exclude,
            tesseract_path, verbose):
    """预览裁剪效果（生成标题区域截图，不执行重命名）"""
    if tesseract_path:
        set_tesseract_path(tesseract_path)

    os.makedirs(output_dir, exist_ok=True)
    exclude_list = list(exclude) if exclude else None
    images = scan_images(inputs, recursive=recursive, exclude_patterns=exclude_list)
    if not images:
        click.echo("❌ 未找到图片")
        sys.exit(ExitCode.NO_IMAGES)

    cut_opts = {'dark_ratio_threshold': dark_ratio, 'search_range': search_range}

    try:
        for img_path in images:
            if verbose:
                click.echo(f"\n处理: {os.path.basename(img_path)}")

            img = cv_imread(img_path)
            if img is None:
                click.echo(f"❌ 图片读取失败: {os.path.basename(img_path)}")
                continue

            height, width = img.shape[:2]
            title_img = cut_title(img, **cut_opts)

            if title_img is None:
                click.echo(f"❌ 标题检测失败: {os.path.basename(img_path)}")
                continue

            title_height = title_img.shape[0]
            preview_height = min(title_height + 200, height)

            preview_img = img[0:preview_height, :]
            preview_path = os.path.join(output_dir, f"preview_{os.path.basename(img_path)}")
            write_ok = cv_imwrite(preview_path, preview_img)

            if write_ok:
                click.echo(f"✅ 预览图已保存: preview_{os.path.basename(img_path)}")
            else:
                click.echo(f"❌ 预览图保存失败: {os.path.basename(img_path)}")
    except KeyboardInterrupt:
        click.echo("\n⚠️ 用户中断")
        sys.exit(ExitCode.INTERRUPTED)

    click.echo(f"\n📂 预览图保存在: {os.path.abspath(output_dir)}")


if __name__ == "__main__":
    cli()
