# Motion Lab

## Push changes immediately

- Commit each completed change and push it to `origin/main` immediately, including documentation and tests. Verify the remote commit. Local development and testing do not suspend this rule.
- Keep private game assets, session data and credentials out of Git. If the user explicitly requests a local-only change, keep that change local.

## Document every feature when you implement it

- Define API operations and limits in `skills/motionlab/scripts/ml_contract.py`. Add a runtime handler, a working example and tests for success and rejection. Use the public controller and saved snapshots in lessons. Keep private renderer internals out of the guide. Run `python -B build_guide.py --check` and the Python suite before publishing.

- Include documentation in the same commit as each new feature or behavior change. A feature is complete once its documentation and verification are up to date.
- Update the relevant README instructions and examples. Keep the guide in `docs/` current for user-facing changes and `skills/motionlab/SKILL.md` current for changes to agent workflows. Move delivered work out of the roadmap.
- Explain how to use the feature, what result to expect and any limitations or fallback. Distinguish the local build from the published demo. Use synthetic examples and keep private review data out of the repository.
- Run the documented steps, verify affected links and report what you tested. Identify anything that still needs a real client or an external service.
- For interactive features, add or update a hands-on exercise when practical. Keep the public examples synthetic. Rebuild the Pages guide with `python -B build_guide.py` after changing its sources, the sample robot or the viewer. Run `node tests/guide.cjs` and check the deployment.

## Presenting character animation in Codex

- Lead character reviews with an interactive 3D preview embedded in the reply. Start with the animated character visible and playing. Use English labels for the controls.
- Provide orbit and zoom, clip and camera selectors, play and pause, slow motion, a scrubbable timeline and single-frame stepping in both directions. Stepping pauses playback.
- For locomotion, show support for each foot separately. Distinguish planned contact from measured contact and indicate when data is missing.
- For revisions, let the reviewer switch A/B without changing the frame, camera, scale or lighting. Keep both versions aligned to the same event when their timing differs.
- Offer a full local viewer or a video as optional extras. Open a separate window only on explicit request.
- If the preview needs a lighter mesh or sampled animation, disclose the differences that affect review. Keep private models, project data and session files out of the public repository, Pages and CI.
