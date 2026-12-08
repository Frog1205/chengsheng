from app.mapping import cosyvoice_pitch, cosyvoice_volume, edge_pitch, edge_rate, semitone_from_hz, speed_factor
from app.subtitles import Cue, build_srt, fit_cues, group_words
from app.textutil import pause_ms_from, speech_runs, split_script, subtitle_text


def test_split_sentences_pauses_and_tags():
    segments = split_script(
        "如果你也觉得现在的配音一听就是在念稿，那你大概懂我今天想说什么。\n"
        "我更在意的是，这句话像不像你自己会讲出口。[笑]\n"
        "先把结论放前面。[停顿 0.5秒]\n"
        "再把理由慢慢讲给朋友听。"
    )
    kinds = [segment["type"] for segment in segments]
    assert kinds == ["speech", "speech", "speech", "pause", "speech"]
    assert segments[1]["text"].endswith("[笑]")
    assert segments[3]["ms"] == 500
    assert "再把理由" in segments[4]["text"]


def test_long_sentence_breaks_on_commas():
    text = "这是一个很长的句子，" * 12
    segments = split_script(text)
    assert len(segments) > 1
    assert all(segment["type"] == "speech" for segment in segments)
    assert all(len(segment["text"]) <= 90 for segment in segments)


def test_pause_units():
    assert pause_ms_from(None, None) == 400
    assert pause_ms_from("0.6", "秒") == 600
    assert pause_ms_from("500", "ms") == 500
    assert pause_ms_from("0.4", None) == 400


def test_tag_modes():
    text = "先说结论。[笑]然后停一下。[叹气]"
    edge_runs, edge_report = speech_runs(text, "edge")
    assert edge_report.stripped == 2
    assert "[笑]" not in edge_runs[0]["text"]
    assert "先说结论" in edge_runs[0]["text"]

    mini_runs, mini_report = speech_runs(text, "minimax")
    assert mini_report.mapped == 2
    assert "(laughs)" in mini_runs[0]["text"]
    assert "(sighs)" in mini_runs[0]["text"]

    breeze_runs, breeze_report = speech_runs(text, "breeze")
    assert breeze_report.kept == 2
    assert "[笑]" in breeze_runs[0]["text"]
    assert "[叹气]" in breeze_runs[0]["text"]
    assert "[笑]" not in subtitle_text(text)


def test_inline_pause_becomes_silence_run():
    runs, _report = speech_runs("先说这一句。[停顿 0.7秒]再说下一句。", "edge")
    assert [run["kind"] for run in runs] == ["speech", "pause", "speech"]
    assert runs[1]["ms"] == 700


def test_srt_groups_and_stays_inside_duration():
    words = [(0, 400, "今天"), (400, 900, "想把"), (900, 1400, "一件事"), (1400, 2000, "说清楚。")]
    cues = fit_cues(group_words(words, max_chars=8), 2000)
    srt = build_srt(cues)
    assert srt.startswith("1\n00:00:00,000 -->")
    assert "说清楚。" in srt
    assert cues[-1].end_ms <= 2000
    assert cues[0].start_ms < cues[-1].end_ms


def test_srt_scales_when_words_run_past_the_file():
    cues = fit_cues([Cue(0, 5000, "太长了")], 2500)
    assert cues[0].end_ms <= 2500
    assert "00:00:02,500" in build_srt(cues) or cues[0].end_ms == 2500


def test_slider_mapping():
    assert edge_rate(-6) == "-6%"
    assert edge_pitch(2) == "+2Hz"
    assert speed_factor(12) == 1.12
    assert semitone_from_hz(5) == 2
    assert cosyvoice_volume(0) == 50
    assert 0.5 <= cosyvoice_pitch(5) <= 2
