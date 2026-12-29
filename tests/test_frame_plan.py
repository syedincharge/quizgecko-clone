"""Frame sampling, timeline alignment and the formatters around them.

Pure logic: no ffmpeg, no network, no model calls, so the whole file runs in
well under a second and costs nothing.

The invariant tests at the top are the point. Frame sampling has one job,
spend a fixed budget so the clip is covered and real changes are not missed,
and every bug found so far was a quiet violation of that: a plan that looked
reasonable while leaving most of the video unseen. Each case in `PLAN_CASES`
is checked against all five invariants, and the regression tests below pin
the specific shapes that broke.

    uv run pytest tests/test_frame_plan.py -v
"""

import pytest

from quizgecko.multimodal import video as video_module
from quizgecko.multimodal.video import (
    DEFAULT_FRAME_BUDGET,
    MIN_FRAME_INTERVAL,
    FfmpegMissingError,
    Timeline,
    VideoInfo,
    _candidate_dirs,
    _expand,
    _fill_gaps,
    _parse_segments,
    _timestamp,
    _trim,
    choose_frame_rate,
    estimate_audio_bytes,
    format_duration,
    timeline_to_content,
)


def video(duration: float, fps: float = 60.0, audio: bool = True) -> VideoInfo:
    """A VideoInfo without touching a file."""
    return VideoInfo(
        duration=duration, fps=fps, width=1920, height=1080, has_audio=audio
    )


HOUR = video(3936.1)  # the real sample: 1h 05m 36s at 60 fps
TEN_MIN = video(600.0, fps=30.0)
SHORT = video(5.0, fps=30.0)


def _gaps(times: list[float]) -> list[float]:
    """Seconds between neighbouring frames."""
    return [later - earlier for earlier, later in zip(times, times[1:])]


# (label, info, scene_times, budget)
PLAN_CASES = [
    ("clustered cuts", HOUR, [24.0, 198.0, 242.0, 700.0], 40),
    ("no cuts", HOUR, [], 40),
    ("one cut", HOUR, [500.0], 40),
    ("cut at t=0", HOUR, [0.0, 500.0, 1000.0], 40),
    ("cut at the end only", HOUR, [3900.0], 40),
    ("200 even cuts", HOUR, [i * 19.0 for i in range(200)], 40),
    ("5000 cuts", HOUR, [i * 0.78 for i in range(5000)], 40),
    ("60 cuts, all early", HOUR, [i * 2.0 for i in range(60)], 40),
    ("12 even cuts", TEN_MIN, [i * 48.0 for i in range(1, 13)], 40),
    ("single cut, 10 min", TEN_MIN, [30.0], 40),
    ("short, no cuts", SHORT, [], 40),
    ("short, 2 cuts", SHORT, [1.0, 3.0], 40),
    ("short, 20 cuts", SHORT, [i * 0.25 for i in range(20)], 40),
    ("budget of 1", HOUR, [24.0, 198.0], 1),
    ("budget of 2", HOUR, [24.0, 198.0, 900.0], 2),
    ("budget of 2, many cuts", HOUR, [i * 19.0 for i in range(200)], 2),
    ("budget of 3", HOUR, [24.0], 3),
    ("budget of 5", TEN_MIN, [], 5),
    ("budget of 100", HOUR, [24.0], 100),
]
PLAN_IDS = [case[0] for case in PLAN_CASES]


@pytest.fixture(params=PLAN_CASES, ids=PLAN_IDS)
def plan_case(request):
    """A sampling plan plus the clip it was made for."""
    _label, info, scenes, budget = request.param
    return choose_frame_rate(info, scenes, budget), info, budget


class TestInvariants:
    """What every plan must satisfy, whatever the clip looks like."""

    def test_within_budget(self, plan_case):
        """Frames cost money, so the budget is a hard ceiling, not a target.

        Regression: with_open() used to add frame 0 on top of a full budget,
        so a budget of 40 returned 41.
        """
        plan, _info, budget = plan_case
        assert plan.frame_count <= budget

    def test_timestamps_within_the_clip(self, plan_case):
        """ffmpeg seeking past the end yields no frame, so never ask it to."""
        plan, info, _budget = plan_case
        assert all(0 <= t < info.duration for t in plan.timestamps)

    def test_sorted_and_unique(self, plan_case):
        """The timeline is built by merging on time; out of order breaks it."""
        plan, _info, _budget = plan_case
        assert plan.timestamps == sorted(set(plan.timestamps))

    def test_never_denser_than_the_minimum(self, plan_case):
        """Two frames a fraction of a second apart are one picture twice.

        Regression: a cut at t=0 produced both 0.0 and 0.15, and _fill_gaps
        split gaps until frames sat 0.125s apart on a 5-second clip.
        """
        plan, _info, _budget = plan_case
        gaps = _gaps(plan.timestamps)
        if gaps:
            assert min(gaps) >= MIN_FRAME_INTERVAL - 1e-6

    def test_covers_the_end_of_the_clip(self, plan_case):
        """The whole clip must be represented, not just wherever cuts are.

        This is the invariant most bugs broke: sampling that stopped 12
        minutes into a 65-minute lecture, or 20 minutes into it, and said
        nothing about the rest.
        """
        plan, info, budget = plan_case
        tail = info.duration - plan.timestamps[-1]
        nominal = max(info.duration / budget, MIN_FRAME_INTERVAL)
        assert tail <= max(nominal * 1.6, MIN_FRAME_INTERVAL * 2)


class TestStrategyChoice:
    """The branch taken, and why, is reported so a thin answer is traceable."""

    def test_no_cuts_sweeps_evenly(self):
        plan = choose_frame_rate(HOUR, [])
        assert plan.strategy == "uniform"
        assert plan.scene_count == 0

    def test_cuts_within_budget_keep_every_cut(self):
        cuts = [i * 48.0 for i in range(1, 13)]
        plan = choose_frame_rate(TEN_MIN, cuts)
        assert plan.strategy.startswith("scene")
        assert plan.scene_count == len(cuts)
        # +0.15s lands just after the cut, not on the blend at it.
        for cut in cuts:
            assert pytest.approx(cut + 0.15, abs=1e-6) in plan.timestamps

    def test_cuts_over_budget_are_thinned(self):
        plan = choose_frame_rate(HOUR, [i * 19.0 for i in range(200)], 40)
        assert plan.strategy == "scene-thinned"
        assert plan.scene_count == 200

    def test_sparse_cuts_get_coverage_added(self):
        """The real sample: 4 cuts in 65 minutes, all in the first 12."""
        plan = choose_frame_rate(HOUR, [24.0, 198.0, 242.0, 700.0], 40)
        assert plan.strategy == "scene+coverage"
        assert "to keep any gap under" in plan.reason

    def test_reason_is_always_given(self, plan_case):
        plan, _info, _budget = plan_case
        assert plan.reason.strip()


class TestRegressions:
    """One test per bug, named so a failure says which one came back."""

    def test_clustered_cuts_do_not_strand_the_clip(self):
        """Was: 5 frames for 65 minutes, none after 11m 40s."""
        plan = choose_frame_rate(HOUR, [24.0, 198.0, 242.0, 700.0], 40)
        assert plan.frame_count == 40
        assert plan.timestamps[-1] > HOUR.duration * 0.9

    def test_uniform_sweep_spans_the_whole_clip(self):
        """Was: a 30s spacing cap meant 40 frames covered only 20 minutes."""
        plan = choose_frame_rate(HOUR, [], 40)
        assert plan.timestamps[-1] > HOUR.duration * 0.9
        assert max(_gaps(plan.timestamps)) < HOUR.duration / 20

    def test_short_clip_does_not_burn_the_budget(self):
        """Was: 40 frames, 0.125s apart, on a 5-second clip."""
        plan = choose_frame_rate(SHORT, [1.0, 3.0], 40)
        assert plan.frame_count <= 12

    def test_thinning_reaches_the_final_cut(self):
        """Was: picking every Nth cut by index stopped 231s short."""
        plan = choose_frame_rate(HOUR, [i * 19.0 for i in range(200)], 40)
        assert plan.timestamps[-1] > HOUR.duration * 0.9

    def test_trim_keeps_the_closing_frame(self):
        """Was: _trim picked by index and silently dropped the last entry."""
        assert _trim([0.0, 10.0, 20.0, 30.0], 2) == [0.0, 30.0]
        assert _trim([0.0, 10.0, 20.0], 2) == [0.0, 20.0]
        assert _trim([0.0, 10.0], 5) == [0.0, 10.0]  # under budget: untouched
        assert _trim([0.0, 10.0, 20.0], 1) == [0.0]

    def test_cut_at_zero_is_not_sent_twice(self):
        """Was: a cut at t=0 yielded both 0.0 and 0.15."""
        plan = choose_frame_rate(HOUR, [0.0, 500.0, 1000.0], 40)
        assert min(_gaps(plan.timestamps)) >= MIN_FRAME_INTERVAL - 1e-6

    def test_budget_is_exact_not_off_by_one(self):
        """Was: with_open() added frame 0 on top, returning budget + 1."""
        for scenes in ([], [24.0], [i * 19.0 for i in range(200)]):
            assert choose_frame_rate(HOUR, scenes, 40).frame_count <= 40


class TestFillGaps:
    """The helper that spends leftover budget on the widest gaps first."""

    def test_adds_nothing_when_already_covered(self):
        times = [i * 10.0 for i in range(11)]  # every 10s across 100s
        assert _fill_gaps(times, 100.0, 10) == times

    def test_closes_the_widest_gap_first(self):
        filled = _fill_gaps([0.0, 5.0], 100.0, 4)
        # The 95s tail is wider than the 5s opening, so it is split first.
        assert any(t > 5.0 for t in filled)

    def test_never_exceeds_the_budget(self):
        assert len(_fill_gaps([0.0], 3936.1, 40)) <= 40

    def test_keeps_every_input_point(self):
        times = [0.0, 24.15, 198.15, 700.15]
        filled = _fill_gaps(times, 3936.1, 40)
        for original in times:
            assert original in filled


class TestFormatters:
    """Small, but they are what the model reads the timeline through."""

    @pytest.mark.parametrize(
        ("seconds", "expected"),
        [(0, "0:00"), (3, "0:03"), (63, "1:03"), (600, "10:00"), (3723, "1:02:03")],
    )
    def test_timestamp_marks_a_point_on_the_timeline(self, seconds, expected):
        assert _timestamp(seconds) == expected

    @pytest.mark.parametrize(
        ("seconds", "expected"),
        [(0, "0m 00s"), (123, "2m 03s"), (3936, "1h 05m 36s")],
    )
    def test_format_duration_states_a_length(self, seconds, expected):
        assert format_duration(seconds) == expected

    def test_audio_estimate_tracks_the_encoder_settings(self):
        """The estimate must follow video.py's constants, not a second copy.

        A hardcoded bitrate here would let extract_audio() change while the
        "3 paid parts" estimate kept quoting the old number.
        """
        # 64 kbit/s mono: an hour is about 28 MiB.
        assert 27 < estimate_audio_bytes(3600) / (1024**2) < 30
        assert estimate_audio_bytes(0) == 0
        # Linear, so twice the clip is twice the audio.
        assert estimate_audio_bytes(200) == 2 * estimate_audio_bytes(100)


class TestParseSegments:
    """Reading back the "[12s-15s] text" stamps that read_audio() writes."""

    def test_reads_stamped_segments(self):
        segments = _parse_segments(
            "[0s-3s] Let's begin. [3s-4s] Look at this. "
            "[4s-6s] This is the key command."
        )
        assert segments == [
            (0.0, 3.0, "Let's begin."),
            (3.0, 4.0, "Look at this."),
            (4.0, 6.0, "This is the key command."),
        ]

    def test_untimed_text_becomes_one_segment(self):
        """A model without timestamp support still has its words used.

        The segment is not pinned to a moment it cannot be pinned to.
        """
        assert _parse_segments("just plain text") == [(0.0, 0.0, "just plain text")]

    def test_empty_transcript_gives_nothing(self):
        assert _parse_segments("") == []
        assert _parse_segments("   ") == []


def _to_seconds(stamp: str) -> int:
    """0:03 or 1:02:03 back to seconds, for the ordering check."""
    pieces = [int(piece) for piece in stamp.split(":")]
    while len(pieces) < 3:
        pieces.insert(0, 0)
    return pieces[0] * 3600 + pieces[1] * 60 + pieces[2]


class TestTimelineToContent:
    """Frames and speech interleaved, so one moment arrives as one moment."""

    @staticmethod
    def timeline() -> Timeline:
        return Timeline(
            frames=[
                (2.0, "data:image/jpeg;base64,AAA"),
                (4.0, "data:image/jpeg;base64,BBB"),
            ],
            speech=[
                (2.0, 3.0, "Let's begin."),
                (3.0, 4.0, "Look at this."),
                (4.0, 6.0, "This is the key command."),
            ],
        )

    def test_parts_are_in_time_order(self):
        parts = timeline_to_content(self.timeline(), "What happens?")
        stamps = [
            part["text"].split("]")[0].lstrip("[")
            for part in parts[1:]
            if part["type"] == "text"
        ]
        assert stamps == sorted(stamps, key=_to_seconds)

    def test_speech_leads_into_the_frame_at_the_same_moment(self):
        """At 0:02 the words come first, then the picture they describe."""
        parts = timeline_to_content(self.timeline(), "What happens?")
        texts = [p["text"] for p in parts if p["type"] == "text"]
        said = next(i for i, t in enumerate(texts) if t.startswith("[0:02] said:"))
        shown = next(
            i for i, t in enumerate(texts) if t.startswith("[0:02] on screen:")
        )
        assert said < shown

    def test_every_frame_is_included_as_an_image(self):
        parts = timeline_to_content(self.timeline(), "What happens?")
        images = [p for p in parts if p["type"] == "image_url"]
        assert [p["image_url"]["url"] for p in images] == [
            "data:image/jpeg;base64,AAA",
            "data:image/jpeg;base64,BBB",
        ]

    def test_prompt_and_how_to_read_it_come_first(self):
        parts = timeline_to_content(self.timeline(), "What happens?")
        assert parts[0]["type"] == "text"
        assert parts[0]["text"].startswith("What happens?")
        assert "same moment" in parts[0]["text"]

    def test_frames_without_speech_still_work(self):
        """A silent clip, or --no-audio: frames alone, still stamped.

        parts[0] is skipped: it is the header, which explains what 'said:'
        means and so contains the word without being a speech entry.
        """
        silent = Timeline(frames=[(0.0, "data:image/jpeg;base64,AAA")], speech=[])
        parts = timeline_to_content(silent, "Describe it.")
        assert any(p["type"] == "image_url" for p in parts)
        assert not any("said:" in p.get("text", "") for p in parts[1:])
        assert any("on screen:" in p.get("text", "") for p in parts[1:])


class TestToolDiscovery:
    """Finding ffmpeg without relying on PATH.

    On Windows a fresh install only reaches PATH in terminals opened after
    it, so PATH alone means the first run after installing always fails.
    """

    def test_unset_variables_are_skipped(self):
        assert _expand(r"%NO_SUCH_VARIABLE_HERE%\bin") == []

    def test_missing_directory_yields_nothing(self):
        assert _expand(r"C:\definitely\not\here\bin") == []
        assert _expand(r"C:\definitely\not\here\*\bin") == []

    def test_real_directory_is_returned(self, tmp_path):
        assert _expand(str(tmp_path)) == [tmp_path]

    def test_wildcards_match_across_components(self, tmp_path):
        """The winget path has a hash and a version, so two wildcards deep."""
        target = tmp_path / "Gyan.FFmpeg_abc123" / "ffmpeg-9.1-full_build" / "bin"
        target.mkdir(parents=True)
        (tmp_path / "Other.Package" / "x" / "bin").mkdir(parents=True)
        assert _expand(str(tmp_path / "Gyan.FFmpeg*" / "*" / "bin")) == [target]

    def test_files_are_not_mistaken_for_directories(self, tmp_path):
        (tmp_path / "bin").write_text("not a directory", encoding="utf-8")
        assert _expand(str(tmp_path / "bin")) == []

    def test_override_is_searched_first(self, tmp_path, monkeypatch):
        monkeypatch.setenv("QUIZGECKO_FFMPEG_DIR", str(tmp_path))
        assert _candidate_dirs()[0] == tmp_path

    def test_missing_tool_explains_the_stale_shell(self, monkeypatch):
        """The usual cause is a shell older than the install, so say so."""
        monkeypatch.setattr(video_module.shutil, "which", lambda _name: None)
        monkeypatch.setattr(video_module, "_FFMPEG_DIR_GLOBS", ())
        monkeypatch.delenv("QUIZGECKO_FFMPEG_DIR", raising=False)
        video_module._tool.cache_clear()
        try:
            with pytest.raises(FfmpegMissingError) as caught:
                video_module._tool("ffmpeg")
        finally:
            video_module._tool.cache_clear()
        message = str(caught.value)
        assert "winget install Gyan.FFmpeg" in message
        assert "old PATH" in message
        assert "QUIZGECKO_FFMPEG_DIR" in message


def test_default_budget_is_what_the_examples_assume():
    """The examples import this rather than repeating 40."""
    assert DEFAULT_FRAME_BUDGET == 40
    assert choose_frame_rate(HOUR, []).frame_count <= DEFAULT_FRAME_BUDGET
