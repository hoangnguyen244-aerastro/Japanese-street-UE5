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


def ensure_world_partition_actors_loaded():
    """Load this small map's actor descriptors in editor before camera planning.

    UE 5.4 WorldPartitionBlueprintLibrary exposes get_actor_descs and load_actors
    (which accepts actor GUIDs). We do not change streaming config or save level.
    """
    library = unreal.WorldPartitionBlueprintLibrary
    descriptors = library.get_actor_descs() or []
    unreal.log("NEOTOKYO WP: {} actor descriptors found".format(len(descriptors)))
    if not descriptors:
        unreal.log_warning("NEOTOKYO WP: no descriptors returned; loaded actors may already be available")
        return
    if len(descriptors) > 400:
        raise RuntimeError(
            "World Partition has {} descriptors; refusing to load this many on a 6GB GPU.".format(len(descriptors)))
    guids = [d.get_editor_property("guid") for d in descriptors]
    unreal.log("NEOTOKYO WP: loading {} actor descriptors".format(len(guids)))
    library.load_actors(guids)


def choose_camera_route():
    ensure_world_partition_actors_loaded()
    actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem).get_all_level_actors()
    street = []
    starts = []
    for actor in actors:
        if isinstance(actor, unreal.PlayerStart):
            starts.append(actor)
        for comp in actor.get_components_by_class(unreal.StaticMeshComponent):
            mesh = comp.get_editor_property("static_mesh")
            if mesh and mesh.get_path_name().split(".")[0] == ROAD_PACKAGE:
                street.append(actor)
    if len(street) != 1:
        raise RuntimeError("Expected 1 loaded street actor, found {}; load World Partition cells first.".format(len(street)))
    if not starts:
        raise RuntimeError("No PlayerStart loaded; cannot estimate eye height. Load cells first.")
    # We use PlayerStart only for camera eye height, NOT gameplay spawning.
    start = starts[0].get_actor_location()
    center, extent = street[0].get_actor_bounds(False)
    # Determine the long axis of the road from real world bounds.
    along_y = extent.y >= extent.x
    length = extent.y if along_y else extent.x
    transverse = extent.x if along_y else extent.y
    if length < 350 or transverse < 100:
        raise RuntimeError("Street bounds are unexpectedly small; refusing blind camera placement.")
    if length > 50000:
        raise RuntimeError("Street bounds are over 1 km; verify imported scale before rendering.")
    center_axis = center.y if along_y else center.x
    other_axis = center.x if along_y else center.y
    player_other = start.x if along_y else start.y
    # Prefer the PlayerStart lane when it is inside road bounds; otherwise centerline.
    if abs(player_other - other_axis) < transverse * 0.6:
        other_axis = player_other
    # Hold at street level. No triangle collision raycast (broken collision is
    # known in this project); require visual validation of final camera results.
    eye_z = float(start.z + 60.0)
    # Start closest to current PlayerStart end, then travel towards the other end.
    player_axis = start.y if along_y else start.x
    far_side = -1 if player_axis > center_axis else 1
    reach = min(length * 0.68, 2500.0)
    p0 = center_axis - far_side * reach
    p1 = center_axis + far_side * reach
    direction = 1.0 if p1 > p0 else -1.0
    yaw = 90.0 if along_y and direction > 0 else (
        -90.0 if along_y else (0.0 if direction > 0 else 180.0))
    def point(alpha):
        axis = p0 + (p1 - p0) * alpha
        return (other_axis, axis, eye_z) if along_y else (axis, other_axis, eye_z)
    route = [
        (0, point(0.0), -1.5, yaw),
        (int(FRAME_COUNT * .20), point(.18), -2.0, yaw),
        (int(FRAME_COUNT * .45), point(.42), -1.2, yaw),
        (int(FRAME_COUNT * .73), point(.73), -2.0, yaw),
        (FRAME_COUNT - 1, point(.96), -1.0, yaw),
    ]
    return route, {
        "road_actor": street[0].get_actor_label(),
        "bounds_center_cm": [center.x, center.y, center.z],
        "bounds_half_extents_cm": [extent.x, extent.y, extent.z],
        "along_y": along_y,
        "estimated_camera_eye_z_cm": eye_z,
        "route": [
            {"frame": t, "position_cm": list(pos), "pitch": pitch, "yaw": angle}
            for t, pos, pitch, angle in route
        ],
    }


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
    channels = section.get_channels()
    if len(channels) < 9:
        raise RuntimeError("Expected 9 transform channels, got {}".format(len(channels)))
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
