"""Core pipeline tests: deterministic stages must behave deterministically."""

from __future__ import annotations

from swarmspace.pipeline import extract as ex, ingest as ig, segment as sg, tribunal as tr

TRANSCRIPT = """\
[00:00:05] @alice: The Fed will cut rates twice in 2026. CPI services are slowing and the dot plot confirms it. We saw 3.1 percent inflation in March.
[00:00:30] @bob: I disagree. Inflation is sticky and the Fed will hold. Anyone modeling cuts is modeling hope, not data.
[00:01:00] @alice: But the data says otherwise. The Trepp report shows industrial DSCR at 1.6 which means lenders are extending instead of foreclosing.
[00:01:35] @carol: Both of you are missing the point. The wall of debt is 2.2 trillion only if every loan extends at the same rate. Actual cash maturities are closer to 800 billion.
"""


def test_parse_transcript_extracts_speakers_and_turns():
    turns = ig.parse_transcript(TRANSCRIPT)
    assert len(turns) == 4
    assert turns[0].speaker_handle == "@alice"
    assert turns[1].speaker_handle == "@bob"
    assert turns[3].speaker_handle == "@carol"
    assert all(t.text for t in turns)


def test_segment_preserves_speaker_turns():
    turns = ig.parse_transcript(TRANSCRIPT)
    blocks = sg.segment(turns)
    assert len(blocks) >= 4
    handles = [b.speaker_handle for b in blocks]
    assert "@alice" in handles and "@bob" in handles and "@carol" in handles


def test_extract_speakers_unique():
    turns = ig.parse_transcript(TRANSCRIPT)
    blocks = sg.segment(turns)
    speakers = ex.extract_speakers(blocks)
    assert set(speakers.keys()) == {"@alice", "@bob", "@carol"}


def test_extract_claims_finds_assertive_sentences():
    turns = ig.parse_transcript(TRANSCRIPT)
    blocks = sg.segment(turns)
    claims = ex.extract_claims(blocks)
    assert len(claims) >= 3
    # at least one numeric claim should be tagged as 'data'
    assert any(c.claim_type == "data" for c in claims)


def test_extract_objections_picks_up_disagreement():
    turns = ig.parse_transcript(TRANSCRIPT)
    blocks = sg.segment(turns)
    objections = ex.extract_objections(blocks)
    assert any(o.speaker_handle == "@bob" for o in objections)


def test_scoring_is_in_unit_interval_and_grades_assigned():
    turns = ig.parse_transcript(TRANSCRIPT)
    blocks = sg.segment(turns)
    claims = ex.extract_claims(blocks)
    objections = ex.extract_objections(blocks)
    quotes = ex.extract_quotes(blocks)
    block_scores = tr.score_blocks(blocks, claims, objections, quotes)
    for bs in block_scores:
        for f in (
            bs.transcript_quality, bs.signal_density, bs.novelty,
            bs.disagreement_richness, bs.actionability, bs.truth_risk,
            bs.quote_quality, bs.signal_score,
        ):
            assert 0.0 <= f <= 1.0, f"score out of range: {f}"
        assert bs.grade in {"genesis", "honey", "cluster", "cell", "propolis"}


def test_speaker_scoring_aggregates_blocks():
    turns = ig.parse_transcript(TRANSCRIPT)
    blocks = sg.segment(turns)
    claims = ex.extract_claims(blocks)
    objections = ex.extract_objections(blocks)
    quotes = ex.extract_quotes(blocks)
    block_scores = tr.score_blocks(blocks, claims, objections, quotes)
    speaker_scores = tr.score_speakers(blocks, block_scores, objections)
    handles = {ss.handle for ss in speaker_scores}
    assert handles == {"@alice", "@bob", "@carol"}
    for ss in speaker_scores:
        assert ss.total_blocks >= 1
