import unittest
from datetime import datetime, timedelta, timezone

from scripts.clip_agents import mine, public_link


class ShortFormSourceTests(unittest.TestCase):
    def test_youtube_watch_url_is_not_short_proof(self):
        self.assertIsNone(public_link("https://www.youtube.com/watch?v=abcdefghijk"))

    def test_youtube_shorts_surface_is_accepted(self):
        self.assertEqual(
            public_link("https://www.youtube.com/shorts/abcdefghijk"),
            ("youtube", "abcdefghijk", "https://www.youtube.com/shorts/abcdefghijk"),
        )

    def test_instagram_reel_is_accepted(self):
        self.assertEqual(
            public_link("https://www.instagram.com/reel/ABC123/"),
            ("instagram", "ABC123", "https://www.instagram.com/reel/ABC123/"),
        )

    def test_instagram_generic_post_is_not_a_reel(self):
        self.assertIsNone(public_link("https://www.instagram.com/p/ABC123/"))

    def test_tiktok_video_surface_is_accepted(self):
        self.assertEqual(
            public_link("https://www.tiktok.com/@creator/video/123456789"),
            ("tiktok", "123456789", "https://www.tiktok.com/@creator/video/123456789"),
        )

    def test_mine_records_duration_and_native_format(self):
        now = datetime(2026, 12, 26, 12, tzinfo=timezone.utc)
        row = {
            "url": "https://www.youtube.com/shorts/abcdefghijk",
            "publishedAt": (now - timedelta(hours=1)).isoformat(),
            "views": 2000, "likes": 100, "shares": 10,
            "metadata": {"duration": "PT1M5S"}, "channel": "Canal",
        }
        result = mine([row], now, min_views=1, min_per_hour=0)
        self.assertEqual(result[0]["durationSeconds"], 65)
        self.assertEqual(result[0]["format"], "youtube_short")

    def test_mine_keeps_unknown_duration_null(self):
        now = datetime(2026, 12, 26, 12, tzinfo=timezone.utc)
        row = {
            "url": "https://www.instagram.com/reel/ABC123/",
            "publishedAt": (now - timedelta(hours=1)).isoformat(),
            "views": 2000, "likes": 100, "shares": None,
        }
        result = mine([row], now, min_views=1, min_per_hour=0)
        self.assertIsNone(result[0]["durationSeconds"])
        self.assertEqual(result[0]["format"], "instagram_reel")


if __name__ == "__main__":
    unittest.main()
