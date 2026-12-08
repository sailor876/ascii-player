#!/usr/bin/env python3
"""Цветной терминальный тетрис. Запуск: ./play.py tetris."""

from __future__ import annotations

import os
import random
import re
import select
import sys
import time
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

if os.name == "nt":
    import msvcrt
else:
    import termios
    import tty

from play import CLEAR, HOME, RESET, PlaybackError, TerminalSession, terminal_size

BOARD_WIDTH = 10
BOARD_HEIGHT = 20
PANEL_WIDTH = 15
PANEL_GAP = 2
BOARD_VIEW_WIDTH = BOARD_WIDTH + 2
WIDE_WIDTH = BOARD_VIEW_WIDTH + PANEL_GAP + PANEL_WIDTH
BOARD_VIEW_HEIGHT = BOARD_HEIGHT // 2 + 2

KINDS = ("I", "O", "T", "S", "Z", "J", "L")

Color = Tuple[int, int, int]

COLORS: Dict[str, Color] = {
    "I": (0, 220, 220),
    "O": (255, 215, 0),
    "T": (175, 85, 255),
    "S": (80, 220, 80),
    "Z": (255, 75, 75),
    "J": (70, 125, 255),
    "L": (255, 150, 45),
}

BORDER_COLOR: Color = (95, 105, 130)
LABEL_COLOR: Color = (150, 160, 185)
VALUE_COLOR: Color = (255, 225, 120)
CONTROL_COLOR: Color = (120, 130, 155)
OVERLAY_TEXT: Color = (255, 255, 255)
OVERLAY_BG: Color = (25, 25, 38)

BG_DEFAULT = "\x1b[49m"
ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")

BASE_SHAPES: Dict[str, Tuple[Tuple[int, int], ...]] = {
    "I": ((0, 1), (1, 1), (2, 1), (3, 1)),
    "O": ((1, 0), (2, 0), (1, 1), (2, 1)),
    "T": ((1, 0), (0, 1), (1, 1), (2, 1)),
    "S": ((1, 0), (2, 0), (0, 1), (1, 1)),
    "Z": ((0, 0), (1, 0), (1, 1), (2, 1)),
    "J": ((0, 0), (0, 1), (1, 1), (2, 1)),
    "L": ((2, 0), (0, 1), (1, 1), (2, 1)),
}


def _normalize(cells: Tuple[Tuple[int, int], ...]) -> Tuple[Tuple[int, int], ...]:
    min_x = min(x for x, _ in cells)
    min_y = min(y for _, y in cells)
    return tuple(sorted((x - min_x, y - min_y) for x, y in cells))


def _build_rotations() -> Dict[str, Tuple[Tuple[Tuple[int, int], ...], ...]]:
    result: Dict[str, Tuple[Tuple[Tuple[int, int], ...], ...]] = {}
    for kind, cells in BASE_SHAPES.items():
        rotations: List[Tuple[Tuple[int, int], ...]] = []
        current = cells
        for _ in range(4):
            normalized = _normalize(current)
            if normalized not in rotations:
                rotations.append(normalized)
            current = tuple((3 - y, x) for x, y in current)
        result[kind] = tuple(rotations)
    return result


SHAPES = _build_rotations()

ROTATION_KICKS = (
    (0, 0),
    (-1, 0),
    (1, 0),
    (-2, 0),
    (2, 0),
    (0, -1),
    (0, 1),
    (-1, -1),
    (1, -1),
)

KEY_ACTIONS = {
    "a": "left",
    "ф": "left",
    "d": "right",
    "в": "right",
    "w": "rotate",
    "ц": "rotate",
    "z": "rotate_ccw",
    "я": "rotate_ccw",
    "s": "down",
    "ы": "down",
    " ": "hard_drop",
    "p": "pause",
    "з": "pause",
    "q": "quit",
    "й": "quit",
    "r": "restart",
    "к": "restart",
    "\x03": "quit",
}

POSIX_ARROWS = {
    "A": "rotate",
    "B": "down",
    "C": "right",
    "D": "left",
}

WINDOWS_ARROWS = {
    "H": "rotate",
    "P": "down",
    "K": "left",
    "M": "right",
}


def action_for_char(char: str) -> Optional[str]:
    """Превращает символ в действие; поддерживает русскую раскладку."""
    return KEY_ACTIONS.get(char.lower())


def format_number(value: int) -> str:
    return f"{value:,}".replace(",", " ")


@dataclass
class Piece:
    kind: str
    rotation: int
    x: int
    y: int


class TetrisGame:
    """Правила игры без привязки к терминалу."""

    def __init__(
        self,
        width: int = BOARD_WIDTH,
        height: int = BOARD_HEIGHT,
        rng: Optional[random.Random] = None,
    ) -> None:
        if width < 4 or height < 4:
            raise ValueError("слишком маленькое поле")
        self.width = width
        self.height = height
        self.rng = rng if rng is not None else random.Random()
        self.reset()

    def reset(self) -> None:
        self.board: List[List[Optional[str]]] = [
            [None] * self.width for _ in range(self.height)
        ]
        self.score = 0
        self.lines = 0
        self.level = 1
        self.paused = False
        self.game_over = False
        self._drop_elapsed = 0.0
        self._bag: List[str] = []
        self.next_kind = self._draw_kind()
        self.piece: Optional[Piece] = None
        self._spawn()

    def _draw_kind(self) -> str:
        if not self._bag:
            self._bag = list(KINDS)
            self.rng.shuffle(self._bag)
        return self._bag.pop()

    def _spawn(self) -> None:
        kind = self.next_kind
        self.next_kind = self._draw_kind()
        cells = SHAPES[kind][0]
        piece_width = max(x for x, _ in cells) + 1
        piece = Piece(
            kind=kind,
            rotation=0,
            x=(self.width - piece_width) // 2,
            y=0,
        )
        self.piece = piece
        if not self._fits(piece):
            self.game_over = True

    def _fits(
        self,
        piece: Piece,
        x: Optional[int] = None,
        y: Optional[int] = None,
        rotation: Optional[int] = None,
    ) -> bool:
        px = piece.x if x is None else x
        py = piece.y if y is None else y
        prot = piece.rotation if rotation is None else rotation
        for cx, cy in SHAPES[piece.kind][prot]:
            bx = px + cx
            by = py + cy
            if bx < 0 or bx >= self.width or by >= self.height:
                return False
            if by >= 0 and self.board[by][bx] is not None:
                return False
        return True

    def current_cells(self) -> List[Tuple[int, int]]:
        if self.piece is None:
            return []
        return [
            (self.piece.x + x, self.piece.y + y)
            for x, y in SHAPES[self.piece.kind][self.piece.rotation]
        ]

    def ghost_y(self) -> int:
        if self.piece is None:
            return 0
        y = self.piece.y
        while self._fits(self.piece, y=y + 1):
            y += 1
        return y

    def move(self, dx: int, dy: int) -> bool:
        if self.paused or self.game_over or self.piece is None:
            return False
        if not self._fits(self.piece, x=self.piece.x + dx, y=self.piece.y + dy):
            return False
        self.piece.x += dx
        self.piece.y += dy
        if dy > 0:
            self._drop_elapsed = 0.0
        return True

    def rotate(self, direction: int = 1) -> bool:
        if self.paused or self.game_over or self.piece is None:
            return False
        rotations = SHAPES[self.piece.kind]
        new_rotation = (self.piece.rotation + direction) % len(rotations)
        for dx, dy in ROTATION_KICKS:
            if self._fits(
                self.piece,
                x=self.piece.x + dx,
                y=self.piece.y + dy,
                rotation=new_rotation,
            ):
                self.piece.x += dx
                self.piece.y += dy
                self.piece.rotation = new_rotation
                return True
        return False

    def soft_drop(self) -> bool:
        if not self.move(0, 1):
            return False
        self.score += 1
        return True

    def hard_drop(self) -> int:
        if self.paused or self.game_over or self.piece is None:
            return 0
        distance = 0
        while self._fits(self.piece, y=self.piece.y + 1):
            self.piece.y += 1
            distance += 1
        self.score += distance * 2
        self._lock_piece()
        return distance

    def _clear_lines(self) -> int:
        kept = [row for row in self.board if any(cell is None for cell in row)]
        cleared = self.height - len(kept)
        if cleared:
            empty = [[None] * self.width for _ in range(cleared)]
            self.board = empty + kept
        return cleared

    def _lock_piece(self) -> None:
        piece = self.piece
        if piece is None:
            return
        locked_above = False
        for cx, cy in SHAPES[piece.kind][piece.rotation]:
            x = piece.x + cx
            y = piece.y + cy
            if 0 <= y < self.height and 0 <= x < self.width:
                self.board[y][x] = piece.kind
            elif y < 0:
                locked_above = True

        cleared = self._clear_lines()
        if cleared:
            points = (100, 300, 500, 800)[min(cleared, 4) - 1]
            self.score += points * self.level
            self.lines += cleared
            self.level = self.lines // 10 + 1

        self._drop_elapsed = 0.0
        if locked_above:
            self.game_over = True
        else:
            self._spawn()

    def drop_interval(self) -> float:
        return max(0.06, 0.75 * (0.85 ** (self.level - 1)))

    def advance(self, dt: float) -> bool:
        """Двигает фигуру по таймеру. Возвращает True, если что-то изменилось."""
        if self.paused or self.game_over or self.piece is None:
            return False
        self._drop_elapsed += max(0.0, dt)
        changed = False
        while self._drop_elapsed >= self.drop_interval():
            self._drop_elapsed -= self.drop_interval()
            if self._fits(self.piece, y=self.piece.y + 1):
                self.piece.y += 1
                changed = True
            else:
                self._lock_piece()
                changed = True
                break
        return changed

    def handle(self, action: str) -> bool:
        """Обрабатывает действие. Возвращает True, если игру нужно закрыть."""
        if action == "quit":
            return True
        if action == "restart":
            self.reset()
            return False
        if self.game_over:
            return False
        if action == "pause":
            self.paused = not self.paused
            return False
        if self.paused:
            return False
        if action == "left":
            self.move(-1, 0)
        elif action == "right":
            self.move(1, 0)
        elif action == "rotate":
            self.rotate(1)
        elif action == "rotate_ccw":
            self.rotate(-1)
        elif action == "down":
            self.soft_drop()
        elif action == "hard_drop":
            self.hard_drop()
        return False


def _parse_posix_input(data: bytearray) -> Tuple[List[str], bytearray]:
    """Разбирает накопленные байты, оставляя неполный хвост на следующий раз."""
    actions: List[str] = []
    index = 0
    while index < len(data):
        byte = data[index]
        if byte == 0x1B:
            if index + 1 >= len(data):
                break
            if data[index + 1] in (0x5B, 0x4F):
                end = index + 2
                while end < len(data) and not (0x40 <= data[end] <= 0x7E):
                    end += 1
                if end >= len(data):
                    break
                final = chr(data[end])
                action = POSIX_ARROWS.get(final)
                if action is not None:
                    actions.append(action)
                index = end + 1
                continue
            # Одиночный Esc или Alt+клавиша: сам Esc не является действием.
            index += 1
            continue

        if byte < 0x80:
            char = chr(byte)
            index += 1
        else:
            if byte >> 5 == 0b110:
                length = 2
            elif byte >> 4 == 0b1110:
                length = 3
            elif byte >> 3 == 0b11110:
                length = 4
            else:
                index += 1
                continue
            if index + length > len(data):
                break
            try:
                char = bytes(data[index:index + length]).decode("utf-8")
            except UnicodeDecodeError:
                index += length
                continue
            index += length

        action = action_for_char(char)
        if action is not None:
            actions.append(action)

    return actions, bytearray(data[index:])


class KeyReader:
    """Неблокирующее чтение клавиш на POSIX и Windows."""

    def __init__(self) -> None:
        self.fd: Optional[int] = None
        self.old_attrs: Optional[List[object]] = None
        self._pending = bytearray()
        if os.name != "nt":
            fd = sys.stdin.fileno()
            try:
                old_attrs = termios.tcgetattr(fd)
                tty.setcbreak(fd)
            except (OSError, ValueError, termios.error) as exc:
                raise PlaybackError(
                    "не удалось переключить терминал в режим игры"
                ) from exc
            self.fd = fd
            self.old_attrs = old_attrs

    def close(self) -> None:
        if self.fd is None or self.old_attrs is None:
            return
        try:
            termios.tcsetattr(self.fd, termios.TCSADRAIN, self.old_attrs)
        except (OSError, ValueError, termios.error):
            pass
        self.fd = None
        self.old_attrs = None

    def read(self) -> List[str]:
        if os.name == "nt":
            return self._read_windows()
        return self._read_posix()

    def _read_windows(self) -> List[str]:
        actions: List[str] = []
        try:
            while msvcrt.kbhit():
                char = msvcrt.getwch()
                if char in ("\x00", "\xe0"):
                    if not msvcrt.kbhit():
                        continue
                    code = msvcrt.getwch()
                    action = WINDOWS_ARROWS.get(code)
                    if action is not None:
                        actions.append(action)
                    continue
                action = action_for_char(char)
                if action is not None:
                    actions.append(action)
        except OSError:
            pass
        return actions

    def _read_posix(self) -> List[str]:
        if self.fd is None:
            return []
        data = bytearray(self._pending)
        self._pending.clear()

        while True:
            try:
                ready, _, _ = select.select([self.fd], [], [], 0)
            except (OSError, ValueError, InterruptedError):
                break
            if not ready:
                break
            try:
                chunk = os.read(self.fd, 64)
            except (OSError, InterruptedError):
                break
            if not chunk:
                break
            data.extend(chunk)

        # Стрелка обычно приходит целиком, но на медленном соединении
        # последовательность может разделиться. Дадим ей пару миллисекунд.
        if data.endswith(b"\x1b") or data.endswith(b"\x1b[") or data.endswith(
            b"\x1bO"
        ):
            try:
                ready, _, _ = select.select([self.fd], [], [], 0.002)
                if ready:
                    data.extend(os.read(self.fd, 64))
            except (OSError, ValueError, InterruptedError):
                pass

        actions, rest = _parse_posix_input(data)
        self._pending.extend(rest)
        return actions


def _fg(color: Color) -> str:
    return f"\x1b[38;2;{color[0]};{color[1]};{color[2]}m"


def _bg(color: Color) -> str:
    return f"\x1b[48;2;{color[0]};{color[1]};{color[2]}m"


def _dim(color: Color) -> Color:
    return (
        int(color[0] * 0.32),
        int(color[1] * 0.32),
        int(color[2] * 0.32),
    )


def visible_length(text: str) -> int:
    return len(ANSI_RE.sub("", text))


def _pad(text: str, width: int) -> str:
    return text + " " * max(0, width - visible_length(text))


def _center(text: str, width: int) -> str:
    padding = max(0, width - visible_length(text))
    left = padding // 2
    return " " * left + text + " " * (padding - left)


def _half_block(top: Optional[Color], bottom: Optional[Color]) -> str:
    if top is None and bottom is None:
        return BG_DEFAULT + " "
    if top is not None and bottom is not None:
        if top == bottom:
            return BG_DEFAULT + _fg(top) + "█"
        return _fg(top) + _bg(bottom) + "▀"
    if top is not None:
        return BG_DEFAULT + _fg(top) + "▀"
    return BG_DEFAULT + _fg(bottom) + "▄"


def _overlay(text: str, width: int) -> str:
    text = text[:width]
    padding = max(0, width - len(text))
    left = padding // 2
    return (
        _bg(OVERLAY_BG)
        + _fg(OVERLAY_TEXT)
        + " " * left
        + text
        + " " * (padding - left)
        + RESET
    )


def _colored_grid(game: TetrisGame) -> List[List[Optional[Color]]]:
    grid: List[List[Optional[Color]]] = [
        [COLORS.get(cell) for cell in row] for row in game.board
    ]
    piece = game.piece
    if piece is None or game.game_over:
        return grid

    for x, y in game.current_cells():
        if 0 <= y < game.height and 0 <= x < game.width:
            grid[y][x] = COLORS[piece.kind]

    ghost_y = game.ghost_y()
    ghost_color = _dim(COLORS[piece.kind])
    for cx, cy in SHAPES[piece.kind][piece.rotation]:
        x = piece.x + cx
        y = ghost_y + cy
        if (
            0 <= y < game.height
            and 0 <= x < game.width
            and grid[y][x] is None
        ):
            grid[y][x] = ghost_color
    return grid


def render_board(game: TetrisGame) -> List[str]:
    grid = _colored_grid(game)
    overlays: Dict[int, str] = {}
    if game.game_over:
        overlays[3] = _overlay("ИГРА", game.width)
        overlays[4] = _overlay("ОКОНЧЕНА", game.width)
    elif game.paused:
        overlays[4] = _overlay("ПАУЗА", game.width)

    border = _fg(BORDER_COLOR)
    lines = [border + "+" + "-" * game.width + "+" + RESET]
    content_index = 0
    for top_row in range(0, game.height, 2):
        bottom_row = top_row + 1
        top = grid[top_row]
        bottom = (
            grid[bottom_row]
            if bottom_row < game.height
            else [None] * game.width
        )
        cells = [
            _half_block(top[x], bottom[x]) for x in range(game.width)
        ]
        content = "".join(cells)
        if content_index in overlays:
            content = overlays[content_index]
        lines.append(
            border + "|" + RESET + content + RESET + border + "|" + RESET
        )
        content_index += 1
    lines.append(border + "+" + "-" * game.width + "+" + RESET)
    return lines


def _preview_lines(kind: str) -> List[str]:
    cells = SHAPES[kind][0]
    offset_x = (4 - (max(x for x, _ in cells) + 1)) // 2
    height = max(y for _, y in cells) + 1
    rows: List[str] = []
    for y in range(2):
        parts: List[str] = []
        for x in range(4):
            if y < height and (x - offset_x, y) in cells:
                parts.append(_fg(COLORS[kind]) + "██" + RESET)
            else:
                parts.append("  ")
        rows.append("".join(parts))
    return rows


def _panel_lines(game: TetrisGame) -> List[str]:
    def key_value(label: str, value: str) -> str:
        # Значение не должно вылезать за панель даже при очень большом счёте.
        value = value[: max(0, PANEL_WIDTH - visible_length(label) - 2)]
        return (
            _fg(LABEL_COLOR)
            + label
            + ": "
            + RESET
            + _fg(VALUE_COLOR)
            + value
            + RESET
        )

    lines = [
        key_value("СЧЁТ", format_number(game.score)),
        key_value("ЛИНИИ", format_number(game.lines)),
        key_value("УРОВЕНЬ", str(game.level)),
        "",
        _fg(LABEL_COLOR) + "СЛЕДУЮЩАЯ" + RESET,
    ]
    lines.extend(_preview_lines(game.next_kind))
    lines.append("")

    if game.game_over:
        lines.append(_fg(VALUE_COLOR) + "R — заново" + RESET)
    elif game.paused:
        lines.append(_fg(VALUE_COLOR) + "P — продолжить" + RESET)
    else:
        lines.append(_fg(LABEL_COLOR) + "P — пауза" + RESET)
    lines.append(_fg(LABEL_COLOR) + "Q — выход" + RESET)

    content_lines = game.height // 2
    if len(lines) < content_lines:
        lines.extend([""] * (content_lines - len(lines)))
    return lines[:content_lines]


def _stats_line(game: TetrisGame) -> str:
    return (
        _fg(LABEL_COLOR)
        + "СЧЁТ "
        + RESET
        + _fg(VALUE_COLOR)
        + format_number(game.score)
        + RESET
        + "   "
        + _fg(LABEL_COLOR)
        + "ЛИНИИ "
        + RESET
        + _fg(VALUE_COLOR)
        + format_number(game.lines)
        + RESET
        + "   "
        + _fg(LABEL_COLOR)
        + "УР "
        + RESET
        + _fg(VALUE_COLOR)
        + str(game.level)
        + RESET
    )


def _control_lines(columns: int) -> List[str]:
    full = [
        "← →  движение   ↑/Z  поворот",
        "↓  вниз   Space  сброс",
        "P  пауза  Q  выход  R  заново",
    ]
    short = [
        "←→ ↑/Z ↓  Space",
        "P пауза  Q выход",
    ]
    tiny = [
        "←→ ↑ ↓",
        "SPACE P Q",
    ]
    width = max(visible_length(line) for line in full)
    if columns >= width:
        chosen = full
    elif columns >= max(visible_length(line) for line in short):
        chosen = short
    elif columns >= max(visible_length(line) for line in tiny):
        chosen = tiny
    else:
        return []
    return [_fg(CONTROL_COLOR) + line + RESET for line in chosen]


def _wide_content(game: TetrisGame, columns: int, rows: int) -> List[str]:
    board = render_board(game)
    panel = _panel_lines(game)
    content: List[str] = [
        board[0] + " " * PANEL_GAP + " " * PANEL_WIDTH
    ]
    for index, panel_line in enumerate(panel):
        content.append(
            board[index + 1]
            + " " * PANEL_GAP
            + _pad(panel_line, PANEL_WIDTH)
        )
    content.append(
        board[-1] + " " * PANEL_GAP + " " * PANEL_WIDTH
    )

    if rows >= len(content) + 4:
        content.append("")
        for line in _control_lines(columns):
            content.append(_center(line, columns))
    return content


def _narrow_content(game: TetrisGame, columns: int, rows: int) -> List[str]:
    content: List[str] = []
    stats = _stats_line(game)
    if visible_length(stats) <= columns:
        content.append(_center(stats, columns))
    content.extend(_center(line, columns) for line in render_board(game))
    if rows >= len(content) + 3:
        controls = _control_lines(columns)
        if controls:
            content.append("")
            content.extend(_center(line, columns) for line in controls)
    return content


def _too_small_lines(
    columns: int,
    rows: int,
    terminal_columns: int,
    terminal_rows: int,
) -> List[str]:
    messages = [
        "Терминал слишком мал для тетриса.",
        "Нужно минимум 30×13 или 13×14.",
        f"Сейчас: {terminal_columns}×{terminal_rows}.",
        "Q — выход.",
    ]
    lines: List[str] = []
    for message in messages[:rows]:
        lines.append(message[:columns].center(columns))
    while len(lines) < rows:
        lines.append(" " * columns)
    return lines


def render_game(
    game: TetrisGame,
    terminal_columns: int,
    terminal_rows: int,
    clear: bool = False,
) -> str:
    columns = max(1, terminal_columns - 1)
    rows = max(1, terminal_rows - 1)

    if columns >= WIDE_WIDTH and rows >= BOARD_VIEW_HEIGHT:
        content = _wide_content(game, columns, rows)
    elif columns >= BOARD_VIEW_WIDTH and rows >= BOARD_VIEW_HEIGHT + 1:
        content = _narrow_content(game, columns, rows)
    else:
        content = _too_small_lines(
            columns, rows, terminal_columns, terminal_rows
        )

    top_pad = max(0, (rows - len(content)) // 2)
    lines = [" " * columns for _ in range(top_pad)]
    lines.extend(_pad(_center(line, columns), columns) for line in content)
    while len(lines) < rows:
        lines.append(" " * columns)
    lines = lines[:rows]

    prefix = (CLEAR if clear else "") + HOME
    return prefix + "\n".join(lines)


def play(terminal: TerminalSession) -> int:
    game = TetrisGame()
    reader = KeyReader()
    last_size: Optional[Tuple[int, int]] = None
    last_time = time.monotonic()
    dirty = True
    clear = True

    try:
        while True:
            now = time.monotonic()
            dt = min(0.1, max(0.0, now - last_time))
            last_time = now

            for action in reader.read():
                if game.handle(action):
                    return 0
                dirty = True

            if game.advance(dt):
                dirty = True

            size = terminal_size()
            if size != last_size:
                last_size = size
                dirty = True
                clear = True

            if dirty:
                terminal.write_frame(
                    render_game(game, size[0], size[1], clear=clear)
                )
                dirty = False
                clear = False

            time.sleep(0.01)
    finally:
        reader.close()


def main() -> int:
    if not (
        getattr(sys.stdin, "isatty", lambda: False)()
        and getattr(sys.stdout, "isatty", lambda: False)()
    ):
        print(
            "Тетрис запускается только в интерактивном терминале.",
            file=sys.stderr,
        )
        return 1

    try:
        with TerminalSession() as terminal:
            return play(terminal)
    except KeyboardInterrupt:
        return 130
    except BrokenPipeError:
        return 0
    except PlaybackError as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as exc:
        print(f"Ошибка терминала: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
