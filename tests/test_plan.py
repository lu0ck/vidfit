import pytest

from vidfit.probe import MediaInfo
from vidfit.plan import BudgetTooSmall, build_plan, choose_short_side


def info(duration, width, height, fps, has_audio=True):
    return MediaInfo(duration, width, height, fps, has_audio, size_bytes=0)


def test_plan_matches_manual_encode_linaalves():
    p = build_plan(info(61.883333, 1080, 1920, 60), 8_000_000)
    assert (p.width, p.height) == (720, 1280)
    assert p.fps == 30
    assert p.video_kbps == 886
    assert p.audio_kbps == 96


def test_plan_matches_manual_encode_dreamsanity():
    p = build_plan(info(177.053991, 1440, 2560, 60), 20_000_000)
    assert (p.width, p.height) == (720, 1280)
    assert p.video_kbps == 762


def test_plan_keeps_source_resolution_and_fps_when_they_already_fit():
    p = build_plan(info(73.307007, 720, 1280, 30), 8_000_000)
    assert (p.width, p.height, p.fps) == (720, 1280, 30)
    assert p.video_kbps == 733


def test_plan_gives_audio_budget_to_video_when_there_is_no_audio():
    p = build_plan(info(61.883333, 1080, 1920, 60, has_audio=False), 8_000_000)
    assert p.audio_kbps == 0
    assert p.video_kbps == 982


def test_plan_never_upscales():
    p = build_plan(info(10.0, 480, 854, 30), 20_000_000)
    assert (p.width, p.height) == (480, 854)


def test_plan_rounds_dimensions_to_even():
    p = build_plan(info(61.883333, 1080, 1921, 60), 8_000_000)
    assert (p.width, p.height) == (720, 1280)


def test_plan_raises_when_budget_cannot_cover_audio():
    with pytest.raises(BudgetTooSmall):
        build_plan(info(7200.0, 1080, 1920, 30), 20_000_000)


@pytest.mark.parametrize(
    "kbps,expected",
    [
        (5000, 1080),
        (1600, 1080),
        (1400, 720),
        (800, 720),
        (600, 540),
        (300, 360),
        (100, 270),
    ],
)
def test_choose_short_side_follows_the_ladder(kbps, expected):
    assert choose_short_side(1080, kbps) == expected


def test_choose_short_side_keeps_off_ladder_source_size():
    assert choose_short_side(480, 15_000) == 480
