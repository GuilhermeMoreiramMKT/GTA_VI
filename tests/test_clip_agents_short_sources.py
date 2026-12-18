import unittest

from scripts.clip_agents import public_link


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


if __name__ == "__main__":
    unittest.main()
