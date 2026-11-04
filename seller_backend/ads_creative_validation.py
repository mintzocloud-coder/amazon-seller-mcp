"""App-side video creative spec validation (Suite C9).

This is a LOCAL check against the video specifications recorded from the
official moderation/specification guides in the Suite matrix. It is NEVER
Amazon's verdict: only Amazon's moderation can approve or reject a
creative, and a 'valid' result here must never be presented as an
approval. Conversely, an 'invalid' result here means the file already
violates a published spec, so sending it would waste a moderation cycle.

Specs applied (Suite matrix, Domain 5 — two tables that must never be
merged):

SB video (Sponsored Brands):
- duration 6–45 s (<=20 s is a recommendation, reported as a warning)
- resolutions exactly 1280x720, 1920x1080 or 3840x2160
- size <= 500 MB; container MP4 or MOV; aspect 16:9 only
- codec H.264 or H.265, profile Main or Baseline
- frame rate 23.976–30 fps (the listed set spans this range)
- video bit rate >= 1 Mbps (>= 4 Mbps recommended -> warning)
- progressive scan; audio PCM, AAC or MP3, >= 96 kbps, >= 44.1 kHz,
  stereo or mono

Display video (Sponsored Display moderation-guide table):
- resolution 1920x1080 OR HIGHER (720p is not allowed here)
- video bit rate >= 4 Mbps; audio bit rate >= 192 kbps
- audio sample rate 44.1 or 48 kHz
- video codec H.264, MPEG-2 or MPEG-4; audio codec PCM or AAC
- (duration/size/container/aspect rules for Display video were NOT read
  from an official page in the Suite pass, so they are NOT validated
  here — absence of a check is not approval of that dimension)

DSP / Streaming TV / Online Video / Audio specs were NOT read and are
NOT validated here — never substitute SB/SD specs there.

Input: a dict describing one video file. Only the fields listed in
_KNOWN_FIELDS are accepted; unknown fields are rejected so a typo
cannot silently skip a check. Numeric fields must be real numbers
(bools rejected). Result: {'valid': bool, 'errors': [...],
'warnings': [...]}. Errors are hard spec violations; warnings are
recommendations from the same guides.
"""

_KNOWN_FIELDS = {
    'duration_seconds', 'width', 'height', 'size_mb', 'container',
    'aspect_ratio', 'video_codec', 'video_profile', 'fps',
    'video_bitrate_mbps', 'progressive', 'audio_codec',
    'audio_bitrate_kbps', 'audio_sample_rate_khz', 'audio_channels',
}

_SB_RESOLUTIONS = {(1280, 720), (1920, 1080), (3840, 2160)}
_SB_VIDEO_CODECS = {'H.264', 'H.265'}
_SB_VIDEO_PROFILES = {'Main', 'Baseline'}
_SB_AUDIO_CODECS = {'PCM', 'AAC', 'MP3'}
_SD_VIDEO_CODECS = {'H.264', 'MPEG-2', 'MPEG-4'}
_SD_AUDIO_CODECS = {'PCM', 'AAC'}


def _number(value, field, errors):
    if value is None:
        return None  # Missing fields are reported by the required-field loop, not here
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        errors.append('%s must be a number' % field)
        return None
    if value != value or value in (float('inf'), float('-inf')):
        errors.append('%s must be finite' % field)
        return None
    return value


def validate_video_creative(ad_product, spec):
    """Validate one video creative's published specs. See module docstring.

    ad_product is 'SB' or 'SD'. spec is a dict of the known fields.
    Missing fields are errors for every dimension the product's spec
    covers, except Display-video dimensions that were never read (see
    module docstring) — those are simply not checked.
    """
    if ad_product not in ('SB', 'SD'):
        raise ValueError("ad_product must be 'SB' or 'SD'; DSP/STV/OV/Audio specs were not read")
    if not isinstance(spec, dict) or not spec:
        raise ValueError('Creative spec dict required')
    unknown = set(spec) - _KNOWN_FIELDS
    if unknown:
        raise ValueError('Unknown creative spec fields: %s' % ', '.join(sorted(unknown)))
    errors, warnings = [], []

    duration = _number(spec.get('duration_seconds'), 'duration_seconds', errors)
    width = _number(spec.get('width'), 'width', errors)
    height = _number(spec.get('height'), 'height', errors)
    size_mb = _number(spec.get('size_mb'), 'size_mb', errors)
    fps = _number(spec.get('fps'), 'fps', errors)
    video_bitrate = _number(spec.get('video_bitrate_mbps'), 'video_bitrate_mbps', errors)
    audio_bitrate = _number(spec.get('audio_bitrate_kbps'), 'audio_bitrate_kbps', errors)
    sample_rate = _number(spec.get('audio_sample_rate_khz'), 'audio_sample_rate_khz', errors)
    channels = _number(spec.get('audio_channels'), 'audio_channels', errors)

    # Required fields differ by product: SD dimensions that were never read
    # (duration, size, fps, channels, container, aspect, profile,
    # progressive) are accepted when present but never required or checked.
    required_numeric = ('width', 'height', 'video_bitrate_mbps',
                        'audio_bitrate_kbps', 'audio_sample_rate_khz')
    if ad_product == 'SB':
        required_numeric += ('duration_seconds', 'size_mb', 'fps', 'audio_channels')
    for field in required_numeric:
        if field not in spec:
            errors.append('%s is required' % field)
    for field in ('container', 'aspect_ratio', 'video_codec', 'video_profile',
                  'progressive', 'audio_codec'):
        if ad_product == 'SD' and field in ('container', 'aspect_ratio', 'video_profile', 'progressive'):
            continue  # Display-video values for these were not read; not checked
        if field not in spec:
            errors.append('%s is required' % field)
        elif field != 'progressive' and not isinstance(spec[field], str):
            errors.append('%s must be a string' % field)
    if 'progressive' in spec and type(spec['progressive']) is not bool:
        errors.append('progressive must be a boolean')

    if ad_product == 'SB':
        if duration is not None and not 6 <= duration <= 45:
            errors.append('SB video duration must be 6-45 seconds')
        elif duration is not None and duration > 20:
            warnings.append('SB recommends video duration of 20 seconds or less')
        if width is not None and height is not None and (width, height) not in _SB_RESOLUTIONS:
            errors.append('SB video resolution must be 1280x720, 1920x1080 or 3840x2160')
        if size_mb is not None and size_mb > 500:
            errors.append('SB video size must be 500 MB or less')
        if spec.get('container') not in (None, 'MP4', 'MOV'):
            errors.append('SB video container must be MP4 or MOV')
        if spec.get('aspect_ratio') not in (None, '16:9'):
            errors.append('SB video aspect ratio must be 16:9')
        if spec.get('video_codec') not in (None,) + tuple(_SB_VIDEO_CODECS):
            errors.append('SB video codec must be H.264 or H.265')
        if spec.get('video_profile') not in (None,) + tuple(_SB_VIDEO_PROFILES):
            errors.append('SB video profile must be Main or Baseline')
        if fps is not None and not 23.976 <= fps <= 30:
            errors.append('SB video frame rate must be 23.976-30 fps')
        if video_bitrate is not None:
            if video_bitrate < 1:
                errors.append('SB video bit rate must be at least 1 Mbps')
            elif video_bitrate < 4:
                warnings.append('SB recommends video bit rate of 4 Mbps or more')
        if spec.get('progressive') is False:
            errors.append('SB video must be progressive scan')
        if spec.get('audio_codec') not in (None,) + tuple(_SB_AUDIO_CODECS):
            errors.append('SB audio codec must be PCM, AAC or MP3')
        if audio_bitrate is not None and audio_bitrate < 96:
            errors.append('SB audio bit rate must be at least 96 kbps')
        if sample_rate is not None and sample_rate < 44.1:
            errors.append('SB audio sample rate must be at least 44.1 kHz')
        if channels is not None and channels not in (1, 2):
            errors.append('SB audio must be mono or stereo')
    else:  # SD
        if width is not None and height is not None and not (width >= 1920 and height >= 1080):
            errors.append('Display video resolution must be 1920x1080 or higher (720p not allowed)')
        if video_bitrate is not None and video_bitrate < 4:
            errors.append('Display video bit rate must be at least 4 Mbps')
        if spec.get('video_codec') not in (None,) + tuple(_SD_VIDEO_CODECS):
            errors.append('Display video codec must be H.264, MPEG-2 or MPEG-4')
        if spec.get('audio_codec') not in (None,) + tuple(_SD_AUDIO_CODECS):
            errors.append('Display audio codec must be PCM or AAC')
        if audio_bitrate is not None and audio_bitrate < 192:
            errors.append('Display audio bit rate must be at least 192 kbps')
        if sample_rate is not None and sample_rate not in (44.1, 48):
            errors.append('Display audio sample rate must be 44.1 or 48 kHz')

    return {'valid': not errors, 'errors': errors, 'warnings': warnings}
