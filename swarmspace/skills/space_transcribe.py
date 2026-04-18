"""Skill: space_transcribe — produce a normalised transcript text from the artifact.

If the artifact already carries a `transcript`, it's a pass-through. If it
carries a local `audio_path`, we expect a sidecar transcriber (whisper.cpp /
faster-whisper / nemo). The contract is: produce the same `transcript` string
one way or another. Wiring whisper is left as the obvious next step.
"""

from __future__ import annotations

from .base import Skill, SkillContext, SkillResult, register


@register
class SpaceTranscribe:
    name = "space_transcribe"
    version = "0.1.0"
    profile_tags = ("edge", "main")

    def run(self, ctx: SkillContext) -> SkillResult:
        meta = ctx.inputs.get("space_meta") or {}
        transcript = meta.get("transcript")

        if transcript:
            return SkillResult(
                ok=True,
                outputs={"transcript": transcript, "space_meta": meta},
                receipts={"skill": self.name, "mode": "passthrough"},
            )

        audio_path = meta.get("audio_path")
        if audio_path:
            return SkillResult(
                ok=False,
                errors=[
                    "audio path supplied but no transcriber wired. "
                    "Plug whisper.cpp / faster-whisper here and emit a `transcript` string."
                ],
                receipts={"skill": self.name, "mode": "audio", "audio_path": audio_path},
            )

        return SkillResult(ok=False, errors=["no transcript and no audio_path"])
