#!/usr/bin/env python3
"""Воспроизведение видео и просмотр фото в терминале в виде ASCII-арта."""

from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import signal
import subprocess
import sys
import time
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Callable, List, Optional, Sequence, Tuple

if os.name == "nt":
    import msvcrt
else:
    import select
    import termios
    import tty

# ---------------------------------------------------------------------------
# Настройки внешнего вида
# ---------------------------------------------------------------------------

CHARSETS = {
    "ascii": " .:-=+*#%@",
    "blocks": " ░▒▓█",
}

# Команда запуска встроенного тетриса. Поддерживаются русское и латинское
# написание, регистр не важен.
TETRIS_COMMANDS = {"тетрис", "tetris"}

# Символ приблизительно в два раза выше своей ширины. Это учитывается при
# подборе сетки, чтобы круг оставался кругом, а не превращался в овал.
CELL_ASPECT = 2.0

# Внутреннее разрешение, из которого каждый кадр пересчитывается под текущий
# размер терминала. 640 точек по длинной стороне дают достаточно цвета/деталей
# и не создают лишней нагрузки на CPU.
DECODE_LONG_SIDE = 640

# Форматы, которые считаем статичными изображениями. GIF сюда намеренно не
# включён: анимированный GIF обрабатывается как короткое видео.
IMAGE_EXTENSIONS = {
    ".jpg", ".jpeg", ".jpe", ".jfif", ".png", ".webp", ".bmp",
    ".tif", ".tiff", ".avif", ".heic", ".heif", ".jp2", ".jxl",
}
IMAGE_FORMAT_NAMES = {
    "image2", "image2pipe", "png_pipe", "jpeg_pipe", "jpegls_pipe",
    "webp_pipe", "bmp_pipe", "tiff_pipe", "j2k_pipe", "jpeg2000_pipe",
}

HIDE_CURSOR = "\x1b[?25l"
SHOW_CURSOR = "\x1b[?25h"
RESET = "\x1b[0m"
HOME = "\x1b[H"
CLEAR = "\x1b[2J"
ALT_SCREEN_ON = "\x1b[?1049h"
ALT_SCREEN_OFF = "\x1b[?1049l"


class PlaybackError(RuntimeError):
    """Ожидаемая ошибка с понятным сообщением для пользователя."""


@dataclass(frozen=True)
class MediaInfo:
    path: Path
    width: int
    height: int
    fps: float
    duration: Optional[float]
    aspect: float
    has_audio: bool
    is_image: bool


@dataclass(frozen=True)
class Layout:
    term_columns: int
    term_rows: int
    render_columns: int
    render_rows: int
    grid_columns: int
    grid_rows: int
    left_pad: int
    top_pad: int

    @property
    def key(self) -> Tuple[int, int, int, int]:
        return (
            self.term_columns,
            self.term_rows,
            self.grid_columns,
            self.grid_rows,
        )


# ---------------------------------------------------------------------------
# Метаданные и проверка зависимостей
# ---------------------------------------------------------------------------


def parse_ratio(value: object) -> Optional[float]:
    """Разбирает строки ffprobe вида '30000/1001', '16:9' или 'N/A'."""
    if value is None:
        return None
    text = str(value).strip()
    if not text or text in {"N/A", "0/0", "0:1"}:
        return None
    try:
        number = Fraction(text.replace(":", "/"))
    except (ValueError, ZeroDivisionError):
        return None
    if number <= 0:
        return None
    result = float(number)
    return result if math.isfinite(result) else None


def is_image_file(path: Path, data: dict) -> bool:
    """Определяет статичное изображение по расширению и формату ffprobe."""
    format_name = str((data.get("format") or {}).get("format_name") or "")
    formats = {
        part.strip().lower() for part in format_name.split(",") if part.strip()
    }
    return (
        path.suffix.lower() in IMAGE_EXTENSIONS
        or bool(formats & IMAGE_FORMAT_NAMES)
    )


def probe_media(path: Path) -> MediaInfo:
    """Возвращает размеры, исходный FPS, длительность, DAR и тип файла."""
    if shutil.which("ffprobe") is None:
        raise PlaybackError(
            "не найден ffprobe. Установите пакет ffmpeg (в нём есть ffprobe)."
        )

    command = [
        "ffprobe",
        "-v",
        "error",
        "-show_streams",
        "-show_format",
        "-of",
        "json",
        str(path),
    ]

    try:
        result = subprocess.run(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
            check=False,
        )
    except FileNotFoundError as exc:
        raise PlaybackError("не удалось запустить ffprobe.") from exc
    except subprocess.TimeoutExpired as exc:
        raise PlaybackError("ffprobe не успел прочитать метаданные файла.") from exc

    if result.returncode != 0:
        details = (result.stderr or "").strip()
        raise PlaybackError(
            "ffprobe не смог открыть файл"
            + (f":\n{details}" if details else ".")
        )

    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise PlaybackError("ffprobe вернул некорректные данные.") from exc

    streams = data.get("streams") or []
    video_streams = [
        stream
        for stream in streams
        if stream.get("codec_type") == "video"
        and not (stream.get("disposition") or {}).get("attached_pic")
    ]
    if not video_streams:
        video_streams = [
            stream for stream in streams if stream.get("codec_type") == "video"
        ]
    if not video_streams:
        raise PlaybackError("в файле не найден видеопоток.")

    has_audio = any(
        stream.get("codec_type") == "audio" for stream in streams
    )

    stream = video_streams[0]
    try:
        width = int(stream["width"])
        height = int(stream["height"])
    except (KeyError, TypeError, ValueError) as exc:
        raise PlaybackError("не удалось определить разрешение кадра.") from exc

    if width <= 0 or height <= 0:
        raise PlaybackError("поток имеет некорректный размер кадра.")

    fps = (
        parse_ratio(stream.get("avg_frame_rate"))
        or parse_ratio(stream.get("r_frame_rate"))
        or 25.0
    )

    duration: Optional[float] = None
    raw_duration = (data.get("format") or {}).get("duration")
    try:
        parsed_duration = float(raw_duration)
        if math.isfinite(parsed_duration) and parsed_duration > 0:
            duration = parsed_duration
    except (TypeError, ValueError):
        pass

    aspect = parse_ratio(stream.get("display_aspect_ratio"))
    if aspect is None:
        sar = parse_ratio(stream.get("sample_aspect_ratio")) or 1.0
        aspect = width * sar / height
    if not math.isfinite(aspect) or aspect <= 0:
        aspect = width / height

    # ffmpeg по умолчанию автоматически поворачивает кадр по display matrix.
    # После поворота на 90/270 градусов ширина и высота меняются местами.
    rotation = 0.0
    for side_data in stream.get("side_data_list") or []:
        raw_rotation = side_data.get("rotation")
        if raw_rotation is not None:
            try:
                rotation = float(raw_rotation)
            except (TypeError, ValueError):
                pass
            break
    tags = stream.get("tags") or {}
    if rotation == 0.0:
        for key in ("rotate", "rotation"):
            raw_rotation = tags.get(key)
            if raw_rotation is not None:
                try:
                    rotation = float(raw_rotation)
                except (TypeError, ValueError):
                    pass
                break
    if abs(round(rotation)) % 180 == 90:
        aspect = 1.0 / aspect

    return MediaInfo(
        path=path,
        width=width,
        height=height,
        fps=fps,
        duration=duration,
        aspect=aspect,
        has_audio=has_audio,
        is_image=is_image_file(path, data),
    )


def check_dependencies() -> None:
    missing = [tool for tool in ("ffmpeg", "ffprobe") if shutil.which(tool) is None]
    if missing:
        raise PlaybackError(
            "не найдены: {}. Установите ffmpeg.".format(", ".join(missing))
        )


# ---------------------------------------------------------------------------
# Геометрия терминала и подготовка выборки пикселей
# ---------------------------------------------------------------------------


def terminal_size() -> Tuple[int, int]:
    """Текущий размер терминала; безопасный fallback для перенаправленного вывода."""
    try:
        size = shutil.get_terminal_size(fallback=(80, 24))
        return max(1, size.columns), max(1, size.lines)
    except OSError:
        return 80, 24


def decode_dimensions(aspect: float) -> Tuple[int, int]:
    """Размер RGB-кадра из ffmpeg с сохранением пропорций и пределом 640 px."""
    if aspect >= 1.0:
        width = DECODE_LONG_SIDE
        height = max(2, int(round(width / aspect)))
    else:
        height = DECODE_LONG_SIDE
        width = max(2, int(round(height * aspect)))
    return width, height


def make_layout(
    term_columns: int,
    term_rows: int,
    aspect: float,
    scale: float,
    max_columns: Optional[int] = None,
    max_rows: Optional[int] = None,
) -> Layout:
    """
    Подбирает размер ASCII-сетки.

    Физическое соотношение сторон клетки терминала примерно 1:2, поэтому
    ширина клетки считается как 1, а высота как CELL_ASPECT. Один столбец и
    одна строка остаются запасными: так последний символ не вызывает
    автоматический перенос/прокрутку терминала.

    max_columns и max_rows дополнительно ограничивают сетку в символах.
    В заданную рамку изображение вписывается с сохранением пропорций.
    """
    render_columns = max(1, term_columns - 1)
    render_rows = max(1, term_rows - 1)

    max_width = max(1, int(render_columns * scale))
    max_height = max(1, int(render_rows * scale))
    if max_columns is not None:
        max_width = min(max_width, max(1, max_columns))
    if max_rows is not None:
        max_height = min(max_height, max(1, max_rows))

    grid_columns = max_width
    grid_rows = max(1, int(round(grid_columns / (CELL_ASPECT * aspect))))

    if grid_rows > max_height:
        grid_rows = max_height
        grid_columns = max(
            1, int(round(grid_rows * CELL_ASPECT * aspect))
        )

    grid_columns = min(grid_columns, max_width)
    grid_rows = min(grid_rows, max_height)

    left_pad = max(0, (render_columns - grid_columns) // 2)
    top_pad = max(0, (render_rows - grid_rows) // 2)

    return Layout(
        term_columns=term_columns,
        term_rows=term_rows,
        render_columns=render_columns,
        render_rows=render_rows,
        grid_columns=grid_columns,
        grid_rows=grid_rows,
        left_pad=left_pad,
        top_pad=top_pad,
    )


def build_sample_offsets(
    source_width: int,
    source_height: int,
    grid_columns: int,
    grid_rows: int,
) -> List[List[Tuple[int, int, int, int]]]:
    """
    Для каждой клетки заранее вычисляет четыре смещения в RGB-буфере.

    Усреднение четырёх точек внутри площадки клетки даёт более стабильный цвет,
    чем выбор одного центрального пикселя, и не требует тяжёлого resize в Python.
    """
    x_low = [
        min(source_width - 1, int((x + 0.25) * source_width / grid_columns))
        for x in range(grid_columns)
    ]
    x_high = [
        min(source_width - 1, int((x + 0.75) * source_width / grid_columns))
        for x in range(grid_columns)
    ]

    offsets: List[List[Tuple[int, int, int, int]]] = []
    for y in range(grid_rows):
        y_low = min(
            source_height - 1,
            int((y + 0.25) * source_height / grid_rows),
        )
        y_high = min(
            source_height - 1,
            int((y + 0.75) * source_height / grid_rows),
        )
        row_low = y_low * source_width
        row_high = y_high * source_width

        row_offsets: List[Tuple[int, int, int, int]] = []
        for x in range(grid_columns):
            xl = x_low[x]
            xh = x_high[x]
            row_offsets.append(
                (
                    (row_low + xl) * 3,
                    (row_low + xh) * 3,
                    (row_high + xl) * 3,
                    (row_high + xh) * 3,
                )
            )
        offsets.append(row_offsets)

    return offsets


def build_luminance_lut(charset: str) -> Tuple[str, ...]:
    """Таблица 256 -> символ для быстрого перевода яркости."""
    last = len(charset) - 1
    return tuple(charset[(value * last) // 255] for value in range(256))


# ---------------------------------------------------------------------------
# Терминал и отрисовка
# ---------------------------------------------------------------------------


def enable_windows_vt() -> bool:
    """Включает обработку ANSI escape-последовательностей в консоли Windows."""
    if os.name != "nt":
        return True

    try:
        import ctypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.GetStdHandle.argtypes = [ctypes.c_uint32]
        kernel32.GetStdHandle.restype = ctypes.c_void_p
        kernel32.GetConsoleMode.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_uint32),
        ]
        kernel32.GetConsoleMode.restype = ctypes.c_int
        kernel32.SetConsoleMode.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        kernel32.SetConsoleMode.restype = ctypes.c_int

        # STD_OUTPUT_HANDLE == -11
        handle = kernel32.GetStdHandle(ctypes.c_uint32(-11))
        mode = ctypes.c_uint32()
        if not handle or not kernel32.GetConsoleMode(
            handle, ctypes.byref(mode)
        ):
            return False

        enable_processed_output = 0x0001
        enable_virtual_terminal = 0x0004
        return bool(
            kernel32.SetConsoleMode(
                handle,
                mode.value | enable_processed_output | enable_virtual_terminal,
            )
        )
    except Exception:
        # Не роняем программу из-за нестандартной консоли: вызывающий код
        # увидит False и сможет сообщить пользователю понятную ошибку.
        return False


class TerminalSession:
    """Скрывает курсор, включает alternate screen и всегда всё возвращает назад."""

    def __init__(self) -> None:
        self.is_tty = bool(getattr(sys.stdout, "isatty", lambda: False)())
        self.active = False

    def __enter__(self) -> "TerminalSession":
        self.active = True
        try:
            if self.is_tty and os.name == "nt" and not enable_windows_vt():
                raise PlaybackError(
                    "консоль Windows не поддерживает ANSI-последовательности. "
                    "Запустите плеер в Windows Terminal (Windows 10/11)."
                )
            if self.is_tty:
                sys.stdout.write(ALT_SCREEN_ON + HIDE_CURSOR + CLEAR + HOME)
            else:
                sys.stdout.write(HIDE_CURSOR)
            sys.stdout.flush()
        except BaseException:
            self.active = False
            raise
        return self

    def write_frame(self, frame: str) -> None:
        # Один вызов write на целый кадр: без построчной перерисовки и мерцания.
        sys.stdout.write(frame)
        sys.stdout.flush()

    def __exit__(self, exc_type, exc, tb) -> bool:
        if not self.active:
            return False
        cleanup = RESET + SHOW_CURSOR
        if self.is_tty:
            cleanup += ALT_SCREEN_OFF
        else:
            cleanup += "\n"
        try:
            sys.stdout.write(cleanup)
            sys.stdout.flush()
        except (OSError, ValueError):
            # Вывод мог быть закрыт (например, пользователь закрыл терминал).
            pass
        self.active = False
        return False


def render_frame(
    frame: bytes,
    offsets: List[List[Tuple[int, int, int, int]]],
    layout: Layout,
    luminance_lut: Tuple[str, ...],
    color: bool,
    clear: bool,
    footer: str = "",
) -> str:
    """Собирает весь экран в одну строку и возвращает её для одного write()."""
    blank_line = " " * layout.render_columns
    left_pad = " " * layout.left_pad
    right_pad = " " * max(
        0,
        layout.render_columns - layout.left_pad - layout.grid_columns,
    )

    image_lines: List[str] = []
    for row in offsets:
        pieces: List[str] = []
        append = pieces.append
        for o0, o1, o2, o3 in row:
            r = (frame[o0] + frame[o1] + frame[o2] + frame[o3]) >> 2
            g = (frame[o0 + 1] + frame[o1 + 1] + frame[o2 + 1] + frame[o3 + 1]) >> 2
            b = (frame[o0 + 2] + frame[o1 + 2] + frame[o2 + 2] + frame[o3 + 2]) >> 2
            luminance = (r * 299 + g * 587 + b * 114) // 1000
            char = luminance_lut[luminance]
            if color:
                append(f"\x1b[38;2;{r};{g};{b}m{char}")
            else:
                append(char)
        image_lines.append(left_pad + "".join(pieces) + right_pad)

    bottom_pad = max(
        0,
        layout.render_rows - layout.top_pad - layout.grid_rows,
    )
    lines = (
        [blank_line] * layout.top_pad
        + image_lines
        + [blank_line] * bottom_pad
    )

    prefix = CLEAR + HOME if clear else HOME
    screen = prefix + "\n".join(lines)
    if footer:
        # Подсказка занимает последнюю, зарезервированную строку терминала.
        visible_footer = footer[: layout.render_columns]
        footer_pad = max(
            0,
            (layout.render_columns - len(visible_footer)) // 2,
        )
        screen += "\n" + " " * footer_pad + visible_footer
    return screen + RESET


# ---------------------------------------------------------------------------
# Декодирование и темп воспроизведения
# ---------------------------------------------------------------------------


def make_ffmpeg_command(
    info: MediaInfo,
    target_fps: float,
    decode_width: int,
    decode_height: int,
) -> List[str]:
    """Формирует команду ffmpeg, отдающую RGB24-кадры через stdout."""
    scale_filter = (
        f"scale={decode_width}:{decode_height}:flags=area,"
        "setsar=1,format=rgb24"
    )
    if info.is_image:
        video_filter = scale_filter
        frame_options = ["-frames:v", "1"]
    else:
        fps_text = f"{target_fps:.10g}"
        video_filter = f"fps={fps_text},{scale_filter}"
        frame_options = []

    return [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostdin",
        "-i",
        str(info.path),
        "-map",
        "0:v:0",
        "-an",
        "-sn",
        "-dn",
        *frame_options,
        "-vf",
        video_filter,
        "-pix_fmt",
        "rgb24",
        "-f",
        "rawvideo",
        # Отдельная синхронизация кадров не нужна: частотой уже управляет
        # фильтр fps, а для фото запрашивается ровно один кадр. Опция
        # -vsync удалена в ffmpeg 9, поэтому не используем её вовсе.
        "pipe:1",
    ]


def make_audio_command(info: MediaInfo) -> List[str]:
    """ffplay проигрывает только звуковую дорожку, пока видео рисует Python."""
    return [
        "ffplay",
        "-hide_banner",
        "-loglevel",
        "error",
        "-nodisp",
        "-autoexit",
        "-vn",
        str(info.path),
    ]


def start_audio(info: MediaInfo) -> Optional[subprocess.Popen]:
    """Запускает ffplay, если он доступен; иначе видео играет без звука."""
    if shutil.which("ffplay") is None:
        return None
    try:
        return subprocess.Popen(
            make_audio_command(info),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        return None


def stop_process(process: Optional[subprocess.Popen]) -> None:
    if process is None:
        return

    # Сначала закрываем читаемый конец pipe: если ffmpeg в этот момент
    # заблокирован на записи кадра, он сразу получит EPIPE/EOF и сможет выйти.
    if process.stdout is not None:
        try:
            process.stdout.close()
        except OSError:
            pass

    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=0.3)
        except subprocess.TimeoutExpired:
            process.kill()
            try:
                process.wait(timeout=0.3)
            except subprocess.TimeoutExpired:
                pass


def play_video(
    info: MediaInfo,
    args: argparse.Namespace,
    terminal: TerminalSession,
) -> None:
    charset = CHARSETS[args.charset]
    luminance_lut = build_luminance_lut(charset)
    target_fps = float(args.fps if args.fps is not None else info.fps)
    if not math.isfinite(target_fps) or target_fps <= 0:
        raise PlaybackError("не удалось определить FPS видео; задайте --fps.")

    decode_width, decode_height = decode_dimensions(info.aspect)
    frame_size = decode_width * decode_height * 3
    frame_interval = 1.0 / target_fps
    command = make_ffmpeg_command(info, target_fps, decode_width, decode_height)

    process: Optional[subprocess.Popen] = None
    audio_process: Optional[subprocess.Popen] = None
    frames_rendered = 0

    try:
        try:
            process = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
        except OSError as exc:
            raise PlaybackError(f"не удалось запустить ffmpeg: {exc}") from exc

        if info.has_audio and not args.no_audio:
            audio_process = start_audio(info)

        assert process.stdout is not None
        stream = process.stdout

        offsets: Optional[List[List[Tuple[int, int, int, int]]]] = None
        previous_layout_key: Optional[Tuple[int, int, int, int]] = None
        next_frame_at = time.monotonic()

        while True:
            frame = stream.read(frame_size)
            if not frame:
                break
            if len(frame) != frame_size:
                # ffmpeg завершился посреди кадра (повреждённый файл/обрыв).
                break

            term_columns, term_rows = terminal_size()
            layout = make_layout(
                term_columns,
                term_rows,
                info.aspect,
                args.scale,
                max_columns=args.width,
                max_rows=args.height,
            )

            clear = layout.key != previous_layout_key
            if clear:
                offsets = build_sample_offsets(
                    decode_width,
                    decode_height,
                    layout.grid_columns,
                    layout.grid_rows,
                )
                previous_layout_key = layout.key

            assert offsets is not None
            screen = render_frame(
                frame,
                offsets,
                layout,
                luminance_lut,
                color=not args.no_color,
                clear=clear,
            )
            terminal.write_frame(screen)
            frames_rendered += 1

            # Абсолютный дедлайн следующего кадра учитывает время рендера и
            # записи только что показанного кадра.
            next_frame_at += frame_interval
            now = time.monotonic()
            if next_frame_at < now - frame_interval:
                # Сильно отстали (медленный терминал). Не догоняем пачкой
                # кадров, а заново синхронизируемся с реальным временем.
                next_frame_at = now
            delay = next_frame_at - now
            if delay > 0:
                time.sleep(delay)

        if frames_rendered == 0:
            raise PlaybackError(
                "ffmpeg не выдал ни одного кадра. Проверьте файл и кодек."
            )
    finally:
        stop_process(process)
        stop_process(audio_process)


def wait_for_image_exit(
    redraw: Callable[[], None],
    terminal: TerminalSession,
) -> None:
    """
    Удерживает статичное изображение на экране.

    В терминале ждёт q/Esc/Enter или Ctrl+C и перерисовывает картинку при
    изменении размера окна. Если вывод не является терминалом, изображение
    печатается один раз и программа завершается.
    """
    if not terminal.is_tty:
        return

    if os.name == "nt":
        wait_for_image_exit_windows(redraw)
    else:
        wait_for_image_exit_posix(redraw)


def wait_for_image_exit_windows(redraw: Callable[[], None]) -> None:
    """Ждёт клавишу через msvcrt и следит за размером окна Windows."""
    previous_size = terminal_size()
    stdin_is_tty = sys.stdin.isatty()

    try:
        while True:
            if stdin_is_tty:
                while msvcrt.kbhit():
                    key = msvcrt.getwch()
                    if key in {"\x00", "\xe0"}:
                        # Специальная клавиша (стрелки, PgUp/PgDn и т. п.):
                        # второй байт — скан-код, а не обычный символ.
                        if msvcrt.kbhit():
                            msvcrt.getwch()
                        continue
                    if key in {"q", "Q", "\x1b", "\r", "\n", "\x03"}:
                        return

            time.sleep(0.1)
            current_size = terminal_size()
            if current_size != previous_size:
                redraw()
                previous_size = current_size
    except OSError:
        # Консоль закрылась или stdin перестал быть доступен.
        return


def wait_for_image_exit_posix(redraw: Callable[[], None]) -> None:
    """Ждёт клавишу через termios/select и следит за размером окна."""
    fd: Optional[int] = None
    old_attrs: Optional[List[object]] = None
    if sys.stdin.isatty():
        try:
            fd = sys.stdin.fileno()
            old_attrs = termios.tcgetattr(fd)
            tty.setcbreak(fd)
        except (OSError, ValueError):
            if fd is not None and old_attrs is not None:
                try:
                    termios.tcsetattr(fd, termios.TCSADRAIN, old_attrs)
                except (OSError, ValueError):
                    pass
            fd = None
            old_attrs = None

    previous_size = terminal_size()
    try:
        while True:
            if fd is not None:
                try:
                    ready, _, _ = select.select([fd], [], [], 0.1)
                except InterruptedError:
                    ready = []
                except (OSError, ValueError):
                    # Терминал закрылся или перестал быть доступен.
                    break

                if ready:
                    try:
                        key = os.read(fd, 1)
                    except OSError:
                        key = b""
                    if not key or key in {
                        b"q",
                        b"Q",
                        b"\x1b",
                        b"\r",
                        b"\n",
                        b"\x03",
                    }:
                        break
            else:
                time.sleep(0.2)

            current_size = terminal_size()
            if current_size != previous_size:
                redraw()
                previous_size = current_size
    finally:
        if fd is not None and old_attrs is not None:
            try:
                termios.tcsetattr(fd, termios.TCSADRAIN, old_attrs)
            except (OSError, ValueError):
                pass


def play_image(
    info: MediaInfo,
    args: argparse.Namespace,
    terminal: TerminalSession,
) -> None:
    """Декодирует изображение одним кадром и удерживает его на экране."""
    charset = CHARSETS[args.charset]
    luminance_lut = build_luminance_lut(charset)
    decode_width, decode_height = decode_dimensions(info.aspect)
    frame_size = decode_width * decode_height * 3
    command = make_ffmpeg_command(info, info.fps, decode_width, decode_height)

    process: Optional[subprocess.Popen] = None
    try:
        try:
            process = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
        except OSError as exc:
            raise PlaybackError(f"не удалось запустить ffmpeg: {exc}") from exc

        assert process.stdout is not None
        frame = process.stdout.read(frame_size)
        if len(frame) != frame_size:
            raise PlaybackError(
                "ffmpeg не смог декодировать изображение. "
                "Проверьте формат файла."
            )

        # Кадр уже получен; не держим decoder запущенным, пока пользователь
        # рассматривает изображение.
        stop_process(process)
        process = None

        offsets: Optional[List[List[Tuple[int, int, int, int]]]] = None
        previous_layout_key: Optional[Tuple[int, int, int, int]] = None

        footer = ""
        if terminal.is_tty:
            footer = (
                "q — выход"
                if sys.stdin.isatty()
                else "Ctrl+C — выход"
            )

        def redraw() -> None:
            nonlocal offsets, previous_layout_key
            term_columns, term_rows = terminal_size()
            layout = make_layout(
                term_columns,
                term_rows,
                info.aspect,
                args.scale,
                max_columns=args.width,
                max_rows=args.height,
            )
            if layout.key != previous_layout_key:
                offsets = build_sample_offsets(
                    decode_width,
                    decode_height,
                    layout.grid_columns,
                    layout.grid_rows,
                )
                previous_layout_key = layout.key

            assert offsets is not None
            screen = render_frame(
                frame,
                offsets,
                layout,
                luminance_lut,
                color=not args.no_color,
                clear=True,
                footer=footer,
            )
            terminal.write_frame(screen)

        redraw()
        wait_for_image_exit(redraw, terminal)
    finally:
        stop_process(process)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def positive_float(value: str) -> float:
    try:
        number = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("ожидается число больше нуля") from exc
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("ожидается число больше нуля")
    return number


def positive_int(value: str) -> int:
    try:
        number = int(value, 10)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            "ожидается целое число больше нуля"
        ) from exc
    if number <= 0:
        raise argparse.ArgumentTypeError("ожидается целое число больше нуля")
    return number


def scale_fraction(value: str) -> float:
    try:
        number = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("ожидается число от 0.1 до 1.0") from exc
    if not math.isfinite(number) or not (0.1 <= number <= 1.0):
        raise argparse.ArgumentTypeError("масштаб должен быть в диапазоне 0.1..1.0")
    return number


def is_tetris_command(value: str) -> bool:
    """Проверяет, что вместо файла запрошен запуск тетриса."""
    return value.casefold() in TETRIS_COMMANDS


def run_tetris() -> int:
    """Запускает встроенный тетрис, не требуя ffmpeg."""
    # tetris.py импортирует общие константы и TerminalSession из play.
    # При запуске через `python play.py` модуль называется __main__, поэтому
    # регистрируем его под именем play, чтобы не выполнять файл второй раз.
    sys.modules.setdefault("play", sys.modules[__name__])
    from tetris import main as tetris_main

    return tetris_main()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="play.py",
        description=(
            "Воспроизводит видео и показывает изображения в терминале "
            "цветным ASCII-артом."
        ),
        epilog=(
            "Примеры:\n"
            '  ./play.py "video.mp4"\n'
            '  ./play.py "photo.jpg" --charset blocks\n'
            '  ./play.py "video.mp4" --charset blocks --scale 0.8\n'
            '  ./play.py "video.mp4" --fps 30 --no-color\n'
            '  ./play.py "video.mp4" --width 100 --height 30\n'
            '  ./play.py "video.mp4" --no-audio\n'
            "  ./play.py тетрис"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "media_path",
        help="путь к видеофайлу или изображению",
    )
    parser.add_argument(
        "--fps",
        type=positive_float,
        default=None,
        metavar="N",
        help="целевой FPS видео (по умолчанию — исходный FPS)",
    )
    parser.add_argument(
        "--charset",
        choices=sorted(CHARSETS),
        default="ascii",
        help="набор символов: ascii или blocks (по умолчанию: ascii)",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="не использовать 24-битный ANSI-цвет",
    )
    parser.add_argument(
        "--no-audio",
        action="store_true",
        help="не воспроизводить звуковую дорожку видео",
    )
    parser.add_argument(
        "--scale",
        type=scale_fraction,
        default=1.0,
        metavar="K",
        help="доля размера терминала, 0.1..1.0 (по умолчанию: 1.0)",
    )
    parser.add_argument(
        "--width",
        type=positive_int,
        default=None,
        metavar="N",
        help="максимальная ширина в символах (по умолчанию — весь терминал)",
    )
    parser.add_argument(
        "--height",
        type=positive_int,
        default=None,
        metavar="N",
        help="максимальная высота в символах (по умолчанию — весь терминал)",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    # Некоторые локали объявляют stdout как ASCII. Блочные символы должны
    # гарантированно кодироваться в UTF-8.
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError):
        pass

    # Выход по SIGTERM/SIGHUP/SIGBREAK проходит через тот же finally,
    # что и Ctrl+C. SIGHUP есть не на всех платформах, а SIGBREAK позволяет
    # корректно завершиться по Ctrl+Break в Windows.
    def interrupt_handler(signum, frame) -> None:  # noqa: ARG001
        raise KeyboardInterrupt

    for signal_name in ("SIGTERM", "SIGBREAK", "SIGHUP"):
        signal_value = getattr(signal, signal_name, None)
        if signal_value is None:
            continue
        try:
            signal.signal(signal_value, interrupt_handler)
        except (OSError, ValueError):
            pass

    if is_tetris_command(args.media_path):
        return run_tetris()

    media_path = Path(args.media_path).expanduser()
    if not media_path.is_file():
        parser.error(f"файл не найден: {media_path}")

    try:
        check_dependencies()
        info = probe_media(media_path)
        if (
            not info.is_image
            and info.has_audio
            and not args.no_audio
            and shutil.which("ffplay") is None
        ):
            print(
                "Предупреждение: ffplay не найден; видео будет без звука.",
                file=sys.stderr,
            )
        with TerminalSession() as terminal:
            if info.is_image:
                play_image(info, args, terminal)
            else:
                play_video(info, args, terminal)
    except KeyboardInterrupt:
        return 130
    except BrokenPipeError:
        # Например, вывод перенаправлен в head/закрытый терминал.
        try:
            devnull = os.open(os.devnull, os.O_WRONLY)
            os.dup2(devnull, sys.stdout.fileno())
        except OSError:
            pass
        return 0
    except PlaybackError as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
