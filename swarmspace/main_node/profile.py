"""Which skills run in the main-node profile, in order."""

MAIN_PROFILE_SKILLS = [
    "space_capture",
    "space_transcribe",
    "space_segment",
    "space_topic_map",
    "space_claim_extract",
    "space_voice_score",
    "space_tribunal",
    "space_graph_update",
    # space_signal_memo + space_dataset_export run on demand, not in the
    # ingest pipeline.
]
