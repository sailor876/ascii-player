# ASCII Player

A terminal video and photo player for Linux, Windows and Termux (Android). It
renders video frames and still images as color ASCII art using `ffmpeg` and
automatically fits the output to the terminal window.

[English](#english) · [Русский](#русский)

## English

### Features

- video playback with sound;
- still image viewing;
- built-in color Tetris with score, levels and next-piece preview
  (`./play.py тетрис`);
- 24-bit ANSI TrueColor and two character sets;
- aspect ratio preserved, accounting for terminal cells being roughly twice as
  tall as they are wide;
- automatic redraw when the terminal is resized;
- output size selection in characters with `--width`, `--height` and `--scale`;
- cursor and terminal settings restored correctly on exit, `Ctrl+C` and errors;
- support for Linux, Windows 10/11 and Termux on Android.

### Requirements

- Linux, Windows 10/11 or Termux on Android;
- Python 3.8+;
- `ffmpeg` and `ffprobe`;
- `ffplay` for audio (optional, included in most `ffmpeg` builds).

No third-party Python packages are required; only the standard library is used.
The built-in Tetris needs only Python — `ffmpeg` is not required for it.

In color mode the terminal must support 24-bit ANSI TrueColor. On Windows, use
Windows Terminal or another terminal with ANSI support. The player enables ANSI
mode in the Windows console itself, but Windows 10 or newer is required for
that.

#### Linux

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

#### Windows

Install Python and ffmpeg from PowerShell:

```powershell
winget install Python.Python.3.12
winget install Gyan.FFmpeg
```

You can also install Python from [python.org](https://www.python.org/) (enable
"Add python.exe to PATH" during setup) and a full ffmpeg build from
[ffmpeg.org](https://ffmpeg.org/download.html), then add its `bin` directory to
`PATH`.

Open a new terminal and check that the tools are available:

```powershell
python --version
ffmpeg -version
```

If Python is installed as `py`, use `py play.py ...` instead of
`python play.py ...`. A full ffmpeg build includes `ffplay`; without it video
plays without sound.

#### Termux (Android)

```bash
pkg update
pkg install python ffmpeg
termux-setup-storage
```

`termux-setup-storage` grants access to shared storage; files are then available
under `~/storage/shared/...`. Install Termux from F-Droid or GitHub, not from
Google Play — the Play Store version is no longer maintained.

`ffplay` may be missing from the Termux ffmpeg build; in that case the player
warns and continues without sound. Use `--no-audio` to skip the audio track
explicitly.

### Installation

Clone the repository or download the archive, then enter the project directory:

```bash
git clone https://github.com/sailor876/ascii-player.git
cd ascii-player
chmod +x play.py
```

On Windows, `chmod` is not needed. Just open PowerShell or Windows Terminal in
the project directory.

### Usage

Linux and Termux:

```bash
./play.py "/path/to/video.mp4"
./play.py "/path/to/photo.jpg"
./play.py тетрис
```

Windows:

```powershell
python play.py "C:\Users\you\Videos\video.mp4"
python play.py "C:\Users\you\Pictures\photo.jpg"
python play.py тетрис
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

On Windows, replace `./play.py` with `python play.py`.

### Controls

- Press `Ctrl+C` to stop video playback.
- On Windows, `Ctrl+C` works in Windows Terminal and PowerShell, just like in a
  Linux terminal. Closing the terminal window also stops playback correctly.
- In Termux, send `Ctrl+C` with the extra keys row above the keyboard or with
  `Volume Down + C` (depending on your keyboard configuration).
- A photo stays on screen. Press `q`, `Esc` or `Enter` to exit; `Ctrl+C` also
  works. Photos are redrawn when the terminal is resized.
- If output is redirected to a file or pipe (not a terminal), a photo is printed
  once and the program exits.
- The cursor is hidden during playback. On exit, the cursor, terminal color and
  input mode are restored.

### Tetris

Run the game with:

```bash
./play.py тетрис
```

The Latin alias `./play.py tetris` works too (case does not matter). No media
file or `ffmpeg` is needed — only Python and a terminal with 24-bit ANSI color
support.

| Key | Action |
| --- | --- |
| `←` / `→` or `A` / `D` | move left / right |
| `↑` or `W` | rotate clockwise |
| `Z` | rotate counterclockwise |
| `↓` or `S` | soft drop |
| `Space` | hard drop |
| `P` | pause / resume |
| `R` | restart |
| `Q` or `Ctrl+C` | quit |

The Russian keyboard layout works as well: `Ф`/`В` move, `Ц` rotates clockwise,
`Я` rotates counterclockwise, `Ы` soft-drops, `З` pauses, `К` restarts and `Й`
quits. Arrow keys work in both layouts.

The game shows the next piece, score, cleared lines and level, and redraws when
the terminal is resized. The minimum size is 30×13 characters; in narrow mode
13×14 is enough. If the window is smaller, the game displays a hint instead of
the board.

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
- `ffplay` plays only the video's audio track in parallel (`-nodisp -vn`). If
  `ffplay` is not available, playback continues without sound and a warning is
  printed. On exit, `Ctrl+C` or an error, all processes are terminated correctly.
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
- Terminal handling is platform-specific: POSIX systems (Linux and Termux) use
  `termios`/`tty`/`select`; Windows enables ANSI virtual-terminal mode through
  the Win32 API and reads keys with `msvcrt`. The alternate screen, hidden cursor
  and input mode are restored on every exit path.

### Tests

The tests do not require `ffmpeg`:

```bash
python3 -m unittest discover -v
```

CI runs the test suite on Ubuntu and Windows with Python 3.12 and smoke-tests
image and video playback on Windows.

### Platform notes

- **Windows:** Windows 10 or newer and a terminal with ANSI support are
  recommended; if the console does not support ANSI, the player exits with a
  clear error. Use Windows Terminal for the best experience.
- **Termux:** software decoding can be slow on mobile devices. Reduce the output
  size with `--width`, `--height` or `--scale` for smoother playback. Audio
  depends on the `ffplay` build and the device; use `--no-audio` if it does not
  work. `termux-wake-lock` can prevent the CPU from sleeping during playback.
- **Block characters:** the `blocks` charset needs a font with Unicode block
  elements. Windows Terminal and Termux fonts support them; if boxes appear
  instead of characters, use the default `ascii` charset.

### License

This project is distributed under the MIT License. See [LICENSE](LICENSE) for
details.

## Русский

### Возможности

- воспроизведение видео со звуком;
- просмотр статичных изображений;
- встроенный цветной тетрис со счётом, уровнями и предпросмотром следующей
  фигуры (`./play.py тетрис`);
- 24-битный ANSI TrueColor и два набора символов;
- сохранение пропорций с учётом того, что терминальная клетка примерно в два
  раза выше своей ширины;
- автоматическая перерисовка при изменении размера терминала;
- выбор размера вывода в символах: `--width`, `--height` и `--scale`;
- корректное восстановление курсора и настроек терминала при выходе,
  `Ctrl+C` и ошибках;
- поддержка Linux, Windows 10/11 и Termux на Android.

### Зависимости

- Linux, Windows 10/11 или Termux на Android;
- Python 3.8+;
- `ffmpeg` и `ffprobe`;
- `ffplay` — для звука (необязателен, входит в большинство сборок `ffmpeg`).

Внешние Python-пакеты не нужны: используется только стандартная библиотека.
Для встроенного тетриса нужен только Python — `ffmpeg` не требуется.

Для цветного режима терминал должен поддерживать 24-битный ANSI TrueColor. В
Windows используйте Windows Terminal или другой терминал с поддержкой ANSI.
Плеер сам включает режим ANSI в консоли Windows, но для этого нужен Windows 10
или новее.

#### Linux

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

#### Windows

Установите Python и ffmpeg из PowerShell:

```powershell
winget install Python.Python.3.12
winget install Gyan.FFmpeg
```

Можно также установить Python с [python.org](https://www.python.org/) (включите
«Add python.exe to PATH» при установке) и полную сборку ffmpeg с
[ffmpeg.org](https://ffmpeg.org/download.html), добавив её папку `bin` в `PATH`.

Откройте новый терминал и проверьте, что инструменты доступны:

```powershell
python --version
ffmpeg -version
```

Если Python установлен как `py`, используйте `py play.py ...` вместо
`python play.py ...`. Полная сборка ffmpeg содержит `ffplay`; без него видео
будет воспроизводиться без звука.

#### Termux (Android)

```bash
pkg update
pkg install python ffmpeg
termux-setup-storage
```

`termux-setup-storage` выдаёт доступ к общему хранилищу; после этого файлы
доступны через `~/storage/shared/...`. Устанавливайте Termux из F-Droid или с
GitHub, а не из Google Play — версия из Play Store больше не поддерживается.

В сборке ffmpeg для Termux может не быть `ffplay`; в этом случае плеер выведет
предупреждение и продолжит воспроизведение без звука. Чтобы явно отключить
звуковую дорожку, используйте `--no-audio`.

### Установка

Склонируйте репозиторий или скачайте архив, затем перейдите в папку проекта:

```bash
git clone https://github.com/sailor876/ascii-player.git
cd ascii-player
chmod +x play.py
```

В Windows `chmod` не нужен: просто откройте PowerShell или Windows Terminal в
папке проекта.

### Запуск

Linux и Termux:

```bash
./play.py "/путь/к/видео.mp4"
./play.py "/путь/к/фото.jpg"
./play.py тетрис
```

Windows:

```powershell
python play.py "C:\Users\you\Videos\video.mp4"
python play.py "C:\Users\you\Pictures\photo.jpg"
python play.py тетрис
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

В Windows замените `./play.py` на `python play.py`.

### Управление

- Видео останавливается по `Ctrl+C`.
- В Windows `Ctrl+C` работает в Windows Terminal и PowerShell так же, как в
  терминале Linux. Закрытие окна терминала также корректно останавливает
  воспроизведение.
- В Termux отправьте `Ctrl+C` кнопкой в дополнительном ряду над клавиатурой или
  сочетанием `Volume Down + C` (зависит от настроек клавиатуры).
- Фото остаётся на экране. Для выхода нажмите `q`, `Esc` или `Enter`;
  `Ctrl+C` тоже работает. При изменении размера окна фото перерисовывается.
- Если вывод перенаправлен в файл или pipe (не терминал), фото печатается
  один раз, после чего программа завершается.
- Во время просмотра курсор скрыт, после выхода курсор, цвет терминала и режим
  ввода восстанавливаются.

### Тетрис

Запуск игры:

```bash
./play.py тетрис
```

Латинский вариант `./play.py tetris` тоже работает, регистр не важен. Медиафайл
и `ffmpeg` не нужны — достаточно Python и терминала с поддержкой 24-битного
ANSI-цвета.

| Клавиши | Действие |
| --- | --- |
| `←` / `→` или `A` / `D` | влево / вправо |
| `↑` или `W` | поворот по часовой стрелке |
| `Z` | поворот против часовой стрелки |
| `↓` или `S` | ускорить падение |
| `Space` | мгновенно опустить |
| `P` | пауза / продолжить |
| `R` | начать заново |
| `Q` или `Ctrl+C` | выход |

Русская раскладка поддерживается: `Ф`/`В` — движение, `Ц` — поворот по часовой
стрелке, `Я` — против часовой, `Ы` — ускорить падение, `З` — пауза, `К` — заново,
`Й` — выход. Стрелки работают в обеих раскладках.

Игра показывает следующую фигуру, счёт, число линий и уровень; при изменении
размера терминала поле перерисовывается. Минимальный размер — 30×13 символов,
в узком режиме достаточно 13×14. Если окно меньше, вместо поля выводится
подсказка.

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
  Если `ffplay` недоступен, воспроизведение продолжается без звука, а в stderr
  выводится предупреждение. При выходе, `Ctrl+C` или ошибке все процессы
  корректно завершаются.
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
- Работа с терминалом зависит от платформы: в POSIX-системах (Linux и Termux)
  используются `termios`/`tty`/`select`; в Windows ANSI-режим включается через
  Win32 API, а клавиши читаются через `msvcrt`. Alternate screen, скрытый
  курсор и режим ввода восстанавливаются при любом способе выхода.

### Тесты

Тесты не требуют `ffmpeg`:

```bash
python3 -m unittest discover -v
```

CI запускает тесты на Ubuntu и Windows с Python 3.12 и проверяет
воспроизведение фото и видео в Windows.

### Особенности платформ

- **Windows:** рекомендуются Windows 10 или новее и терминал с поддержкой ANSI.
  Если консоль не поддерживает ANSI, плеер завершится с понятной ошибкой. Для
  лучшего результата используйте Windows Terminal.
- **Termux:** программное декодирование на мобильных устройствах может быть
  медленным. Уменьшите размер вывода через `--width`, `--height` или `--scale`
  для более плавного воспроизведения. Звук зависит от сборки `ffplay` и
  устройства; если он не работает, используйте `--no-audio`.
  `termux-wake-lock` не даст процессору заснуть во время просмотра.
- **Блочные символы:** набор `blocks` требует шрифта с символами Unicode
  «Block Elements». Шрифты Windows Terminal и Termux их поддерживают; если
  вместо символов видны квадраты, используйте набор `ascii` по умолчанию.

### Лицензия

Проект распространяется по лицензии MIT. Подробности — в файле
[LICENSE](LICENSE).
