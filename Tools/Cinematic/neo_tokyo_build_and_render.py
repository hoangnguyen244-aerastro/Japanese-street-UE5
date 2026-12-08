# -*- coding: utf-8 -*-
"""NeoTokyo 3-minute wide-angle flythrough, Unreal Engine 5.4.4 Editor Python.

Run only through RUN_NeoTokyo_Cinematic.cmd. Generates a separate Level Sequence,
then renders 4320 PNG frames (180 sec x 24 FPS) via Movie Render Queue.
Original Level2_Tokyo map and imported assets are not overwritten.
"""
import json
import math
import os
import traceback
import unreal

MAP_PACKAGE = "/Game/Level2_Tokyo"
SEQ_FOLDER = "/Game/NeoTokyo/Cinematics/Auto"
ROAD_PACKAGE = "/Game/MyAsset/Tokyo/TokyoStreet_UVremapping_Streets_ground"
FPS = 24
DURATION_SECONDS = 180
FRAME_COUNT = FPS * DURATION_SECONDS
RENDER_WIDTH = 1280
RENDER_HEIGHT = 720
FOCAL_LENGTH_MM = 20.0  # Wide-angle: actual CineCamera lens, not merely an offset.

OUTPUT = os.environ.get("NEOTOKYO_OUTPUT_DIR", os.path.join(
    unreal.Paths.project_saved_dir(), "NeoTokyoRenders", "Latest"))
os.makedirs(OUTPUT, exist_ok=True)
SEQ_NAME = "LS_NT_WideStreet_3min_" + os.path.basename(os.path.normpath(OUTPUT))
FRAMES = os.path.join(OUTPUT, "Frames")
os.makedirs(FRAMES, exist_ok=True)
STATUS_PATH = os.path.join(OUTPUT, "pipeline_status.json")

_executor_ref = None
_finished_callback = None
_render_failed = False


def status(stage, **details):
    report = {"stage": stage, "sequence": SEQ_FOLDER + "/" + SEQ_NAME}
    report.update(details)
    with open(STATUS_PATH, "w", encoding="utf-8") as fp:
        json.dump(report, fp, indent=2, ensure_ascii=False)
    unreal.log("NEOTOKYO: " + json.dumps(report, ensure_ascii=False))


def locate_world():
    unreal.EditorLevelLibrary.load_level(MAP_PACKAGE)
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    if not world or "Level2_Tokyo" not in world.get_path_name():
        raise RuntimeError("Could not load Level2_Tokyo")
    return world


def _get(desc, name):
    try:
        return str(desc.get_editor_property(name))
    except Exception:
        return ""


def _find_world_descriptors():
    try:
        descriptors = list(unreal.WorldPartitionBlueprintLibrary.get_actor_descs() or [])
    except Exception as exc:
        unreal.log_warning("NeoTokyo: WP descriptors unavailable: {}".format(exc))
        return None, 0
    road = None
    for desc in descriptors:
        label = (_get(desc, "label") + " " + _get(desc, "name")).lower()
        if "tokyostreet_uvremapping_streets_ground" in label:
            road = desc
            break
    # The complete map will be loaded for MRQ through the map reference.
    # WP actor descriptor bounds are enough for route generation here.
    return road, len(descriptors)


def _bounds_from_desc(desc):
    if not desc:
        return None
    try:
        box = desc.get_editor_property("bounds")
        low, high = box.min, box.max
        return (
            ((low.x + high.x) / 2.0, (low.y + high.y) / 2.0,
             (low.z + high.z) / 2.0),
            ((high.x - low.x) / 2.0, (high.y - low.y) / 2.0,
             (high.z - low.z) / 2.0),
        )
    except Exception as exc:
        unreal.log_warning("NeoTokyo: road bounds unavailable: {}".format(exc))
        return None


def choose_camera_route():
    road_desc, descriptor_count = _find_world_descriptors()
    bounds = _bounds_from_desc(road_desc)
    actor_api = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    actors = list(actor_api.get_all_level_actors())
    spawn = (900.0, 850.0, 92.013)  # Actual prior Level2_Tokyo log.
    for actor in actors:
        if isinstance(actor, unreal.PlayerStart):
            v = actor.get_actor_location()
            spawn = (float(v.x), float(v.y), float(v.z))
            break

    source = "world_partition_actor_descriptor"
    if bounds is None:
        for actor in actors:
            if "tokyostreet_uvremapping_streets_ground" in actor.get_actor_label().lower():
                c, e = actor.get_actor_bounds(False)
                bounds = ((c.x, c.y, c.z), (e.x, e.y, e.z))
                source = "loaded_actor_bounds"
                break

    # The user supplied a successful camera_route.json with these exact WP bounds.
    # Use these ONLY as a fallback for this project if descriptor lookup fails.
    if bounds is None:
        source = "previously_measured_road_bounds"
        bounds = ((1391.6150, 1024.6700, 11.8200),
                  (2159.7650, 3998.3101, 14.0600))

    center, extent = bounds
    along_y = extent[1] >= extent[0]
    half_length = extent[1] if along_y else extent[0]
    half_width = extent[0] if along_y else extent[1]
    if not (500.0 <= half_length <= 50000.0 and half_width >= 100.0):
        raise RuntimeError("Unreasonable street bounds; see camera_route.json")

    # Traverse 92% of the road from one end to the other, leaving end margins
    # for buildings or abruptly cut-off geometry in this compact environment.
    midpoint = center[1] if along_y else center[0]
    margin = max(100.0, half_length * 0.08)
    a = midpoint - half_length + margin
    b = midpoint + half_length - margin
    spawn_axis = spawn[1] if along_y else spawn[0]
    if abs(spawn_axis - b) < abs(spawn_axis - a):
        a, b = b, a
    forward = 1.0 if b > a else -1.0
    yaw_base = ((90.0 if forward > 0 else -90.0) if along_y
                else (0.0 if forward > 0 else 180.0))

    # Prefer the proven PlayerStart lane; its x=900 was captured from the game.
    # Avoid blindly offsetting by 30% of huge *whole-scene* ground bounds.
    cross_center = center[0] if along_y else center[1]
    spawn_cross = spawn[0] if along_y else spawn[1]
    lane = spawn_cross if abs(spawn_cross - cross_center) <= half_width * .70 else cross_center
    # Camera around 1.7m above the street geometry. Not dependent on Pawn collision.
    eye_z = float(center[2] + extent[2] + 170.0)

    # A slow dolly along the entire street with a small lateral shift and pan.
    # Avoid large movements that may pass through storefronts in this narrow scene.
    route = []
    for index in range(13):
        alpha = index / 12.0
        frame = FRAME_COUNT - 1 if index == 12 else round(alpha * (FRAME_COUNT - 1))
        axis = a + (b - a) * alpha
        shift = 22.0 * math.sin(alpha * math.pi * 2.0)
        cross = lane + shift
        point = ((cross, axis, eye_z) if along_y
                 else (axis, cross, eye_z))
        yaw = yaw_base + 2.0 * math.sin(alpha * math.pi * 2.0)
        pitch = -1.0 + 1.5 * math.sin(alpha * math.pi)
        route.append((frame, point, pitch, yaw))

    report = {
        "source": source,
        "descriptor_count": descriptor_count,
        "road_bounds_center_cm": list(center),
        "road_bounds_half_extents_cm": list(extent),
        "known_player_start_cm": list(spawn),
        "focal_length_mm": FOCAL_LENGTH_MM,
        "duration_seconds": DURATION_SECONDS,
        "fps": FPS,
        "frame_count": FRAME_COUNT,
        "distance_cm": abs(b - a),
        "requires_visual_review": True,
        "route": [{"frame": t, "position_cm": list(p), "pitch": pitch,
                   "yaw": yaw} for t, p, pitch, yaw in route]
    }
    unreal.log("NEOTOKYO 3MIN route: {} cm, {} to {}".format(
        report["distance_cm"], route[0][1], route[-1][1]))
    return route, report


def create_wide_camera_binding(sequence):
    """Build a configured camera in the Editor, then copy it into Sequencer.

    UE5.4 can return a CineCameraActor spawnable *template* without a live
    CineCameraComponent. We therefore configure a real temporary camera first
    and use add_spawnable_from_instance, rather than trying to configure the
    incomplete template returned by add_spawnable_from_class.
    """
    actor_api = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    camera = actor_api.spawn_actor_from_class(
        unreal.CineCameraActor,
        unreal.Vector(0.0, 0.0, -100000.0),
        transient=True)
    if camera is None:
        raise RuntimeError("UE Editor failed to create temporary CineCameraActor")
    try:
        component = camera.get_cine_camera_component()
        if component is None:
            component = camera.get_component_by_class(unreal.CineCameraComponent)
        if component is None:
            raise RuntimeError("Temporary CineCameraActor has no camera component")

        filmback = component.get_editor_property("filmback")
        filmback.sensor_width = 36.0
        filmback.sensor_height = 20.25
        component.set_editor_property("filmback", filmback)
        # Enforce a lens range that includes the requested 20 mm.
        lens = component.get_editor_property("lens_settings")
        lens.min_focal_length = min(float(lens.min_focal_length), FOCAL_LENGTH_MM)
        lens.max_focal_length = max(float(lens.max_focal_length), FOCAL_LENGTH_MM)
        component.set_editor_property("lens_settings", lens)
        component.set_editor_property("current_focal_length", FOCAL_LENGTH_MM)
        component.set_editor_property("current_aperture", 5.6)
        actual = float(component.get_editor_property("current_focal_length"))
        if abs(actual - FOCAL_LENGTH_MM) > 0.1:
            raise RuntimeError("Unable to set wide camera focal length: {} mm".format(actual))

        binding = unreal.MovieSceneSequenceExtensions.add_spawnable_from_instance(
            sequence, camera)
        if binding is None:
            raise RuntimeError("Failed to add configured CineCameraActor as spawnable")
        unreal.log("NEOTOKYO: camera instance copied into Sequencer, lens={}mm".format(actual))
        return binding
    finally:
        # The LevelSequence holds its own template. The temporary actor should
        # not remain in Level2_Tokyo or be saved with the world.
        actor_api.destroy_actor(camera)


def create_sequence(route):
    assets = unreal.EditorAssetLibrary
    seq_path = SEQ_FOLDER + "/" + SEQ_NAME
    if assets.does_asset_exist(seq_path):
        raise RuntimeError("Sequence already exists: " + seq_path)
    assets.make_directory(SEQ_FOLDER)
    factory = unreal.LevelSequenceFactoryNew()
    seq = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
        SEQ_NAME, SEQ_FOLDER, unreal.LevelSequence, factory)
    if not seq:
        raise RuntimeError("Cannot create LevelSequence")

    ext = unreal.MovieSceneSequenceExtensions
    ext.set_display_rate(seq, unreal.FrameRate(numerator=FPS, denominator=1))
    ext.set_playback_start(seq, 0)
    ext.set_playback_end(seq, FRAME_COUNT)
    binding = create_wide_camera_binding(seq)
    track = binding.add_track(unreal.MovieScene3DTransformTrack)
    section = track.add_section()
    section.set_range(0, FRAME_COUNT)
    if hasattr(section, "get_all_channels"):
        channels = list(section.get_all_channels())
    else:
        channels = list(unreal.MovieSceneSectionExtensions.get_all_channels(section))
    if len(channels) != 9:
        raise RuntimeError("Expected 9 transform channels, found {}".format(len(channels)))
    # X, Y, Z, Roll, Pitch, Yaw, ScaleX, ScaleY, ScaleZ
    for i in range(6, 9):
        channels[i].set_default(1.0)
    for frame, xyz, pitch, yaw in route:
        values = [xyz[0], xyz[1], xyz[2], 0.0, pitch, yaw]
        for i, value in enumerate(values):
            channels[i].add_key(
                unreal.FrameNumber(frame), float(value),
                interpolation=unreal.MovieSceneKeyInterpolation.LINEAR)

    cuts = ext.add_track(seq, unreal.MovieSceneCameraCutTrack)
    cut_section = cuts.add_section()
    cut_section.set_range(0, FRAME_COUNT)
    cut_section.set_camera_binding_id(ext.get_binding_id(seq, binding))
    if not assets.save_loaded_asset(seq):
        raise RuntimeError("Could not save LevelSequence")
    return seq


def render_movie(seq):
    global _executor_ref, _finished_callback, _render_failed
    subsystem = unreal.get_editor_subsystem(unreal.MoviePipelineQueueSubsystem)
    if not subsystem:
        raise RuntimeError("Movie Render Queue subsystem unavailable")
    if subsystem.is_rendering():
        raise RuntimeError("MRQ is already rendering")
    queue = subsystem.get_queue()
    if list(queue.get_jobs()):
        raise RuntimeError("MRQ queue already contains jobs; not overwriting them")

    job = queue.allocate_new_job(unreal.MoviePipelineExecutorJob)
    job.set_editor_property("job_name", "NeoTokyo 3min Wide-Street Flythrough")
    job.set_editor_property("map", unreal.SoftObjectPath(MAP_PACKAGE + ".Level2_Tokyo"))
    job.set_editor_property("sequence", unreal.SoftObjectPath(seq.get_path_name()))
    config = job.get_configuration()
    output = config.find_or_add_setting_by_class(unreal.MoviePipelineOutputSetting)
    output.set_editor_property("output_directory", unreal.DirectoryPath(path=FRAMES))
    output.set_editor_property("file_name_format", "NT_{frame_number}")
    output.set_editor_property("zero_pad_frame_numbers", 4)
    output.set_editor_property("use_custom_frame_rate", True)
    output.set_editor_property("output_frame_rate", unreal.FrameRate(numerator=FPS, denominator=1))
    output.set_editor_property("output_resolution", unreal.IntPoint(x=RENDER_WIDTH, y=RENDER_HEIGHT))
    output.set_editor_property("override_existing_output", False)
    config.find_or_add_setting_by_class(unreal.MoviePipelineDeferredPassBase)
    config.find_or_add_setting_by_class(unreal.MoviePipelineImageSequenceOutput_PNG)
    unreal.EditorPythonScripting.set_keep_python_script_alive(True)

    def done(executor, success):
        global _render_failed
        if _render_failed:
            success = False
        status("render_finished" if success else "render_failed", success=bool(success),
               expected_frames=FRAME_COUNT)
        unreal.EditorPythonScripting.set_keep_python_script_alive(False)
        unreal.SystemLibrary.quit_editor()

    def error(executor, pipeline, fatal, message):
        global _render_failed
        if fatal:
            _render_failed = True
        unreal.log_error("NEOTOKYO MRQ error: " + str(message))

    _finished_callback = (done, error)
    _executor_ref = unreal.MoviePipelinePIEExecutor()
    _executor_ref.on_executor_finished_delegate.add_callable(done)
    _executor_ref.on_executor_errored_delegate.add_callable(error)
    status("render_started", output=FRAMES, fps=FPS, frame_count=FRAME_COUNT,
           duration_seconds=DURATION_SECONDS, width=RENDER_WIDTH, height=RENDER_HEIGHT)
    subsystem.render_queue_with_executor_instance(_executor_ref)


try:
    status("starting", fps=FPS, frame_count=FRAME_COUNT)
    locate_world()
    route, report = choose_camera_route()
    with open(os.path.join(OUTPUT, "camera_route.json"), "w", encoding="utf-8") as fp:
        json.dump(report, fp, indent=2)
    sequence = create_sequence(route)
    status("sequence_created", path=sequence.get_path_name(),
           duration_seconds=DURATION_SECONDS)
    render_movie(sequence)
except Exception as exc:
    status("error", message=str(exc), traceback=traceback.format_exc())
    unreal.log_error("NEOTOKYO 3MIN FAILED:\n" + traceback.format_exc())
    raise
