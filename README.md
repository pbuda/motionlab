# Motion Lab

[Open Motion Lab](https://pbuda.github.io/motionlab/) · [Review guide](https://pbuda.github.io/motionlab/#guide) · [Roadmap](https://pbuda.github.io/motionlab/#roadmap)

Motion Lab is a project for artists and software agents building and reviewing 3D characters. The goal is to compare an editable, film-quality character with its game variants in the same pose, lighting and camera. Can a teammate reopen the exact moment when a sleeve catches a thumb or a foot starts to slide?

**Current status** — Interactive documentation prototype. The browser example uses an original, synthetic 2D stride. The 3D viewer, file import, command line and Model Context Protocol (MCP) server are planned.

## Planned character workflow

1. Keep the high-detail Blender source editable. Track which revision produced each export, including GLB previews.
2. Compare the face, hair, hands and clothing in a locked close-up. Switch to the game camera to check silhouette, gesture timing and ground contact.
3. Share a review bookmark. An animator in the viewer and an agent using the CLI or MCP should be able to reproduce the same comparison and identify which data is missing.

## Try the example

Open [the live example at frame 18](https://pbuda.github.io/motionlab/?frame=18&variant=B#demo). No install or build is required.

1. Move to frame 18. Switch between **A · Fixed** and **B · Sliding**. The ankle moves 80 mm along the floor while the rest of the pose stays in phase.
2. Select **Copy frame link**. Open the link in another browser tab and check the frame and variant. A local address works only where the same files or server are available. Share only hosted links publicly.
3. Return to frame 6. Both variants should read 0 mm.

Read the [review guide](https://pbuda.github.io/motionlab/#guide) for the measurement and its limits. See the [roadmap](https://pbuda.github.io/motionlab/#roadmap) for the proposed 3D workflow.

## Documentation

GitHub Pages publishes `docs/` from the `main` branch. Keep links within the site relative so it works from a checkout and under the project URL.

To preview changes locally, open [docs/index.html](docs/index.html) in a browser or run the following command at the repository root and visit [localhost](http://127.0.0.1:8000/).

```sh
python -m http.server 8000 --bind 127.0.0.1 --directory docs
```

When reporting an issue, include the browser, variant, frame, expected reading and actual reading. Use the bundled example whenever possible. Keep private models, game footage, local paths and credentials out of public reports.

## License

A license has not yet been selected.
