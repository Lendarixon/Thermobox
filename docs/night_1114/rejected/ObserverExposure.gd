class_name ObserverExposure
extends RefCounted

## Camera exposure for the Observer (W23).
##
## The world's illumination stays physical: `Observer._update_sun_and_sky()`
## derives the star's irradiance and colour from the bridge's flux and T_eff,
## and the sky/ambient follow the sun elevation. What changes here is the
## *camera*: like an eye or a photographic camera it adapts to the light that
## actually reaches the frame. A night frame with a dark planet is exposed up
## until the ground reads; a bright noon frame is exposed down so the surface
## does not clip. The day/night difference therefore survives (night is still
## darker and bluer, the sun still sets), but neither end is unreadable.
##
## The adaptation target is the mean of a log-luminance grid measured from the
## rendered frame itself (the SubViewport image, downsampled), so it reacts to
## what the player sees — clouds, snow, ocean — not to a hand-set constant.

## Mean log2 luminance the camera aims for. A frame whose mean lands here
## reads as a mid-tone; ~-0.6 keeps the planet surface (not the sky) legible
## while still letting night be darker than day.
const TARGET_LOG2_LUMA: float = -0.6
## Adaptation speed, 1/s. Eyes adapt in ~1 s; keep it slow enough that a
## passing cloud does not pump the exposure.
const ADAPT_RATE: float = 1.6
const MIN_EXPOSURE: float = 0.30
const MAX_EXPOSURE: float = 4.20
## Camera response curve: 1.0 = linear in the sampled luminance.
const RESPONSE_POW: float = 1.0
## Ceiling of the *lighting* exposure the camera is allowed to reach at night.
## The physical sun/sky ramp is kept; this only bounds how far the eye opens.
const NIGHT_CEILING: float = 2.4

var _exposure: float = 1.0
var _target: float = 1.0
var _measured_log2: float = -1.0
var _warmup: float = 0.0
var _samples: int = 0


## Feed a rendered frame. `img` is the SubViewport texture image (any size);
## it is downsampled to a 32x20 grid so this costs microseconds.
func sample_frame(img: Image) -> void:
	if img == null:
		return
	var w: int = img.get_width()
	var h: int = img.get_height()
	if w < 4 or h < 4:
		return
	var gw: int = 32
	var gh: int = 20
	var acc: float = 0.0
	var n: int = 0
	for gy: int in range(gh):
		var py: int = clampi(int((float(gy) + 0.5) * float(h) / float(gh)), 0, h - 1)
		for gx: int in range(gw):
			var px: int = clampi(int((float(gx) + 0.5) * float(w) / float(gw)), 0, w - 1)
			var c: Color = img.get_pixel(px, py)
			# Rec.709 luminance, perceptual (gamma-encoded sRGB in the image).
			var l: float = 0.2126 * c.r + 0.7152 * c.g + 0.0722 * c.b
			acc += log(maxf(l, 0.0025)) / log(2.0)
			n += 1
	if n == 0:
		return
	_measured_log2 = acc / float(n)
	_samples += 1
	# Exposure needed to bring the measured mean to the target. The image is
	# already tone-mapped, so a linear exposure step in log2 space is exact.
	_target = clampf(pow(2.0, TARGET_LOG2_LUMA - _measured_log2), MIN_EXPOSURE, MAX_EXPOSURE)
	if _warmup < 1.0:
		# First frames: jump most of the way instead of crawling from 1.0.
		_warmup += 1.0
		_exposure = lerpf(_exposure, _target, 0.75)


func update(delta: float) -> float:
	var t: float = 1.0 - exp(-maxf(delta, 0.0) * ADAPT_RATE)
	_exposure = lerpf(_exposure, _target, t)
	return _exposure


func exposure() -> float:
	return _exposure


func target() -> float:
	return _target


func measured_log2() -> float:
	return _measured_log2


func samples() -> int:
	return _samples


## Snap to the current target (screenshot automation, world reload).
func snap() -> void:
	_exposure = _target
	_warmup = 1.0


## Lighting exposure to hand to the Environment: the camera's exposure times
## the physical day ramp. Night may open the eye up to NIGHT_CEILING times the
## day value — darker than noon, but readable.
func lighting_exposure(day_f: float) -> float:
	var day_part: float = lerpf(1.0, NIGHT_CEILING, clampf(1.0 - day_f, 0.0, 1.0))
	return clampf(_exposure * day_part, MIN_EXPOSURE * 0.5, MAX_EXPOSURE * NIGHT_CEILING)


func reset() -> void:
	_exposure = 1.0
	_target = 1.0
	_measured_log2 = -1.0
	_warmup = 0.0
	_samples = 0
