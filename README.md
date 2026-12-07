# ASCII Player

A terminal video and photo player for Linux. It renders video frames and still
images as color ASCII art using `ffmpeg` and automatically fits the output to
the terminal window.

[English](#english) · [Русский](#русский)

## English

### Features

- video playback with sound;
- still image viewing;
- 24-bit ANSI TrueColor and two character sets;
- aspect ratio preserved, accounting for terminal cells being roughly twice as
  tall as they are wide;
- automatic redraw when the terminal is resized;
- output size selection in characters with `--width`, `--height` and `--scale`;
- cursor and terminal settings restored correctly on exit, `Ctrl+C` and errors.

### Requirements

- Linux;
- Python 3.8+;
- `ffmpeg` and `ffprobe`;
- `ffplay` for audio (included in the `ffmpeg` package).

No third-party Python packages are required; only the standard library is used.

Debian/Ubuntu:

```bash
sudo apt update
sudo apt install python3 ffmpeg
```

Fedora:

```bash
sudo dnf install python3 ffmpeg
```

Arch Linux:

```bash
sudo pacman -S python ffmpeg
```

NixOS (with flakes):

```bash
nix --extra-experimental-features 'nix-command flakes' shell nixpkgs#python3 nixpkgs#ffmpeg
```

After entering the environment, `python3` and `ffmpeg` will be available in
`PATH`.

### Installation

Download the archive or clone the repository, then enter the project directory:

```bash
cd ascii-player
chmod +x play.py
```

### Usage

```bash
./play.py "/path/to/video.mp4"
./play.py "/path/to/photo.jpg"
```

If the path contains spaces, wrap it in quotes. You can also drag a file from
your file manager into the terminal, and the path will be inserted automatically.

### Options

```text
./play.py MEDIA_PATH [--fps N] [--charset {ascii,blocks}]
                     [--no-color] [--no-audio] [--scale K]
                     [--width N] [--height N]
```

- `MEDIA_PATH` — path to a video or image.
- `--fps N` — target video FPS. By default, the source FPS reported by `ffprobe`
  is used; this option has no effect on photos.
- `--charset ascii` — gradient `" .:-=+*#%@"` (default).
- `--charset blocks` — gradient `" ░▒▓█"`.
- `--no-color` — characters only, without 24-bit ANSI color.
- `--no-audio` — do not play the video's audio track.
- `--scale K` — fraction of the terminal size, from `0.1` to `1.0`. Default is
  `1.0` (maximum size while preserving aspect ratio).
- `--width N` — maximum image width in characters. Height is selected
  automatically with aspect ratio preserved.
- `--height N` — maximum image height in characters. Width is selected
  automatically with aspect ratio preserved.
- `--width` and `--height` can be used together: the image will fit inside an
  `N×M` box. The size cannot exceed the current terminal; `--scale` additionally
  limits it to a fraction of the screen.

Examples:

```bash
./play.py "video.mp4" --charset blocks
./play.py "video.mp4" --fps 30 --scale 0.75
./play.py "video.mp4" --width 90
./play.py "video.mp4" --width 120 --height 30
./play.py "video.mp4" --no-color
./play.py "video.mp4" --no-audio
./play.py "photo.jpg" --charset blocks
./play.py "photo.png" --height 30 --no-color
```

### Controls

- Press `Ctrl+C` to stop video playback.
- A photo stays on screen. Press `q`, `Esc` or `Enter` to exit; `Ctrl+C` also
  works. Photos are redrawn when the terminal is resized.
- If output is redirected to a file or pipe (not a terminal), a photo is printed
  once and the program exits.
- The cursor is hidden during playback. On exit, the cursor, terminal color and
  input mode are restored.

### Supported formats

Video: anything supported by the installed `ffmpeg` build (MP4, MKV, WebM, AVI,
MOV and others).

Images: JPG/JPEG, PNG, WebP, BMP, TIFF, AVIF, HEIC/HEIF, JPEG 2000 and JXL —
provided the corresponding codec is available in `ffmpeg`. GIF is handled as
video.

A 24-bit ANSI color-capable terminal is required for color mode. If colors are
displayed incorrectly, use `--no-color`.

### How it works

- `ffprobe` reports dimensions, display aspect ratio (DAR), source FPS and the
  presence of an audio track. The file type (photo or video) is determined from
  its format and extension.
- `ffmpeg` streams frames as `rgb24` through a pipe; the `fps` filter normalizes
  video frame rate, and `scale` reduces frames to an internal grid of 640 px on
  the long side. A photo is decoded as exactly one frame.
- `ffplay` plays only the video's audio track in parallel (`-nodisp -vn`). On
  exit, `Ctrl+C` or an error, all processes are terminated correctly.
- Every frame is recalculated for the current terminal size and the specified
  `--scale`/`--width`/`--height` limits. Terminal cells are assumed to be about
  twice as tall as they are wide, so proportions are preserved.
- Each cell's color is the average of four samples from the source RGB frame.
  Luminance is converted to a character, which is then colored with the escape
  sequence `\x1b[38;2;R;G;Bm`.
- The entire screen is assembled into a single string and written with one
  `write()`. The next video frame is scheduled with a monotonic timer that
  accounts for rendering time.
- Terminal size is checked before every video frame and while a photo is shown;
  when the window changes, the grid and screen are rebuilt automatically.

### Tests

The tests do not require `ffmpeg`:

```bash
python3 -m unittest discover -v
```

### License

This project is distributed under the MIT License. See [LICENSE](LICENSE) for
details.

## Русский

### Возможности

- воспроизведение видео со звуком;
- просмотр статичных изображений;
- 24-битный ANSI TrueColor и два набора символов;
- сохранение пропорций с учётом того, что терминальная клетка примерно в два
  раза выше своей ширины;
- автоматическая перерисовка при изменении размера терминала;
- выбор размера вывода в символах: `--width`, `--height` и `--scale`;
- корректное восстановление курсора и настроек терминала при выходе,
  `Ctrl+C` и ошибках.

### Зависимости

- Linux;
- Python 3.8+;
- `ffmpeg` и `ffprobe`;
- `ffplay` — для звука (входит в пакет `ffmpeg`).

Внешние Python-пакеты не нужны: используется только стандартная библиотека.

Debian/Ubuntu:

```bash
sudo apt update
sudo apt install python3 ffmpeg
```

Fedora:

```bash
sudo dnf install python3 ffmpeg
```

Arch Linux:

```bash
sudo pacman -S python ffmpeg
```

NixOS (если используются flakes):

```bash
nix --extra-experimental-features 'nix-command flakes' shell nixpkgs#python3 nixpkgs#ffmpeg
```

После входа в окружение `python3` и `ffmpeg` будут доступны в `PATH`.

### Установка

Скачайте архив или склонируйте репозиторий, затем перейдите в папку проекта:

```bash
cd ascii-player
chmod +x play.py
```

### Запуск

```bash
./play.py "/путь/к/видео.mp4"
./play.py "/путь/к/фото.jpg"
```

Если в пути есть пробелы, путь обязательно заключается в кавычки. Можно
перетащить файл из файлового менеджера в терминал — он подставит путь сам.

### Параметры

```text
./play.py MEDIA_PATH [--fps N] [--charset {ascii,blocks}]
                     [--no-color] [--no-audio] [--scale K]
                     [--width N] [--height N]
```

- `MEDIA_PATH` — путь к видео или изображению.
- `--fps N` — целевой FPS видео. По умолчанию используется исходный FPS,
  определённый через `ffprobe`; для фото параметр не используется.
- `--charset ascii` — градиент `" .:-=+*#%@"` (по умолчанию).
- `--charset blocks` — градиент `" ░▒▓█"`.
- `--no-color` — только символы, без 24-битного ANSI-цвета.
- `--no-audio` — не воспроизводить звук видео.
- `--scale K` — доля размера терминала, от `0.1` до `1.0`. По умолчанию `1.0`
  (максимальный размер с сохранением пропорций).
- `--width N` — максимальная ширина картинки в символах. Высота подбирается
  автоматически с сохранением пропорций.
- `--height N` — максимальная высота картинки в символах. Ширина подбирается
  автоматически с сохранением пропорций.
- `--width` и `--height` можно указывать вместе: картинка впишется в рамку
  `N×M`. Размер не может превышать текущий терминал; `--scale` дополнительно
  ограничивает его долей экрана.

Примеры:

```bash
./play.py "video.mp4" --charset blocks
./play.py "video.mp4" --fps 30 --scale 0.75
./play.py "video.mp4" --width 90
./play.py "video.mp4" --width 120 --height 30
./play.py "video.mp4" --no-color
./play.py "video.mp4" --no-audio
./play.py "photo.jpg" --charset blocks
./play.py "photo.png" --height 30 --no-color
```

### Управление

- Видео останавливается по `Ctrl+C`.
- Фото остаётся на экране. Для выхода нажмите `q`, `Esc` или `Enter`;
  `Ctrl+C` тоже работает. При изменении размера окна фото перерисовывается.
- Если вывод перенаправлен в файл или pipe (не терминал), фото печатается
  один раз, после чего программа завершается.
- Во время просмотра курсор скрыт, после выхода курсор, цвет терминала и режим
  ввода восстанавливаются.

### Поддерживаемые форматы

Видео: всё, что умеет декодировать установленная сборка `ffmpeg` (MP4, MKV,
WebM, AVI, MOV и другие).

Изображения: JPG/JPEG, PNG, WebP, BMP, TIFF, AVIF, HEIC/HEIF, JPEG 2000 и JXL
— если соответствующий кодек доступен в `ffmpeg`. GIF обрабатывается как
видео.

Для цветного режима терминал должен поддерживать 24-битный ANSI-цвет. Если
цвета отображаются неправильно, используйте `--no-color`.

### Как это устроено

- `ffprobe` сообщает размеры, display aspect ratio (DAR), исходный FPS и наличие
  звуковой дорожки. По формату и расширению определяется, фото это или видео.
- `ffmpeg` через pipe отдаёт кадры в `rgb24`; фильтр `fps` нормализует частоту
  видео, а `scale` уменьшает кадр до внутренней сетки 640 px по длинной стороне.
  Для фото запрашивается ровно один кадр.
- `ffplay` параллельно проигрывает только аудиодорожку видео (`-nodisp -vn`).
  При выходе, `Ctrl+C` или ошибке все процессы корректно завершаются.
- Каждый кадр пересчитывается под текущий размер терминала и заданные
  ограничения `--scale`/`--width`/`--height`. Учитывается, что символьная
  клетка примерно в два раза выше ширины, поэтому пропорции не растягиваются.
- Цвет каждой клетки — среднее четырёх точек исходного RGB-кадра. Яркость
  переводится в символ, затем символ окрашивается escape-последовательностью
  `\x1b[38;2;R;G;Bm`.
- Весь экран собирается в одну строку и записывается одним `write()`. Следующий
  кадр видео планируется по монотонному таймеру с учётом времени рендера.
- Размер терминала проверяется перед каждым кадром видео и во время показа
  фото; при изменении окна сетка и экран пересобираются автоматически.

### Тесты

Тесты не требуют `ffmpeg`:

```bash
python3 -m unittest discover -v
```

### Лицензия

Проект распространяется по лицензии MIT. Подробности — в файле
[LICENSE](LICENSE).
