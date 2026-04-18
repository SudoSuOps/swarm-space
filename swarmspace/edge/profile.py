"""Edge-profile skill chain.

Edge devices (Jetson Nano / Orin Nano / ZimaBoard / low-power Ubuntu) run
the lightweight subset: capture, transcribe, segment, package. Tribunal +
graph + export stay on the main node.
"""

EDGE_PROFILE_SKILLS = [
    "space_capture",
    "space_transcribe",
    "space_segment",
]
