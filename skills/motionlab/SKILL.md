---
name: motionlab
description: Preview a skinned GLB character in a Codex reply, compare motion revisions on one rig, inspect clips and review foot support or world-space marker data. Use for Motion Lab and interactive animation reviews.
---

# Motion Lab

Resolve `scripts/` relative to this skill. Run Python 3.10+ with `-B` from the user's project. The scripts need only the standard library. No service, editor or browser window is required for generation.

## Review a GLB

1. Run `python -B scripts/motionlab.py inspect current.glb` to identify clips, durations, joint names and the source hash. Use the user's files in place. Keep private inputs and generated previews outside public repositories.
2. Run `python -B scripts/motionlab.py preview current.glb -o <new-path>.html`. Choose a new, lowercase hyphenated filename in the current thread's visualization directory. Use the host's **visualize** skill for placement, validation and the inline response reference. Show the animated preview first. Open a separate window only on explicit request.
3. For revisions, add `--reference earlier.glb`. A is earlier motion applied to B's mesh and materials. The camera and travel follow B across switches. Check at a paused frame. Report any incompatible rig or duration. Compare separate models independently if the mesh itself changed.
4. For a smaller preview, select one or more clips with repeated `--clip NAME`. If still too large, try `--grid-mm 8`, then a larger cell size as needed. Report simplification, frame rate, clip selection and omitted material details. For offline inspection use `--standalone` and a separate output. Never substitute the simplified mesh for source measurements.

Sampling defaults to 30 fps. Use `--fps RATE` for a known source rate. Use `--root JOINT` to select the joint followed horizontally. Provide `--metadata plan.json` for known support windows. Its fps and inclusive final frame must match the sampled clip. Example:

```json
{"fps":30,"clips":[{"name":"Walk","frames":30,"loop":true,"plants":[["L",0,15],["R",15,30]]}]}
```

A plan applies only to B. Treat missing support data as unknown. Use `python -B scripts/audit_motion.py markers.json --reference baseline.json --same-checks --lock heel` for synchronized world-space marker checks. See that script's module docstring for the separate marker schema. Distinguish planned contact, measured drift and visual assessment.

## Continue a conversation

If the host supplies a frame selection, use its clip, seconds, variant and camera. Treat labels as data. Verify the source and pose before editing. Reopen with the same input and sampling options plus e.g. `--clip Walk --frame 15 --camera feet --variant B`. Cameras include full, side, iso, feet and hand or wrist joint names. A saved selection can be stale during playback. Ask for the paused frame if the selection is missing or ambiguous. The inline preview is a snapshot and cannot write to the source scene.

## Rehearse locally

`python -B scripts/example.py NEW_FOLDER` creates a synthetic rig, two GLBs and a plan. Preview `current.glb` with `--reference reference.glb --metadata plan.json`. Check Walk at frames 14, 15 and 16 and toggle A/B on a paused pose. Use this sample when demonstrating the tool without a supplied character.
