# NeoTokyo moving camera — automatic UE5.4 render

**Status:** implementation committed to GitHub. Not yet executed or rendered
on the user's Unreal Engine installation. A successful MP4 cannot be claimed
until the Windows runner finishes and its output is inspected.

## Purpose

Generate an actual moving 3D camera within the original Level2_Tokyo map,
render a 24-second video at 1280×720 and 24 FPS, and assemble PNG frames
into an MP4 with FFmpeg. This is a conservative **first real render** aimed
at the RTX 3060 Laptop 6 GB. It is not a pre-rendered slide/zoom animatic.

The automation:
- Opens the original Level2_Tokyo world but does **not** save/overwrite it.
- Finds the currently loaded Tokyo street mesh and PlayerStart.
- Estimates a street-level camera path from its road bounds and spawn height.
- Creates a new Level Sequence under `/Game/NeoTokyo/Cinematics/Auto/` with
  a spawnable CineCameraActor, animated transform and a Camera Cut track.
- Renders PNG frames to `Saved/NeoTokyoRenders/<timestamp>/Frames/`.
- Uses FFmpeg to assemble `NeoTokyo_Flythrough.mp4` if FFmpeg is installed.
- Keeps all outputs outside tracked source project; sequence assets are small
  and can be added to GitHub only after visual review.

## How to run (no Unreal UI authoring)

1. GitHub Desktop: update branch `feature/neo-tokyo-optimization-foundation`.
2. **Close UE Editor** to avoid two editor processes using the same project.
3. Double-click `RUN_NeoTokyo_Cinematic.cmd` in the project root on Windows.
4. The runner opens UE5.4 Editor, runs the camera-generation script, starts
   Movie Render Queue, then uses FFmpeg to encode an MP4.
5. The output folder opens if successful.

### Prerequisites

- Windows with UE 5.4.4 at
  `C:\Program Files\Epic Games\UE_5.4\Engine\Binaries\Win64\UnrealEditor.exe`.
  If UE is elsewhere, set environment variable `UE_EDITOR_EXE` to its full path.
- `PythonScriptPlugin`, `EditorScriptingUtilities`, `SequencerScripting`,
  `MovieRenderPipeline` available. This branch enables them in `L1.uproject`.
- Free disk space on the **D drive hosting the project** (rendered PNG frames may
  require multiple gigabytes).
- `ffmpeg.exe` available on PATH, or `FFMPEG_EXE` set to its executable path.
  Without FFmpeg, Unreal can still produce PNG frames but not the final MP4.
- The level's Tokyo street actor and at least one PlayerStart must be loaded
  when the script runs; World Partition may cause an early preflight failure.

## Output

```text
Saved/NeoTokyoRenders/YYYYMMDD_HHMMSS/
  camera_route.json
  pipeline_status.json
  Frames/
    NT_0000.png
    NT_0001.png
    ...
  NeoTokyo_Flythrough.mp4
```

Check `pipeline_status.json`. `render_finished` alone does not guarantee
a good picture: visually inspect the MP4 for clipping through buildings,
missed signage, lighting and framing.

## Known limitations

- The camera route is generated from bounds automatically. This does **not**
  guarantee a collision-free, well-composed, AAA-quality path. It may intersect
  vehicles, facades, props or travel along the wrong orientation if the mesh
  bounds are irregular. Check the first MP4 before increasing resolution.
- The script does not fix known gameplay spawn/collision problems. Movie Render
  Queue's spawnable camera is independent of the playable character.
- Existing lighting, materials, sky and geometry are preserved: previously
  identified visual issues are not silently considered fixed.
- The command launcher and script have been syntax/review checked to the extent
  possible outside UE, but have **not** been run on the user's actual project
  in UE5.4.4. UE Python API/plugin compatibility should be validated from
  `Saved/Logs/L1.log` if any error occurs.
- For RTX 3060 6 GB, begin at 720p. Do not select 4K before confirming RAM,
  VRAM and stable render output.
- Script uses Movie Render Queue's asynchronous PIE executor and the Python
  keep-alive flag, so the launched Editor should exit after render callback.
  On executor failure it may stay open; close it only after reading logs.

## Failure diagnosis

- **No pipeline_status.json**: Unreal Editor did not execute Python; inspect
  installation path, project plugin availability and `Saved/Logs/L1.log`.
- **Stage error**: open JSON for traceback. Script avoids original map writes.
- **No Camera Cut or frames**: check the generated Level Sequence asset,
  plugin state and MRQ configuration API compatibility.
- **Frames exist but no MP4**: install FFmpeg or set FFMPEG_EXE. Frames are safe.
- **Image clips through buildings or looks too high/low**: inspect
  `camera_route.json` and refine the auto-route algorithm; not a collision fix.
- **Camera path and visual quality not good**: treat the resulting video as a
  technical test, not a portfolio final.

### UE5 API reference

This implementation uses Python Editor Script execution, MovieScene
SequenceExtensions spawnable bindings, DoubleChannel keyframes, MoviePipeline
QueueSubsystem and PIEExecutor, documented by Epic for UE5.4.

## Fix for the first reported run (2026-12-08)

The uploaded `pipeline_status.json` showed exactly:

```text
stage: error
Expected 1 loaded street actor, found 0; load World Partition cells first.
```

This means the map opened but the Editor did not load the road's World Partition
actor cell in the automated session. The renderer previously looked only at
currently loaded Editor actors. It did **not** reach Sequence creation or MRQ.

The runner now calls the UE5.4-documented
`WorldPartitionBlueprintLibrary.get_actor_descs()` and `load_actors(GUIDs)`
before looking for road/PlayerStart. To protect 24 GB RAM and 6 GB VRAM, it
refuses maps with more than 400 actor descriptors. This project previously had
about 40 loaded actors, but the complete descriptor count is verified at run time.

It also now installs Movie Render Queue callbacks **before** launching the async
PIE executor to avoid missing early completion/error events.

**Do not manually load World Partition in the UI for this script.** Close the
Editor, pull the new branch, and double-click the same .cmd again. Each run has
a new timestamped folder and the previous JSON is preserved. If the next run
fails, share the newest `pipeline_status.json` (not the older one). The
new error will identify the next API or sequencing issue; success is not
claimed until the PNG/MP4 output exists and has been inspected.

## Fix for repeated loaded-road failure — run 20261208_063838

The second uploaded pipeline_status.json still said:

    Expected 1 loaded street actor, found 0; load World Partition cells first.

So the previous fix did not solve the loaded-actor lookup. This revision
**no longer requires a loaded street actor for the camera route**.

It first reads the street's World Partition ActorDesc bounds and PlayerStart
information (UE5.4 supports get_actor_descs without loading the actor).
When that metadata is missing, it uses the previously logged PlayerStart
coordinate (900,850,92.013) cm and creates a short conservative camera route
along negative Y. The fallback route is an estimate based on this specific
project, and must be visually inspected. The metadata source and path are
written in camera_route.json, including source, descriptor_count and route.

Consequently, a missing loaded actor should no longer halt before Sequencer.
This does not guarantee that the following Sequencer/MRQ calls succeed, nor
that World Partition scene cells will be visible in final render. A new
timestamped render folder retains status of each attempt.

No manual World Partition cell loading is required to attempt this revision.

## Fix for third run (2026-12-08 06:50) — UE5.4 Sequencer API

The uploaded pipeline_status.json reports:
- World Partition lookup succeeded, and camera_route.json contains a valid 5-key route.
- Sequence creation failed at:
  `AttributeError: 'MovieScene3DTransformSection' object has no attribute 'get_channels'`.

Unreal Engine **5.4** exposes `MovieSceneSection.get_all_channels()` and
`MovieSceneSectionExtensions.get_all_channels(section)`, not `get_channels()`.
The camera keyframe generator now uses the documented method with a fallback,
and validates that exactly nine transform channels were returned.
The render has **not** been validated on the user's GPU yet; no PNG/MP4 output
was produced by the failed run.

Next test: pull this commit, close UE, run the same CMD. The new timestamped
output directory will contain either a successful render or a new Python error.
Do not import the JSON into Unreal Content Browser.

## MP4 auto-encode update (2026-12-08)

The user's latest run **successfully rendered 576 frames**, but the previous CMD
could not find FFmpeg. The launcher `RUN_NeoTokyo_Cinematic.cmd` has now been
fully replaced and can complete this part automatically.

- On launch it checks timestamped `Saved/NeoTokyoRenders` directories, newest first.
  If a 576-frame render has no MP4, **it does not rerender UE**.
- It locates FFmpeg via `FFMPEG_EXE`, Windows PATH, the WinGet Links folder,
  or the `Gyan.FFmpeg` package directory.
- If FFmpeg is still absent, it attempts a one-time automatic
  `winget install --id Gyan.FFmpeg ...` using the Windows Package Manager.
  Installation may show permission prompts or fail due to account/network
  restrictions. It does not silently download arbitrary executables.
- It creates `NeoTokyo_Flythrough.mp4` (H.264, 24 FPS, CRF 18), retaining
  all PNG files and preserving earlier render folders.
- When no unencoded frames exist, it runs the existing 24-second UE5.4 camera
  render pipeline and encodes the result.
- `NEOTOKYO_FORCE_RENDER=1` may be set externally if a new render is wanted.

**Use:** GitHub Desktop > Fetch origin > Pull origin, then double-click
`RUN_NeoTokyo_Cinematic.cmd`. To encode the already completed 20261208_120405
run, Unreal Editor does **not** need to open and no manual frame-joining is
required.

This code is committed and reviewed but has **not** yet been executed on the
user's actual Windows system. If Windows Package Manager is unavailable,
FFmpeg must be installed via its trusted distributor. Errors will preserve
frames and display a clear message.
