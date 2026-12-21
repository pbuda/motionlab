# Motion Lab

[Open Motion Lab](https://pbuda.github.io/motionlab/) · [Review guide](https://pbuda.github.io/motionlab/#guide) · [Roadmap](https://pbuda.github.io/motionlab/#roadmap)

Motion Lab is a project for artists and software agents building and reviewing 3D characters. The goal is to compare an editable, film-quality character with its game variants in the same pose, lighting and camera. Can a teammate reopen the exact moment when a sleeve catches a thumb or a foot starts to slide?

**Motion Lab 0.4** · [Try API v1](https://pbuda.github.io/motionlab/api.html) · [Read the registry](https://pbuda.github.io/motionlab/api.json) · [Mark a pose in chat](#point-to-a-pose-in-chat) · [Review a correction](#review-a-correction)

The skill, CLI and Python API work offline. A mounted preview has its own JavaScript controller. A live MCP server and direct scene editing are future work.

## Practice in the interactive guide

The [3D guide](https://pbuda.github.io/motionlab/) uses the same viewer and synthetic robot as the local skill. Each exercise checks your actions and explains the result. Open any lesson directly or choose **Next lesson** to continue with your notes.

| Lesson | Try it |
| --- | --- |
| [Foot support](https://pbuda.github.io/motionlab/) | Start at frame 14, then advance once to see both planned contacts. |
| [Compare GLB animations](https://pbuda.github.io/motionlab/compare-glb-animations.html) | Switch from Split view to Changes only at frame 15. The right arm turns orange. |
| [3D annotations](https://pbuda.github.io/motionlab/annotate-3d-poses.html) | Click the mesh or choose Mark right arm. Save a note, change frames and use Go to. |
| [Review a correction](https://pbuda.github.io/motionlab/review-animation-revisions.html) | Inspect the overlay, choose a verdict and check Frame data. |

The exercises run in the browser without installation. Reloading clears notes, progress and the decision. The guide does not upload feedback. Each lesson also has readable instructions without JavaScript. If WebGL 2 is unavailable, try the [2D example](https://pbuda.github.io/motionlab/#demo).

## Try the 3D viewer locally

Use Python 3.10+ and a browser with WebGL 2 and gzip decompression streams. No package install is needed. From the checkout, choose a new output directory.

```sh
python -B skills/motionlab/scripts/example.py local
python -B skills/motionlab/scripts/motionlab.py inspect local/current.glb
python -B skills/motionlab/scripts/motionlab.py preview local/current.glb --standalone -o local/single.html
python -B skills/motionlab/scripts/motionlab.py preview local/current.glb --metadata local/plan.json --reference local/reference.glb --standalone -o local/pair.html
```

Open `local/pair.html` to orbit, zoom and compare the two animations. Pause Walk and step across frames 14–16 to see the planned support switch. Toggle **B · After** to review A on the same mesh. To reopen a specific sample, add `--clip Walk --frame 15 --camera feet --variant A` and choose a new output name. Outputs are self-contained and include a copy of the visual data. Handle them like the original models.

### Use from another project

Run `python -B install.py` once to copy the self-contained [motionlab skill](skills/motionlab/SKILL.md) into your local Codex skills directory. The installer respects `CODEX_HOME` and accepts `--home PATH` for isolated tests. It refuses to overwrite a different installation. To update, move the old skill outside the skills directory before installing again.

In a new Codex session with the skill available, ask `$motionlab` to review your file. The skill uses the host's visualization support for inline playback. The repository also contains a skills-only plugin manifest. The installer installs the skill directly. No MCP service is started.

From any directory, use the absolute path to the installed `scripts/motionlab.py`. Omitting `--standalone` produces an inline fragment under 1,000,000 bytes. Select clips first, then consider `--grid-mm 8` or a larger value. Dense geometry, thin details and fingers are best reviewed with the unclustered standalone version.

## API v1

Start with the [interactive reference](https://pbuda.github.io/motionlab/api.html). Run `session.show` on Walk at frame 15, then change the frame to 16. The planned support switches from both feet to the right foot. Run `selection.markJoint` and then `annotations.add` to attach a note. Reload to clear the demo.

Choose `motion.select` to see the clips loaded for this robot. Click **Walk** or **Salute** to update the JSON, then **Run request** to play it. Try typing `"bow"` as the motion value. The console lists the exact case-sensitive names and lets you repair the request with one click. The parameter controls use the viewer's live capabilities for clips, frame bounds, cameras and joints. Other models can offer different values. Expand **More parameters** for optional pose settings. You can also edit the JSON directly. A valid joint name still needs a matching surface for a marker.

| Runtime | Operations | Discovery |
| --- | --- | --- |
| Local | Inspect GLBs, create previews, replay reviews, compare revisions and audit markers | `motionlab.capabilities()` or `python -B motionlab.py capabilities --json` |
| Viewer | Read or set a pose, control playback, camera and A/B, mark a joint, add a note and record a decision | `host.motionlab.capabilities()` on the loaded viewer includes its clips, cameras, joints and comparison availability |

Both use [one request format](docs/request.schema.json). Supply exactly `apiVersion`, `method` and `params`, including `{}` for methods without arguments. Discover the installed version before using published examples. Callers should check `ok` in the [response](docs/response.schema.json), handle `error.code` and allow new result fields. API version 1 and [review formats](docs/review.schema.json) 2 and 3 have independent versions. Regenerate older HTML or replay a saved pause to get the 0.4 controller.

### Local calls

After generating the sample above, save this as `local/request.json` and run the commands from the repository root. Paths resolve from the working directory. Only run trusted requests. Notes, decisions and review snapshots are data.

```json
{"apiVersion":1,"method":"model.inspect","params":{"glb":"local/current.glb"}}
```

```sh
python -B skills/motionlab/scripts/motionlab.py call local/request.json
python -B skills/motionlab/scripts/motionlab.py schema request
```

Use `call -` for one UTF-8 request on stdin (up to 1 MiB). The reply on stdout contains the source hash, joints and clips for this example. Exit 0 means the call succeeded. Exit 2 indicates a rejected call. For `markers.audit`, inspect `result.passed` for the measurement outcome. The direct `audit` command exits 1 on failed measurements. Existing CLI commands keep their unwrapped reports. Use `schema response` and `schema review` for the other schemas.

Python callers can import the module from the trusted skill's `scripts` directory. From the repository root run the following in Python.

```python
import sys
sys.path.insert(0, "skills/motionlab/scripts")
import motionlab

reply = motionlab.call({"apiVersion": 1, "method": "model.inspect",
                        "params": {"glb": "local/current.glb"}})
print(reply["result"]["clips"] if reply["ok"] else reply["error"])
```

### Viewer calls

Register a listener before loading a generated preview in a page. For an existing viewer use its root element's `motionlab` property. No HTTP service is involved.

```js
document.addEventListener("motionlab:ready", event => {
  const lab = event.detail
  const reply = lab.call({apiVersion: 1, method: "session.show",
    params: {motion: "Walk", frame: 15, view: "feet", paused: true}})
  console.log(reply.ok ? reply.result : reply.error)
})
```

`session.show` starts with fresh camera and playback settings and clears the active point. To preserve the camera while pausing at a frame, use `motion.seekFrame`. The last valid frame is `frames` inclusive. A successful call returns a detached snapshot. Listen for bubbling `motionlab:change` events for saved changes and `motionlab:error` for initialization failures. Use `session.get` to poll during playback. Page scripts can call their own mounted viewer. The agent in chat relies on the selection delivered by its host.

Check `unsupported_version`, `unknown_method` and `wrong_runtime` against discovery. For `invalid_request` or `invalid_params`, check the schema and the model's available clips and cameras. Save or cancel the open note for `busy`. Check for a missing reference or surface selection for `unavailable`. Local failures distinguish missing files, existing outputs, I/O errors and invalid data. Use a fresh output path. Review data is limited to 16 KiB, with up to eight notes of 240 UTF-16 units each. See `limits` for the smaller byte budgets reserved for notes and host delivery.

### Point to a pose in chat

Pause, drag to orbit and scroll to zoom. Click a body part to pause and mark a point on its surface. The label shows the joint with the strongest influence there. Switch A/B to follow the same point or use **Clear** to remove it. Changing clips clears the marker.

After **View saved**, type your feedback in chat. The client can attach the latest selection to your message. Saving a view does not send a message or stream the screen. If the selection is missing, **Discuss frame** requests a review with the frame data. Offline, use **Frame data** and paste the selection into chat. It contains clip and joint names, file hashes and camera values. Keep private reviews in the intended conversation.

**Try it with the sample robot.** Select **Salute**, **B · After** and **Isometric**. Pause at frame 26 and mark the robot’s right upper arm. Ask “Which part am I pointing to?” In a verified Codex session, the next message carried the paused pose at 0.867 s and the marker on `arm.R`. You can now describe the correction without repeating the frame or camera. A selection alone never edits the character.

**If several previews are open**, the message can include older views too. Match the selection to its original preview before applying feedback. Use **Discuss frame** on the intended view if the choice is unclear.

To reproduce a review, keep the original HTML and save the frame data as `local/selection.json`. This example uses the standalone pair above.

```sh
python -B skills/motionlab/scripts/motionlab.py replay local/pair.html --state local/selection.json --glb local/current.glb --reference local/reference.glb --standalone -o local/paused.html
```

Omit `-o` for a JSON report only. Use `--state -` to read JSON from standard input. Replay checks the preview identity, paused pose and marker against the packed data. It verifies each supplied GLB by SHA-256. A changed input requires a new review. The point belongs to the displayed mesh, which may have been simplified. The camera and frame can be restored without any source files.

## Review a correction

1. In the sample pair, click the right arm in **Salute**. Choose **Add note**, type “Bring the elbow forward as the hand rises” and choose **Save note**. Mark a second point in another frame. Numbered marks follow the mesh throughout their clip, including when a surface turns away. The list retains notes from other clips. **Clear** removes the active selection. **Delete** removes a saved note.
2. Choose **Go to 1** to restore the pose and camera. **Edit** changes the text and keeps the original point. Save up to eight notes of 240 characters each within the host’s state limit. Only saved notes are shared. Keep them free of secrets. Use **Discuss frame** or copy **Frame data** if the next message omits the notes.
3. Save **Frame data** from the original pair as `local/selection.json`. The sample generator includes a separate correction to the right upper arm. Compare that export with the reviewed B using the following command.

```sh
python -B skills/motionlab/scripts/motionlab.py revise local/pair.html --state local/selection.json --glb local/current.glb --candidate local/correction.glb --metadata local/correction.json --standalone -o local/revision.html
```

Open `local/revision.html`. The previous B is now **A · Before** and the correction is **B · After**. The revision opens paused on the reviewed frame. Add `--play` to play from there. Inspect Salute near frame 15. The right elbow moves forward, while Walk stays unchanged.

| Mode | How to read it |
| --- | --- |
| Single | Toggle A/B in place with a shared camera and clock. |
| Overlay | Blue shows A over solid B. Click to mark B. |
| Split view | A on the left and B on the right. Click either side to choose the pose for a note. |
| Changes only | Orange shows B where interpolated vertex displacement from A reaches 2 mm. An empty view can mean no visible movement above the threshold. This compares sampled surfaces, including motion inherited from parent joints. |

**Accept B** and **Revise B** record a decision for B in the review. Click again to clear it. Neither action updates files or sends a message. The agent can inspect the decision and each note with `replay`. Give the agent the intended change in chat and work on a separate export.

**Transfer limits.** The CLI verifies the original B hash, rig, packed mesh, materials and clip timing. It preserves the orbit, zoom, clock, floor offset and surface points. The new comparison tracks A. All carried notes now open on A (previous B) in Single mode. Keep the prior review to revisit its older A. The decision resets for each candidate. Supply the candidate’s own support plan or expect unknown support. If the mesh or timing changes, make a fresh review. The command consumes an existing corrected GLB and leaves both inputs untouched.

### What the preview represents

- One shared skin with up to 200 joints, triangle primitives, normals, up to four influences and local TRS channels. Each channel is sampled on its own key times using STEP, LINEAR or CUBICSPLINE interpolation. The preview uses a common playback rate, 30 fps by default. Supply `--fps` or a matching plan for another rate.
- The renderer uses base colors and metallic factors. It omits textures and simulation. It quantizes weights, normals and motion. Optional grid clustering merges vertices per primitive and dominant joint. It can change the silhouette. Unsupported inputs include sparse accessors, morph targets, additional skins and required extensions.
- A/B requires the same joint layout, bind transforms, clip names and durations. Both variants use the current mesh. The shared camera and ground follow B for a preview and the original motion A for a revision. Use `--root NAME` for an ambiguous tracking joint.
- The support plan is optional. Its windows are inclusive, and `frames` is the final sample index. Missing windows are unknown. The plan applies only to B. The [marker auditor](skills/motionlab/scripts/audit_motion.py) separately checks world-space samples supplied as JSON. It does not derive foot contacts from the preview.

### Verification

Run `python -B -m unittest discover -s tests` for the offline CLI, installer, negative controls and marker checks. The optional `node tests/viewer.cjs` test needs Playwright available to Node and Chrome installed. It exercises WebGL, transport controls, the loop seam, camera changes, same-frame A/B, simulated host callbacks and a pixel comparison after replay.

The GLB reader, sampling, compact motion encoding, WebGL preview and marker checks were adapted from internal animation research. The example generator builds original geometry and motion from code. No game files or third-party viewer runtime are bundled. Distribution terms still need review.

## Planned character workflow

1. Keep the high-detail Blender source editable. Track which revision produced each export, including GLB previews.
2. Compare the face, hair, hands and clothing in a locked close-up. Switch to the game camera to check silhouette, gesture timing and ground contact.
3. Extend annotated reviews with visible layers and a link to the editable source. Expose the same operations through MCP.

## Try the public 2D example

Open [the live example at frame 18](https://pbuda.github.io/motionlab/?frame=18&variant=B#demo). No install or build is required.

1. Move to frame 18. Switch between **A · Fixed** and **B · Sliding**. The ankle moves 80 mm along the floor while the rest of the pose stays in phase.
2. Select **Copy frame link**. Open the link in another browser tab and check the frame and variant. A local address works only where the same files or server are available. Share only hosted links publicly.
3. Return to frame 6. Both variants should read 0 mm.

Read the [review guide](https://pbuda.github.io/motionlab/#guide) for the measurement and its limits. See the [roadmap](https://pbuda.github.io/motionlab/#roadmap) for the proposed 3D workflow.

## Documentation

Document each feature in the same commit as its implementation. Include a working example, expected result and limitations. Follow the [project instructions](AGENTS.md#document-every-feature-when-you-implement-it) for the guide, agent workflow and verification.

GitHub Pages publishes `docs/` from the `main` branch. Keep links within the site relative so it works from a checkout and under the project URL.

The [registry](skills/motionlab/scripts/ml_contract.py) defines methods, limits and schemas. [Local operations](skills/motionlab/scripts/ml_core.py) run behind the [Python and CLI interface](skills/motionlab/scripts/motionlab.py). The [viewer controller](skills/motionlab/assets/controller.js) implements browser methods. Keep the registry and handlers aligned. Install the optional Python test package `jsonschema` to validate the examples and replies against Draft 2020-12.

Edit `guide/page.html` for lesson layout and `guide/api.html` for the API page. Each entry in `guide/lessons.json` includes copy, search metadata, a starting view, preparation commands, a goal and controls. The lesson runner in `docs/guide.js` calls the public viewer API and checks snapshots. After changes to these sources, the robot or viewer, rebuild and verify the site.

```sh
python -B build_guide.py
python -B build_guide.py --check
node tests/guide.cjs
```

Commit the generated files with the sources. The build creates a fresh synthetic example in a temporary directory. It emits the viewer bundle, four lessons, the interactive reference, registry, three schemas and [sitemap](https://pbuda.github.io/motionlab/sitemap.xml). Each lesson includes its own canonical URL, description, social preview and LearningResource metadata. The shared preview image shows the synthetic demo. Keep private captures out of Pages. If the site moves, update `BASE` in the builder and the expected site URL in the test.

The browser test uses Chrome and Playwright. It checks all four exercises, history navigation, six widths, the 2D fallback and page metadata before JavaScript runs. After deployment, run `node tests/guide.cjs --live` to check the published site.

To preview changes locally, open [docs/index.html](docs/index.html) in a browser or run the following command at the repository root and visit [localhost](http://127.0.0.1:8000/).

```sh
python -m http.server 8000 --bind 127.0.0.1 --directory docs
```

When reporting an issue, include the browser, variant, frame, expected reading and actual reading. Use the bundled example whenever possible. Keep private models, game footage, local paths and credentials out of public reports.

## Search visibility

The [Search Console property](https://search.google.com/search-console?resource_id=https%3A%2F%2Fpbuda.github.io%2Fmotionlab%2F) uses the HTTPS URL prefix of the project. Its public verification tag lives in `guide/page.html`. Keep it in the static HTML after verification. The hosting site's [robots.txt](https://pbuda.github.io/robots.txt) points to the [project sitemap](https://pbuda.github.io/motionlab/sitemap.xml). Submit that sitemap in the property and inspect the home page to check indexing. The verification tag by itself collects no visitor counts. Forks should replace or remove the tag and change the project URL.

The guide builder also emits [sitemap.txt](https://pbuda.github.io/motionlab/sitemap.txt) from the same five canonical URLs. Use it as a fallback submission if Search Console cannot fetch the XML file. Verify the last read and discovered page count in the Sitemaps report. A successful submission alone does not confirm indexing.

## Public guide analytics

Only the five published guide and API pages at `https://pbuda.github.io/motionlab/` use [GoatCounter](https://pbuda.goatcounter.com/). Local files, the installed skill, generated previews, other origins and browser automation are excluded. The counter also skips browsers reporting Do Not Track or Global Privacy Control. Blocking analytics does not affect the exercises.

The local [counter code](docs/usage.js) uses the [GoatCounter count endpoint](https://www.goatcounter.com/help/pixel) without cookies or a third-party script. A request exposes normal connection information to the provider. Page paths come from a fixed list. For a few search and GitHub referrers we report only the origin. Full URLs, query strings, hashes, notes, models, verdicts, parameter values and error messages are excluded.

| Metric | What counts |
| --- | --- |
| Page view | Initial load or a change of lesson, including history navigation |
| `viewer-ready` | Successful initialization of the sample 3D viewer |
| `lesson-N-start` / `lesson-N-complete` | Opening a lesson or retrying after completion / meeting its goal |
| `api-METHOD-ok` / `api-METHOD-error` | A manual console run. Unrecognized methods and malformed JSON use `unknown` |
| `open-github` / `open-install` | Following the repository or installation link. These clicks do not confirm installation |

Run `node tests/usage.cjs` to check requests with Playwright and Chrome. The test intercepts analytics and replays the captured options across two local HTTP origins. This catches browser-level delivery failures without sending artificial traffic to the provider. Use `--live` to check published assets with the same isolation. GoatCounter supports CORS, so use `mode: 'cors'` with `redirect: 'error'`. The Fetch standard rejects that redirect policy in no-cors mode. Never include these scripts in private review files.

## Repository traffic

Maintainers with traffic access can run `python -I archive_traffic.py PRIVATE_FOLDER` using an authenticated GitHub CLI. Use `--gh PATH` to select an executable. Choose a private folder outside any checkout. Each run fetches views, clones, popular paths and referrers from [GitHub Traffic](https://github.com/pbuda/motionlab/graphs/traffic). It saves a JSON snapshot per UTC day and updates `daily.csv` by date, including corrections to overlapping days. A failed fetch leaves prior files intact.

Schedule daily on a trusted machine with the user's own GitHub login. The machine needs network access and a successful run within each 14-day window. Long gaps may lose data. Daily unique counts overlap. Use the snapshot totals for the corresponding window. Clones may include automation. GitHub Pages usage is measured separately.

## License

A license has not yet been selected.
