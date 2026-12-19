class_name ObserverExposure
extends RefCounted

## Physical camera exposure adaptation for the Observer.
##
## Scene illumination remains strictly physical (when the star is below the
## horizon, direct sunlight is zero; night sky ambient comes only from
## bridge-provided `sky_rgb` × scattering fraction, or 0 if absent).
##
## Like a human eye or camera, the Observer adapts its exposure to the
## scene's physical irradiance (`sun_dir`, stellar flux, sky scatter):
## - Bounded sensitivity range prevents noon overexposure on bright stars.
## - Night adapts upward smoothly so terrain relief and coastlines remain
##   readable while staying darker than day.
## - Configures `CameraAttributesPractical` (bounded auto-exposure for
##   Forward+/Mobile) and drives `Environment.tonemap_exposure` for the
##   project's `gl_compatibility` renderer.

const MIN_EXPOSURE: float = 0.45
const MAX_EXPOSURE: float = 5.0
const ADAPT_RATE: float = 1.6
## Reflected-light meter calibration (ISO 2720, K = 12.5 cd·s/m²·ISO, "sunny 16"):
## a Lambertian surface lit by the full direct beam maps to scene-referred 1.0,
## so an 18 % grey card reads 0.18 — the camera neither brightens nor darkens it.
const TARGET_EXPOSED_DAY: float = 1.0
const TARGET_EXPOSED_NIGHT: float = 0.14
const AUTO_EXPOSURE_MIN_ISO: float = 60.0
const AUTO_EXPOSURE_MAX_ISO: float = 640.0

var _exposure: float = 1.0
var _target: float = 1.0


func configure_camera(cam: Camera3D) -> void:
	if cam == null:
		return
	var attrs: CameraAttributesPractical = cam.attributes as CameraAttributesPractical
	if attrs == null:
		attrs = CameraAttributesPractical.new()
		cam.attributes = attrs
	attrs.exposure_sensitivity = 100.0
	attrs.exposure_multiplier = 1.0
	if RenderingServer.get_current_rendering_method() != "gl_compatibility":
		attrs.auto_exposure_enabled = true
	attrs.auto_exposure_min_sensitivity = AUTO_EXPOSURE_MIN_ISO
	attrs.auto_exposure_max_sensitivity = AUTO_EXPOSURE_MAX_ISO
	attrs.auto_exposure_speed = ADAPT_RATE


func update_target(
	sun_dir: Vector3,
	sun_energy: float,
	sun_visible: bool,
	sky_energy: float,
	ambient_energy: float,
	horizon_col: Color,
	day_f: float
) -> void:
	var sun_term: float = (sun_energy * maxf(sun_dir.y, 0.12)) if sun_visible else 0.0
	var sky_luma_lin: float = clampf(horizon_col.srgb_to_linear().get_luminance(), 0.0, 1.0)
	var sky_term: float = ambient_energy * sky_energy * sky_luma_lin
	var scene_irrad: float = sun_term + sky_term
	if scene_irrad <= 1e-6:
		_target = MAX_EXPOSURE
		return
	var target_exposed: float = lerpf(TARGET_EXPOSED_NIGHT, TARGET_EXPOSED_DAY, clampf(day_f, 0.0, 1.0))
	_target = clampf(target_exposed / scene_irrad, MIN_EXPOSURE, MAX_EXPOSURE)


func update(delta: float) -> float:
	var t: float = 1.0 - exp(-maxf(delta, 0.0) * ADAPT_RATE)
	_exposure = lerpf(_exposure, _target, t)
	return _exposure


func snap() -> void:
	_exposure = _target


func exposure() -> float:
	return _exposure


func target() -> float:
	return _target


func reset() -> void:
	_exposure = 1.0
	_target = 1.0
