"""App-side creative spec validation tests (Suite C9). Pure function; no Amazon contact.

A 'valid' result here is a local spec check, never Amazon's moderation
verdict — the tests assert the function says exactly that by checking
errors/warnings, not by claiming approval.
"""
import unittest

from seller_backend.ads_creative_validation import validate_video_creative


def sb_video(**overrides):
    spec = {'duration_seconds': 15, 'width': 1920, 'height': 1080, 'size_mb': 100,
            'container': 'MP4', 'aspect_ratio': '16:9', 'video_codec': 'H.264',
            'video_profile': 'Main', 'fps': 30, 'video_bitrate_mbps': 5,
            'progressive': True, 'audio_codec': 'AAC', 'audio_bitrate_kbps': 128,
            'audio_sample_rate_khz': 44.1, 'audio_channels': 2}
    spec.update(overrides)
    return spec


def sd_video(**overrides):
    spec = {'width': 1920, 'height': 1080, 'video_codec': 'H.264',
            'video_bitrate_mbps': 6, 'audio_codec': 'AAC',
            'audio_bitrate_kbps': 256, 'audio_sample_rate_khz': 48}
    spec.update(overrides)
    return spec


class CreativeValidationTests(unittest.TestCase):
    def test_sb_valid_video_passes(self):
        result = validate_video_creative('SB', sb_video())
        self.assertTrue(result['valid'])
        self.assertEqual(result['errors'], [])

    def test_sb_hard_violations_are_errors(self):
        result = validate_video_creative('SB', sb_video(duration_seconds=50, width=640,
                                                         height=360, size_mb=600, container='AVI',
                                                         aspect_ratio='4:3', video_codec='VP9',
                                                         fps=60, video_bitrate_mbps=0.5,
                                                         progressive=False, audio_codec='OPUS',
                                                         audio_bitrate_kbps=64,
                                                         audio_sample_rate_khz=22.05, audio_channels=6))
        self.assertFalse(result['valid'])
        self.assertGreaterEqual(len(result['errors']), 10)

    def test_sb_recommendations_are_warnings_not_errors(self):
        result = validate_video_creative('SB', sb_video(duration_seconds=30, video_bitrate_mbps=2))
        self.assertTrue(result['valid'])
        self.assertEqual(len(result['warnings']), 2)

    def test_sd_rejects_720p_and_low_bitrates(self):
        result = validate_video_creative('SD', sd_video(width=1280, height=720,
                                                         video_bitrate_mbps=2, audio_bitrate_kbps=128,
                                                         audio_sample_rate_khz=32))
        self.assertFalse(result['valid'])
        self.assertIn('Display video resolution must be 1920x1080 or higher (720p not allowed)', result['errors'])

    def test_sd_valid_video_passes_without_sb_only_fields(self):
        result = validate_video_creative('SD', sd_video())
        self.assertTrue(result['valid'])
        self.assertEqual(result['errors'], [])

    def test_unknown_product_and_unknown_fields_rejected(self):
        with self.assertRaises(ValueError):
            validate_video_creative('DSP', sb_video())
        with self.assertRaises(ValueError):
            validate_video_creative('SB', sb_video(dsp_only_field=1))
        result = validate_video_creative('SB', sb_video(fps=True))
        self.assertFalse(result['valid'])
        self.assertIn('fps must be a number', result['errors'])
