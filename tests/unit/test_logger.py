"""Unit tests for nyc_taxi_fare.utils.logger (enterprise log format)."""
import re
from pathlib import Path

import pytest

from nyc_taxi_fare.utils.logger import (
    DEFAULT_PLATFORM, banner, close_logger, end_banner, get_logger, log_kv, stage,
)


@pytest.fixture
def sample_log(tmp_path: Path) -> str:
    """Write a small log with every element and return its text."""
    log_file = tmp_path / "sample.log"
    log = get_logger("test_sample", log_file)
    banner(log, "Test Pipeline")
    stage(log, 1, 2, "First Stage")
    log_kv(log, "Rows Read", 1234)
    log.warning("DQ-001: sample warning")
    end_banner(log, {"EXECUTION STATUS": "SUCCESS"})
    close_logger(log)
    return log_file.read_text(encoding="utf-8")


def test_banner_shows_platform_and_title(sample_log):
    assert DEFAULT_PLATFORM in sample_log
    assert "TEST PIPELINE" in sample_log


def test_stage_header_format(sample_log):
    assert " STAGE 01/02 | FIRST STAGE" in sample_log


def test_kv_line_has_milliseconds_level_and_padding(sample_log):
    pattern = r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3} \| INFO \| Rows Read {11}: 1234"
    assert re.search(pattern, sample_log)


def test_warning_line_has_warning_level(sample_log):
    assert "| WARNING | DQ-001: sample warning" in sample_log


def test_end_banner_has_status_and_end_marker(sample_log):
    assert "EXECUTION STATUS    : SUCCESS" in sample_log
    assert "END OF EXECUTION" in sample_log


def test_get_logger_creates_missing_folder(tmp_path: Path):
    log_file = tmp_path / "new_folder" / "x.log"
    log = get_logger("test_folder", log_file)
    log.info("hello")
    close_logger(log)
    assert log_file.is_file()


def test_get_logger_twice_does_not_duplicate_lines(tmp_path: Path):
    log_file = tmp_path / "dup.log"
    get_logger("test_dup", log_file)
    log = get_logger("test_dup", log_file)      # second call, same name
    log.info("only once")
    close_logger(log)
    assert log_file.read_text(encoding="utf-8").count("only once") == 1
