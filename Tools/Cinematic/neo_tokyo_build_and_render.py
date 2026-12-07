# -*- coding: utf-8 -*-
"""NeoTokyo automated flythrough for Unreal Engine 5.4.4 (Editor Python).

Starts from -ExecutePythonScript; no manual Sequencer/MRQ UI work.
Creates a new, spawnable CineCamera binding and a LevelSequence. Does not
modify or save Level2_Tokyo, original meshes, lights, GameMode, or collision.
Renders a 24-second 720p/24FPS PNG sequence with Movie Render Queue.

IMPORTANT: This is an automation candidate, not tested inside the user's UE
installation. If validation fails, it exits with an explicit error/status.
"""
import json
import math
import os
import traceback
import unreal

MAP_PACKAGE = "/Game/Level2_Tokyo"
SEQ_FOLDER = "/Game/NeoTokyo/Cinematics/Auto"
SEQ_NAME = "LS_NT_AutoFlythrough"
ROAD_PACKAGE = "/Game/MyAsset/Tokyo/TokyoStreet_UVremapping_Streets_ground"
FPS = 24
DURATION_SECONDS = 24
FRAME_COUNT = FPS * DURATION_SECONDS
RENDER_WIDTH = 1280
RENDER_HEIGHT = 720

OUTPUT = os.environ.get(
    "NEOTOKYO_OUTPUT_DIR",
    os.path.join(unreal.Paths.project_saved_dir(), "NeoTokyoRenders", "Latest"))
os.makedirs(OUTPUT, exist_ok=True)
# Give every run a unique asset, avoiding changes to previous cinematic assets.
SEQ_NAME = "LS_NT_AutoFlythrough_" + os.path.basename(os.path.normpath(OUTPUT))
FRAMES = os.path.join(OUTPUT, "Frames")
os.makedirs(FRAMES, exist_ok=True)
STATUS_PATH = os.path.join(OUTPUT, "pipeline_status.json")

# Keep callbacks alive until Movie Render Queue completes.
_executor_ref = None
_finished_callback = None
_render_failed = False


def status(stage, **details):
    record = {"stage": stage, "sequence": SEQ_FOLDER + "/" + SEQ_NAME}
    record.update(details)
    with open(STATUS_PATH, "w", encoding="utf-8") as file:
        json.dump(record, file, indent=2, ensure_ascii=False)
    unreal.log("NEOTOKYO CINEMATIC: " + json.dumps(record, ensure_ascii=False))


def locate_world():
    unreal.EditorLevelLibrary.load_level(MAP_PACKAGE)
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    if not world or "Level2_Tokyo" not in world.get_path_name():
        raise RuntimeError("Could not load Level2_Tokyo in Editor.")
    return world


def _descriptor_text(desc, key):
    try:
        return str(desc.get_editor_property(key))
    except Exception:
        return ""


def _find_world_descriptors():
    """Find actor metadata even if World Partition actors are unloaded."""
    try:
        descriptions = list(unreal.WorldPartitionBlueprintLibrary.get_actor_descs() or [])
    except Exception as exc:
        unreal.log_warning("NEOTOKYO WP descriptor lookup failed: {}".format(exc))
        return None, None, 0
    road = None
    spawn = None
    for desc in descriptions:
        name = (_descriptor_text(desc, "label") + " " +
                _descriptor_text(desc, "name")).lower()
        if "tokyostreet_uvremapping_streets_ground" in name:
            road = desc
        if "playerstart" in name:
            spawn = desc
    unreal.log("NEOTOKYO WP: descs={} road={} playerstart={}".format(
        len(descriptions), bool(road), bool(spawn)))
    # Optional: request just the road's cell. The camera route does NOT
    # depend on loading completion; this avoids the repeated 'found 0' error.
    needed = [d for d in (road, spawn) if d]
    if needed:
        try:
            unreal.WorldPartitionBlueprintLibrary.load_actors(
                [d.get_editor_property("guid") for d in needed])
        except Exception as exc:
            unreal.log_warning("NEOTOKYO WP load_actors failed (route can continue): {}".format(exc))
    return road, spawn, len(descriptions)


def _bounds_from_desc(desc):
    """Return world-space center and half extents, or None."""
    if desc is None:
        return None
    try:
        bounds = desc.get_editor_property("bounds")
        low = bounds.min
        high = bounds.max
        return (
            ((low.x + high.x) / 2.0, (low.y + high.y) / 2.0,
             (low.z + high.z) / 2.0),
            ((high.x - low.x) / 2.0, (high.y - low.y) / 2.0,
             (high.z - low.z) / 2.0)
        )
    except Exception as exc:
        unreal.log_warning("NEOTOKYO WP bounds unavailable: {}".format(exc))
        return None


def choose_camera_route():
    road_desc, spawn_desc, descriptor_count = _find_world_descriptors()
    actor_api = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    actors = list(actor_api.get_all_level_actors())

    # Confirmed in earlier UE5.4 log from this exact project:
    # PlayerStart (900, 850, 92.013) cm. This is a safe fixed anchor,
    # NOT a claim that the road geometry will always be walkable there.
    spawn = (900.0, 850.0, 92.013)
    source = "verified_log_anchor"
    road_bounds = _bounds_from_desc(road_desc)

    for actor in actors:
        if isinstance(actor, unreal.PlayerStart):
            p = actor.get_actor_location()
            spawn = (float(p.x), float(p.y), float(p.z))
            break
    if road_bounds is None:
        for actor in actors:
            if "tokyostreet_uvremapping_streets_ground" not in actor.get_actor_label().lower():
                continue
            center, ext = actor.get_actor_bounds(False)
            road_bounds = ((center.x, center.y, center.z),
                           (ext.x, ext.y, ext.z))
            source = "loaded_actor_bounds"
            break
    else:
        source = "world_partition_actor_descriptor"

    if road_bounds:
        center, ext = road_bounds
        along_y = ext[1] >= ext[0]
        half_length = ext[1] if along_y else ext[0]
        half_width = ext[0] if along_y else ext[1]
        plausible = (350.0 <= half_length <= 50000.0
                     and half_width >= 100.0)
    else:
        plausible = False

    # If actor descriptors/bounds are unavailable, DO NOT abort; make a
    # conservative camera path near the actual previously logged PlayerStart.
    # This allows Sequencer/MRQ to be exercised without manual WP Editor work.
    if not plausible:
        source = "verified_log_anchor_fallback"
        along_y = True
        center = (spawn[0], spawn[1] - 400.0, 0.0)
        ext = (350.0, 900.0, 40.0)
        unreal.log_warning(
            "NEOTOKYO: WP road bounds unavailable; using fallback 12m camera path. "
            "Check visual framing in the first render.")
    other_axis = spawn[0] if along_y else spawn[1]
    central_other = center[0] if along_y else center[1]
    half_width = ext[0] if along_y else ext[1]
    if abs(other_axis - central_other) > half_width * 0.6:
        other_axis = central_other
    axis_center = center[1] if along_y else center[0]
    axis_start = spawn[1] if along_y else spawn[0]
    half_length = ext[1] if along_y else ext[0]
    direction = -1.0 if axis_start >= axis_center else 1.0
    start_axis = min(max(axis_start, axis_center-half_length*.65),
                     axis_center+half_length*.65)
    travel = min(half_length*.90, 1200.0)
    end_axis = min(max(start_axis+direction*travel,
                       axis_center-half_length*.70),
                   axis_center+half_length*.70)
    if abs(end_axis - start_axis) < 250:
        end_axis = start_axis + direction*450
    yaw = (90.0 if direction > 0 else -90.0) if along_y else (
        0.0 if direction > 0 else 180.0)
    eye_z = float(spawn[2] + 85.0)

    def point(alpha):
        axis = start_axis + (end_axis-start_axis)*alpha
        return (other_axis, axis, eye_z) if along_y else (
            axis, other_axis, eye_z)

    route = [
        (0, point(0.0), -1.5, yaw),
        (int(FRAME_COUNT*.20), point(.18), -2.0, yaw),
        (int(FRAME_COUNT*.45), point(.42), -1.2, yaw),
        (int(FRAME_COUNT*.73), point(.73), -2.0, yaw),
        (FRAME_COUNT-1, point(.96), -1.0, yaw)
    ]
    report = {
        "source": source,
        "descriptor_count": descriptor_count,
        "world_partition_road_found": road_desc is not None,
        "road_bounds_center_cm": list(center),
        "road_bounds_half_extents_cm": list(ext),
        "known_player_start_cm": list(spawn),
        "estimated_camera_eye_z_cm": eye_z,
        "requires_visual_review": True,
        "route": [
            {"frame": t, "position_cm": list(pos), "pitch": pitch, "yaw": angle}
            for t, pos, pitch, angle in route
        ]
    }
    unreal.log("NEOTOKYO route: source={} from={} to={}".format(
        source, route[0][1], route[-1][1]))
    return route, report


def create_sequence(route):
    editor_assets = unreal.EditorAssetLibrary
    seq_path = SEQ_FOLDER + "/" + SEQ_NAME
    if editor_assets.does_asset_exist(seq_path):
        # Never destroy or overwrite an asset left by an earlier run.
        raise RuntimeError("Sequence already exists at {}. Rename/archive it before a new build.".format(seq_path))
    editor_assets.make_directory(SEQ_FOLDER)
    factory = unreal.LevelSequenceFactoryNew()
    seq = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
        SEQ_NAME, SEQ_FOLDER, unreal.LevelSequence, factory)
    if not seq:
        raise RuntimeError("Failed to create LevelSequence asset.")
    ext = unreal.MovieSceneSequenceExtensions
    ext.set_display_rate(seq, unreal.FrameRate(numerator=FPS, denominator=1))
    ext.set_playback_start(seq, 0)
    ext.set_playback_end(seq, FRAME_COUNT)
    camera_binding = ext.add_spawnable_from_class(seq, unreal.CineCameraActor)
    track = camera_binding.add_track(unreal.MovieScene3DTransformTrack)
    section = track.add_section()
    section.set_range(0, FRAME_COUNT)
    # UE5.4 SequencerScripting exposes get_all_channels, NOT get_channels.
    # Both an instance method and the extension-library form are documented.
    if hasattr(section, "get_all_channels"):
        channels = list(section.get_all_channels())
    else:
        channels = list(unreal.MovieSceneSectionExtensions.get_all_channels(section))
    if len(channels) != 9:
        raise RuntimeError("Expected 9 transform channels, got {}: {}".format(
            len(channels), [str(ch.get_editor_property("channel_name")) for ch in channels]))
    # X, Y, Z, Roll, Pitch, Yaw, ScaleX, ScaleY, ScaleZ.
    for index in range(6, 9):
        channels[index].set_default(1.0)
    for frame, xyz, pitch, yaw in route:
        values = [xyz[0], xyz[1], xyz[2], 0.0, pitch, yaw]
        for index, value in enumerate(values):
            channels[index].add_key(
                unreal.FrameNumber(frame),
                float(value),
                interpolation=unreal.MovieSceneKeyInterpolation.LINEAR)
    cuts = ext.add_track(seq, unreal.MovieSceneCameraCutTrack)
    cut_section = cuts.add_section()
    cut_section.set_range(0, FRAME_COUNT)
    binding_id = ext.get_binding_id(seq, camera_binding)
    cut_section.set_camera_binding_id(binding_id)
    if not editor_assets.save_loaded_asset(seq):
        raise RuntimeError("Failed to save new LevelSequence.")
    return seq


def render_movie(seq):
    global _executor_ref, _finished_callback, _render_failed
    subsystem = unreal.get_editor_subsystem(unreal.MoviePipelineQueueSubsystem)
    if not subsystem:
        raise RuntimeError("MovieRenderPipeline Editor subsystem unavailable.")
    if subsystem.is_rendering():
        raise RuntimeError("Movie Render Queue is already busy.")
    queue = subsystem.get_queue()
    if list(queue.get_jobs()):
        raise RuntimeError("Movie Render Queue contains existing jobs. Refusing to overwrite jobs.")
    job = queue.allocate_new_job(unreal.MoviePipelineExecutorJob)
    job.set_editor_property("job_name", "NeoTokyo 24sec Flythrough")
    job.set_editor_property("map",
                            unreal.SoftObjectPath(MAP_PACKAGE + ".Level2_Tokyo"))
    job.set_editor_property("sequence", unreal.SoftObjectPath(seq.get_path_name()))
    config = job.get_configuration()
    output = config.find_or_add_setting_by_class(unreal.MoviePipelineOutputSetting)
    output.set_editor_property("output_directory", unreal.DirectoryPath(path=FRAMES))
    output.set_editor_property("file_name_format", "NT_{frame_number}")
    output.set_editor_property("zero_pad_frame_numbers", 4)
    output.set_editor_property("use_custom_frame_rate", True)
    output.set_editor_property("output_frame_rate", unreal.FrameRate(numerator=FPS, denominator=1))
    output.set_editor_property(
        "output_resolution", unreal.IntPoint(x=RENDER_WIDTH, y=RENDER_HEIGHT))
    output.set_editor_property("override_existing_output", False)
    config.find_or_add_setting_by_class(unreal.MoviePipelineDeferredPassBase)
    config.find_or_add_setting_by_class(unreal.MoviePipelineImageSequenceOutput_PNG)
    # Keep default AA/lighting budget: this laptop has 6 GB VRAM.
    # This Editor instance must remain alive while the async PIE executor runs.
    unreal.EditorPythonScripting.set_keep_python_script_alive(True)

    def done(executor, success):
        global _render_failed
        if _render_failed:
            success = False
        status("render_finished" if success else "render_failed", success=bool(success))
        unreal.EditorPythonScripting.set_keep_python_script_alive(False)
        unreal.SystemLibrary.quit_editor()

    def error(executor, pipeline, fatal, message):
        global _render_failed
        if fatal:
            _render_failed = True
        unreal.log_error("NEOTOKYO MRQ ERROR: " + str(message))

    _finished_callback = (done, error)
    # Register callbacks before starting the async renderer. This prevents
    # missing an early error/completion callback in automated runs.
    _executor_ref = unreal.MoviePipelinePIEExecutor()
    _executor_ref.on_executor_finished_delegate.add_callable(done)
    _executor_ref.on_executor_errored_delegate.add_callable(error)
    status("render_started", output=FRAMES, width=RENDER_WIDTH,
           height=RENDER_HEIGHT, frame_count=FRAME_COUNT, fps=FPS)
    subsystem.render_queue_with_executor_instance(_executor_ref)


try:
    status("starting")
    locate_world()
    route, report = choose_camera_route()
    with open(os.path.join(OUTPUT, "camera_route.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    sequence = create_sequence(route)
    status("sequence_created", path=sequence.get_path_name(), route=report["route"])
    render_movie(sequence)
except Exception as exc:
    status("error", message=str(exc), traceback=traceback.format_exc())
    unreal.log_error("NEOTOKYO CINEMATIC FAILURE:\n" + traceback.format_exc())
    raise
