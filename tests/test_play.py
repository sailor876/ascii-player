import argparse
import io
import os
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import Mock, patch

import play


class LayoutTests(unittest.TestCase):
    def test_fills_available_terminal_cells(self) -> None:
        layout = play.make_layout(80, 24, 16 / 9, 1.0)
        self.assertEqual((layout.grid_columns, layout.grid_rows), (79, 22))

    def test_width_limit(self) -> None:
        layout = play.make_layout(80, 24, 16 / 9, 1.0, max_columns=60)
        self.assertEqual((layout.grid_columns, layout.grid_rows), (60, 17))

    def test_height_limit(self) -> None:
        layout = play.make_layout(80, 24, 16 / 9, 1.0, max_rows=10)
        self.assertEqual((layout.grid_columns, layout.grid_rows), (36, 10))

    def test_width_and_height_fit_in_box(self) -> None:
        layout = play.make_layout(
            80, 24, 16 / 9, 1.0, max_columns=60, max_rows=10
        )
        self.assertEqual((layout.grid_columns, layout.grid_rows), (36, 10))
        self.assertLessEqual(layout.grid_columns, 60)
        self.assertLessEqual(layout.grid_rows, 10)

    def test_explicit_size_cannot_exceed_terminal(self) -> None:
        layout = play.make_layout(
            80, 24, 16 / 9, 1.0, max_columns=200, max_rows=200
        )
        self.assertEqual((layout.grid_columns, layout.grid_rows), (79, 22))

    def test_portrait_aspect_ratio(self) -> None:
        layout = play.make_layout(80, 24, 9 / 16, 1.0)
        self.assertEqual((layout.grid_columns, layout.grid_rows), (26, 23))

    def test_scale_is_applied_before_explicit_limits(self) -> None:
        layout = play.make_layout(
            80, 24, 16 / 9, 0.5, max_columns=100, max_rows=100
        )
        self.assertLessEqual(layout.grid_columns, 39)
        self.assertLessEqual(layout.grid_rows, 11)


class ImageDetectionTests(unittest.TestCase):
    def test_image_by_extension(self) -> None:
        self.assertTrue(
            play.is_image_file(Path("photo.JPG"), {"format": {}})
        )

    def test_image_by_ffprobe_format(self) -> None:
        self.assertTrue(
            play.is_image_file(
                Path("renamed.bin"),
                {"format": {"format_name": "png_pipe"}},
            )
        )

    def test_video_is_not_an_image(self) -> None:
        self.assertFalse(
            play.is_image_file(
                Path("clip.mp4"),
                {"format": {"format_name": "mov,mp4,m4a,3gp,3g2,mj2"}},
            )
        )

    def test_gif_is_left_to_video_player(self) -> None:
        self.assertFalse(
            play.is_image_file(
                Path("animation.gif"),
                {"format": {"format_name": "gif"}},
            )
        )


class FFmpegCommandTests(unittest.TestCase):
    def make_info(self, is_image: bool) -> play.MediaInfo:
        return play.MediaInfo(
            path=Path("media"),
            width=320,
            height=180,
            fps=25.0,
            duration=1.0,
            aspect=16 / 9,
            has_audio=False,
            is_image=is_image,
        )

    def test_video_command_uses_fps_filter(self) -> None:
        command = play.make_ffmpeg_command(
            self.make_info(False), 30, 640, 360
        )
        video_filter = command[command.index("-vf") + 1]
        self.assertIn("fps=30", video_filter)
        self.assertNotIn("-frames:v", command)

    def test_image_command_requests_one_frame(self) -> None:
        command = play.make_ffmpeg_command(
            self.make_info(True), 25, 640, 360
        )
        video_filter = command[command.index("-vf") + 1]
        self.assertNotIn("fps=", video_filter)
        self.assertIn("-frames:v", command)
        self.assertEqual(command[command.index("-frames:v") + 1], "1")

    def test_command_avoids_removed_frame_sync_options(self) -> None:
        # -vsync удалён в ffmpeg 9, а -fps_mode отсутствует в ffmpeg < 5.1.
        # Плееру они не нужны: частотой управляет фильтр fps.
        for is_image in (False, True):
            command = play.make_ffmpeg_command(
                self.make_info(is_image), 30, 640, 360
            )
            self.assertNotIn("-vsync", command)
            self.assertNotIn("-fps_mode", command)


class AudioTests(unittest.TestCase):
    def test_missing_ffplay_disables_audio(self) -> None:
        info = play.MediaInfo(
            path=Path("media.mp4"),
            width=320,
            height=180,
            fps=25.0,
            duration=1.0,
            aspect=16 / 9,
            has_audio=True,
            is_image=False,
        )
        with patch("play.shutil.which", return_value=None):
            self.assertIsNone(play.start_audio(info))


class PlatformTests(unittest.TestCase):
    def test_windows_vt_helper_is_noop_on_posix(self) -> None:
        if os.name == "nt":
            self.skipTest("POSIX-only check")
        self.assertTrue(play.enable_windows_vt())

    @unittest.skipUnless(os.name == "nt", "Windows-only check")
    def test_windows_vt_helper_returns_bool(self) -> None:
        self.assertIsInstance(play.enable_windows_vt(), bool)

    def test_windows_extended_key_is_not_treated_as_text(self) -> None:
        # Page Down приходит как \xe0 + скан-код 'Q'. Второй байт не должен
        # восприниматься как нажатие Q и закрывать фото.
        keys = ["\xe0", "Q", "x", "q"]
        fake_msvcrt = Mock()
        fake_msvcrt.kbhit.side_effect = lambda: bool(keys)
        fake_msvcrt.getwch.side_effect = lambda: keys.pop(0)

        stdin = Mock()
        stdin.isatty.return_value = True

        with patch.object(play, "msvcrt", fake_msvcrt, create=True), patch.object(
            play.sys, "stdin", stdin
        ), patch.object(
            play, "terminal_size", return_value=(80, 24)
        ), patch.object(
            play.time, "sleep"
        ):
            play.wait_for_image_exit_windows(lambda: None)

        self.assertEqual(fake_msvcrt.getwch.call_count, 4)


class ArgumentTests(unittest.TestCase):
    def test_parser_accepts_explicit_size(self) -> None:
        args = play.build_parser().parse_args(
            ["media.mp4", "--width", "80", "--height", "30"]
        )
        self.assertEqual(args.width, 80)
        self.assertEqual(args.height, 30)
        self.assertEqual(args.scale, 1.0)

    def test_zero_size_is_rejected(self) -> None:
        parser = play.build_parser()
        with redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                parser.parse_args(["media.mp4", "--width", "0"])

    def test_positive_int_rejects_non_number(self) -> None:
        with self.assertRaises(argparse.ArgumentTypeError):
            play.positive_int("wide")


if __name__ == "__main__":
    unittest.main()
