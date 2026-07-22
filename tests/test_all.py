import os
import sys
import cv2
import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from report_cli.utils import cv_imread, cv_imwrite, scan_images, sanitize_filename
from report_cli.cutter import cut_title
from report_cli.ocr import recognize_text, is_tesseract_available
from report_cli.renamer import (
    rename_file, generate_new_path, resolve_conflict,
    ConflictError, RenameError, OperationMode,
)


@pytest.fixture
def sample_img():
    img = np.ones((300, 800, 3), dtype=np.uint8) * 255
    img[0:3, :] = 0
    cv2.putText(img, "Test Title", (50, 50), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 0), 2)
    img[80, :] = 0
    cv2.putText(img, "Table Content", (50, 150), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1)
    return img


class TestUtils:

    def test_cv_imread_write(self, tmp_path, sample_img):
        img_path = str(tmp_path / "测试图片.png")
        assert cv_imwrite(img_path, sample_img) is True
        img = cv_imread(img_path)
        assert img is not None
        assert img.shape == sample_img.shape

    def test_cv_imread_nonexistent(self):
        assert cv_imread("/nonexistent/path.png") is None

    def test_scan_images_directory(self, tmp_path):
        for name in ["a.png", "b.jpg", "c.txt", "d.jpeg"]:
            (tmp_path / name).touch()
        images = scan_images([str(tmp_path)])
        assert len(images) == 3

    def test_scan_images_single_file(self, tmp_path):
        f = tmp_path / "single.png"
        f.touch()
        images = scan_images([str(f)])
        assert len(images) == 1

    def test_scan_images_recursive(self, tmp_path):
        (tmp_path / "sub").mkdir()
        (tmp_path / "a.png").touch()
        (tmp_path / "sub" / "b.png").touch()
        assert len(scan_images([str(tmp_path)], recursive=False)) == 1
        assert len(scan_images([str(tmp_path)], recursive=True)) == 2

    def test_scan_images_exclude(self, tmp_path):
        for name in ["report.png", "report_标题.png", "temp.png"]:
            (tmp_path / name).touch()
        images = scan_images([str(tmp_path)], exclude_patterns=["*_标题.png", "temp.png"])
        assert len(images) == 1

    def test_scan_images_brace_pattern(self, tmp_path):
        (tmp_path / "a.png").touch()
        (tmp_path / "b.jpg").touch()
        (tmp_path / "c.bmp").touch()
        images = scan_images([str(tmp_path / "*.{png,jpg}")])
        assert len(images) == 2

    def test_sanitize_filename(self):
        assert sanitize_filename("hello/world") == "hello_world"
        assert sanitize_filename("a:b*c?d") == "a_b_c_d"
        assert sanitize_filename("  trim  ") == "trim"

    def test_sanitize_filename_long(self):
        assert len(sanitize_filename("a" * 300)) == 200

    def test_sanitize_filename_empty(self):
        assert sanitize_filename("") == "unnamed"
        assert sanitize_filename(None) == "unnamed"

    def test_sanitize_filename_control_chars(self):
        assert "_" in sanitize_filename("a\x00b\x07c")

    def test_sanitize_filename_windows_reserved(self):
        assert sanitize_filename("CON") == "CON_file"
        assert sanitize_filename("NUL.txt") == "NUL_file.txt"


class TestCutter:

    def test_cut_title_success(self, sample_img):
        title = cut_title(sample_img)
        assert title is not None
        assert title.shape[0] < sample_img.shape[0]

    def test_cut_title_none_input(self):
        assert cut_title(None) is None

    def test_cut_title_no_line(self):
        img = np.ones((300, 800, 3), dtype=np.uint8) * 255
        assert cut_title(img) is None

    def test_cut_title_custom_params(self, sample_img):
        title = cut_title(sample_img, dark_ratio_threshold=0.3, search_range=200)
        assert title is not None

    def test_cut_title_min_height(self):
        img = np.ones((300, 800, 3), dtype=np.uint8) * 255
        img[0:3, :] = 0
        img[5, :] = 0
        assert cut_title(img, min_title_height=10) is None

    def test_cut_title_zero_width(self):
        img = np.ones((300, 0, 3), dtype=np.uint8) * 255
        assert cut_title(img) is None

    def test_cut_title_grayscale_input(self):
        img = np.ones((300, 800), dtype=np.uint8) * 255
        assert cut_title(img) is None

    def test_cut_title_exception_safe(self):
        assert cut_title("not_an_array") is None


class TestOCR:

    def test_recognize_text_empty(self):
        assert recognize_text(None) == ""

    def test_recognize_text_small(self):
        img = np.ones((3, 3, 3), dtype=np.uint8) * 255
        assert recognize_text(img) == ""

    def test_is_tesseract_available(self):
        assert isinstance(is_tesseract_available(), bool)


class TestRenamer:

    def test_rename_file_success(self, tmp_path):
        src = tmp_path / "original.png"
        src.touch()
        new_path, error = rename_file(str(src), "新名称", str(tmp_path), 'rename')
        assert new_path is not None
        assert error is None
        assert os.path.exists(new_path)

    def test_rename_file_copy_mode(self, tmp_path):
        src = tmp_path / "original.png"
        src.write_text("source")
        new_path, error = rename_file(str(src), "复制测试", str(tmp_path), 'rename', mode=OperationMode.COPY)
        assert new_path is not None
        assert os.path.exists(str(src))
        assert os.path.exists(new_path)

    def test_rename_file_empty_text(self, tmp_path):
        src = tmp_path / "original.png"
        src.touch()
        new_path, error = rename_file(str(src), "", str(tmp_path), 'rename')
        assert new_path is None
        assert isinstance(error, RenameError)

    def test_rename_conflict_rename(self, tmp_path):
        src1 = tmp_path / "a.png"
        src1.touch()
        src2 = tmp_path / "b.png"
        src2.touch()
        (tmp_path / "目标.png").touch()
        new_path, _ = rename_file(str(src1), "目标", str(tmp_path), 'rename')
        assert "目标_1.png" in new_path

    def test_rename_conflict_skip(self, tmp_path):
        src = tmp_path / "a.png"
        src.touch()
        (tmp_path / "目标.png").touch()
        new_path, error = rename_file(str(src), "目标", str(tmp_path), 'skip')
        assert new_path is None
        assert isinstance(error, ConflictError)

    def test_rename_conflict_overwrite(self, tmp_path):
        src = tmp_path / "a.png"
        src.write_text("source")
        target = tmp_path / "目标.png"
        target.write_text("old")
        new_path, error = rename_file(str(src), "目标", str(tmp_path), 'overwrite')
        assert new_path is not None
        with open(new_path) as f:
            assert f.read() == "source"

    def test_rename_file_uses_sanitize_filename(self, tmp_path):
        """验证rename_file调用了sanitize_filename处理Windows保留名"""
        src = tmp_path / "original.png"
        src.touch()
        new_path, error = rename_file(str(src), "CON", str(tmp_path), 'rename')
        assert new_path is not None
        assert "CON_file" in os.path.basename(new_path)

    def test_rename_file_same_path(self, tmp_path):
        """源文件与目标相同时返回错误"""
        src = tmp_path / "test.png"
        src.touch()
        new_path, error = rename_file(str(src), "test", str(tmp_path), 'rename')
        assert new_path is None
        assert isinstance(error, RenameError)

    def test_generate_new_path_no_conflict(self, tmp_path):
        path, error = generate_new_path(str(tmp_path), "test.png", 'rename')
        assert path is not None
        assert error is None

    def test_generate_new_path_skip_conflict(self, tmp_path):
        (tmp_path / "test.png").touch()
        path, error = generate_new_path(str(tmp_path), "test.png", 'skip')
        assert path is None
        assert "已存在" in error

    def test_generate_new_path_rename_conflict(self, tmp_path):
        (tmp_path / "test.png").touch()
        path, error = generate_new_path(str(tmp_path), "test.png", 'rename')
        assert path is not None
        assert "test_1.png" in path

    def test_resolve_conflict(self, tmp_path):
        assert resolve_conflict(str(tmp_path / "nonexistent.png"), 'rename') == str(tmp_path / "nonexistent.png")
        (tmp_path / "exists.png").touch()
        assert resolve_conflict(str(tmp_path / "exists.png"), 'skip') is None
        assert resolve_conflict(str(tmp_path / "exists.png"), 'overwrite') == str(tmp_path / "exists.png")
        assert "exists_1.png" in resolve_conflict(str(tmp_path / "exists.png"), 'rename')
