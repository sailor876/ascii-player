import io
import random
import types
import unittest
from contextlib import redirect_stderr
from unittest.mock import Mock, patch

import play
import tetris


class ShapeTests(unittest.TestCase):
    def test_every_kind_has_four_cells_in_every_rotation(self) -> None:
        for kind in tetris.KINDS:
            rotations = tetris.SHAPES[kind]
            self.assertGreaterEqual(len(rotations), 1)
            for cells in rotations:
                self.assertEqual(len(cells), 4)
                self.assertEqual(len(set(cells)), 4)
                self.assertEqual(min(x for x, _ in cells), 0)
                self.assertEqual(min(y for _, y in cells), 0)
                self.assertLessEqual(max(x for x, _ in cells), 3)
                self.assertLessEqual(max(y for _, y in cells), 3)


class GameTests(unittest.TestCase):
    def make_game(self) -> tetris.TetrisGame:
        return tetris.TetrisGame(rng=random.Random(7))

    def test_initial_state_is_empty(self) -> None:
        game = self.make_game()
        self.assertIsNotNone(game.piece)
        self.assertIn(game.next_kind, tetris.KINDS)
        self.assertFalse(game.game_over)
        self.assertFalse(game.paused)
        self.assertEqual((game.score, game.lines, game.level), (0, 0, 1))
        self.assertFalse(any(cell for row in game.board for cell in row))

    def test_ghost_is_below_current_piece(self) -> None:
        game = self.make_game()
        self.assertGreater(game.ghost_y(), game.piece.y)

    def test_hard_drop_locks_piece_and_spawns_next(self) -> None:
        game = self.make_game()
        kind = game.piece.kind
        distance = game.ghost_y() - game.piece.y
        game.hard_drop()
        self.assertEqual(
            sum(cell == kind for row in game.board for cell in row), 4
        )
        self.assertEqual(game.piece.y, 0)
        self.assertEqual(game.score, distance * 2)

    def test_two_lines_are_cleared_and_scored(self) -> None:
        game = self.make_game()
        game.board[game.height - 1] = ["I"] * 8 + [None, None]
        game.board[game.height - 2] = ["I"] * 8 + [None, None]
        game.piece = tetris.Piece(kind="O", rotation=0, x=8, y=0)

        game.hard_drop()

        self.assertEqual(game.lines, 2)
        self.assertEqual(game.score, 336)  # 18 × 2 за падение + 300 за 2 линии
        self.assertFalse(
            any(all(cell is not None for cell in row) for row in game.board)
        )

    def test_pause_blocks_movement_and_time(self) -> None:
        game = self.make_game()
        game.handle("pause")
        start_y = game.piece.y

        self.assertFalse(game.advance(10.0))
        self.assertFalse(game.move(0, 1))
        self.assertEqual(game.piece.y, start_y)
        self.assertIn("ПАУЗА", tetris.render_game(game, 80, 24))

        game.handle("pause")
        self.assertTrue(game.advance(1.0))

    def test_restart_resets_the_board(self) -> None:
        game = self.make_game()
        game.score = 100
        game.lines = 4
        game.board[0][0] = "I"

        game.handle("restart")

        self.assertEqual((game.score, game.lines, game.level), (0, 0, 1))
        self.assertFalse(any(cell for row in game.board for cell in row))
        self.assertFalse(game.game_over)

    def test_spawn_on_a_full_board_ends_the_game(self) -> None:
        game = self.make_game()
        game.board = [["I"] * game.width for _ in range(game.height)]
        game._spawn()
        self.assertTrue(game.game_over)
        self.assertFalse(game.handle("left"))

    def test_quit_action_closes_the_game(self) -> None:
        self.assertTrue(self.make_game().handle("quit"))


class InputTests(unittest.TestCase):
    def test_arrow_keys(self) -> None:
        actions, rest = tetris._parse_posix_input(
            bytearray(b"\x1b[A\x1b[B\x1b[C\x1b[D")
        )
        self.assertEqual(actions, ["rotate", "down", "right", "left"])
        self.assertEqual(bytes(rest), b"")

    def test_russian_layout(self) -> None:
        actions, _ = tetris._parse_posix_input(
            bytearray("фвыц язй".encode("utf-8"))
        )
        self.assertEqual(
            actions,
            [
                "left",
                "right",
                "down",
                "rotate",
                "hard_drop",
                "rotate_ccw",
                "pause",
                "quit",
            ],
        )

    def test_partial_escape_is_kept_for_the_next_read(self) -> None:
        actions, rest = tetris._parse_posix_input(bytearray(b"\x1b["))
        self.assertEqual(actions, [])
        self.assertEqual(bytes(rest), b"\x1b[")

    def test_unknown_escape_is_ignored(self) -> None:
        actions, rest = tetris._parse_posix_input(bytearray(b"\x1b[Zq"))
        self.assertEqual(actions, ["quit"])
        self.assertEqual(bytes(rest), b"")

    def test_windows_extended_keys(self) -> None:
        self.assertEqual(tetris.WINDOWS_ARROWS["K"], "left")
        self.assertEqual(tetris.WINDOWS_ARROWS["M"], "right")
        self.assertEqual(tetris.WINDOWS_ARROWS["H"], "rotate")
        self.assertEqual(tetris.WINDOWS_ARROWS["P"], "down")

    def test_windows_reader_decodes_arrow_and_quit(self) -> None:
        keys = ["\xe0", "M", "q"]
        fake_msvcrt = Mock()
        fake_msvcrt.kbhit.side_effect = lambda: bool(keys)
        fake_msvcrt.getwch.side_effect = lambda: keys.pop(0)

        reader = tetris.KeyReader.__new__(tetris.KeyReader)
        reader.fd = None
        reader.old_attrs = None
        reader._pending = bytearray()

        with patch.object(
            tetris, "msvcrt", fake_msvcrt, create=True
        ), patch.object(tetris, "os", types.SimpleNamespace(name="nt")):
            self.assertEqual(reader.read(), ["right", "quit"])


class RenderTests(unittest.TestCase):
    def make_game(self) -> tetris.TetrisGame:
        return tetris.TetrisGame(rng=random.Random(1))

    def test_board_height_is_correct(self) -> None:
        lines = tetris.render_board(self.make_game())
        self.assertEqual(len(lines), tetris.BOARD_HEIGHT // 2 + 2)

    def test_wide_layout_uses_truecolor(self) -> None:
        frame = tetris.render_game(self.make_game(), 80, 24)
        self.assertIn("\x1b[38;2;", frame)
        self.assertIn("\x1b[49m", frame)
        self.assertEqual(frame.count("\n"), 22)

    def test_narrow_layout_fits_small_terminal(self) -> None:
        frame = tetris.render_game(self.make_game(), 13, 14)
        self.assertIn("\x1b[38;2;", frame)
        self.assertEqual(frame.count("\n"), 12)
        widths = [tetris.visible_length(line) for line in frame.split("\n")]
        self.assertLessEqual(max(widths), 12)

    def test_minimum_wide_terminal_fits(self) -> None:
        frame = tetris.render_game(self.make_game(), 30, 13)
        self.assertIn("СЧЁТ", frame)
        widths = [tetris.visible_length(line) for line in frame.split("\n")]
        self.assertLessEqual(max(widths), 29)

    def test_panel_values_do_not_overflow(self) -> None:
        game = self.make_game()
        game.score = 10**12
        widths = [
            tetris.visible_length(line) for line in tetris._panel_lines(game)
        ]
        self.assertLessEqual(max(widths), tetris.PANEL_WIDTH)

    def test_too_small_terminal_prints_instructions(self) -> None:
        frame = tetris.render_game(self.make_game(), 20, 10)
        self.assertIn("слишком", frame)
        self.assertNotIn("\x1b[38;2;", frame)

    def test_game_over_overlay(self) -> None:
        game = self.make_game()
        game.game_over = True
        frame = tetris.render_game(game, 80, 24)
        self.assertIn("ИГРА", frame)
        self.assertIn("ОКОНЧЕНА", frame)


class LaunchTests(unittest.TestCase):
    def test_tetris_aliases(self) -> None:
        self.assertTrue(play.is_tetris_command("тетрис"))
        self.assertTrue(play.is_tetris_command("ТЕТРИС"))
        self.assertTrue(play.is_tetris_command("tetris"))
        self.assertFalse(play.is_tetris_command("photo.jpg"))

    def test_run_tetris_returns_exit_code(self) -> None:
        with patch("tetris.main", return_value=0):
            self.assertEqual(play.run_tetris(), 0)

    def test_game_requires_interactive_terminal(self) -> None:
        stdin = Mock()
        stdin.isatty.return_value = False
        stdout = Mock()
        stdout.isatty.return_value = False
        stderr = io.StringIO()

        with patch.object(tetris.sys, "stdin", stdin), patch.object(
            tetris.sys, "stdout", stdout
        ), redirect_stderr(stderr):
            self.assertEqual(tetris.main(), 1)

        self.assertIn("интерактив", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
