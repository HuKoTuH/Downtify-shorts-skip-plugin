import unittest
from unittest.mock import patch

import shorts_skip


class VideoIdTests(unittest.TestCase):
    def test_reads_plain_id(self):
        self.assertEqual(shorts_skip.video_id_from_text("0_UkQI2M1SY"), "0_UkQI2M1SY")

    def test_reads_watch_and_shorts_urls(self):
        self.assertEqual(
            shorts_skip.video_id_from_text("https://www.youtube.com/watch?v=0HAETg7L15o"),
            "0HAETg7L15o",
        )
        self.assertEqual(
            shorts_skip.video_id_from_text("https://www.youtube.com/shorts/0HAETg7L15o"),
            "0HAETg7L15o",
        )
        self.assertEqual(
            shorts_skip.video_id_from_text("https://music.youtube.com/watch?v=0_UkQI2M1SY"),
            "0_UkQI2M1SY",
        )

    def test_reads_job_youtube_id(self):
        job = {"song_id": "abc", "song": {"youtube_id": "0HAETg7L15o", "name": "Clip"}}
        self.assertEqual(shorts_skip.video_id_from_job(job), "0HAETg7L15o")


class ShortsStatusTests(unittest.TestCase):
    def test_http_200_is_short(self):
        class Response:
            status = 200
            headers = {}

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        with patch("shorts_skip.urllib.request.build_opener") as opener:
            opener.return_value.open.return_value = Response()
            self.assertEqual(shorts_skip.shorts_status("0HAETg7L15o"), "short")

    def test_redirect_to_watch_is_video(self):
        error = shorts_skip.urllib.error.HTTPError(
            "https://www.youtube.com/shorts/0_UkQI2M1SY",
            303,
            "See Other",
            {"Location": "https://www.youtube.com/watch?v=0_UkQI2M1SY"},
            None,
        )
        with patch("shorts_skip.urllib.request.build_opener") as opener:
            opener.return_value.open.side_effect = error
            self.assertEqual(shorts_skip.shorts_status("0_UkQI2M1SY"), "video")


if __name__ == "__main__":
    unittest.main()
