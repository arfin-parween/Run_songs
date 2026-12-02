import math
import os
import random
import shutil
import subprocess
import sys
import time

if os.name == 'nt':
    os.system('')  # turns on ANSI colour codes in the Windows console
try:
    sys.stdout.reconfigure(encoding='utf-8')
except AttributeError:
    pass

ESC = '\033['
RESET = ESC + '0m'
BOLD = ESC + '1m'
DIM = ESC + '2m'
INVERT = ESC + '7m'
CLEAR_LINE = ESC + 'K'
UP = ESC + '1A'
HIDE_CURSOR = ESC + '?25l'
SHOW_CURSOR = ESC + '?25h'


def fg(code):
    return f'{ESC}38;5;{code}m'


# 256-colour gradients
FIRE = [196, 202, 208, 214, 220, 226]
SUNSET = [208, 209, 210, 211, 212, 213]
CANDY = [201, 207, 213, 219, 177, 141]
OCEAN = [39, 45, 51, 50, 49, 48]
GOLD = [214, 220, 226, 227, 228, 229]
RAINBOW = [196, 208, 226, 46, 51, 21, 93, 201]

# (start time in seconds, line, gradient, effect) -- timed to the 13 sec song clip
LYRICS = [
    (0.7,  "Tadban tadban...",                          FIRE,   ''),
    (3.4,  "Tadap-tadap ke maara! 💥",                   FIRE,   'flash'),
    (5.3,  "Le let ke maara, khade hoke maara,",        SUNSET, ''),
    (7.4,  "let ke maara, saare maara...",              CANDY,  ''),
    (9.0,  "mujhse Taraan Jaran maaraan taraan-karan,", OCEAN,  ''),
    (11.7, "billion-trillion dollars 💸",                GOLD,   'flash'),
]
END_TIME = 13.1

FPS = 30
INDENT = '   '
GLYPHS = '!<>-_\\/[]{}=+*^?#$%&@01'
BARS = ' ▁▂▃▄▅▆▇█'
EQ_WIDTH = 44


AUDIO_EXTS = ('.mp3', '.wav', '.m4a', '.wma', '.aac', '.ogg', '.flac')


def find_song():
    """Use the file given on the command line, else the first audio file next to this script."""
    if len(sys.argv) > 1:
        return os.path.abspath(sys.argv[1])
    folder = os.path.dirname(os.path.abspath(__file__))
    for name in sorted(os.listdir(folder)):
        if name.lower().endswith(AUDIO_EXTS):
            return os.path.join(folder, name)
    return None


class Player:
    """Plays an audio file in the background using only built-in tools."""

    def __init__(self, path):
        self.path = path
        self.proc = None
        self.mci = None
        if os.name == 'nt':
            import ctypes
            self.mci = ctypes.windll.winmm.mciSendStringW
            # load the file now so pressing play later starts instantly
            err = self.mci(f'open "{path}" type mpegvideo alias song', None, 0, None)
            if err:
                raise RuntimeError(f'Windows could not open {path} (MCI error {err})')
        else:
            for cmd in (['afplay'], ['ffplay', '-nodisp', '-autoexit', '-loglevel', 'quiet'],
                        ['mpg123', '-q'], ['paplay'], ['aplay', '-q']):
                if shutil.which(cmd[0]):
                    self.cmd = cmd + [path]
                    break
            else:
                raise RuntimeError('no audio player found (install ffmpeg or mpg123)')

    def play(self):
        if self.mci:
            self.mci('play song', None, 0, None)
        else:
            self.proc = subprocess.Popen(self.cmd, stdout=subprocess.DEVNULL,
                                         stderr=subprocess.DEVNULL)

    def stop(self):
        if self.mci:
            self.mci('close song', None, 0, None)
        elif self.proc and self.proc.poll() is None:
            self.proc.terminate()


def bounce(palette):
    """[a, b, c] -> [a, b, c, b] so a cycling gradient flows back smoothly."""
    return palette + palette[-2:0:-1]


def gradient(text, palette, shift=0.0, spread=0.35):
    pal = bounce(palette)
    out = []
    for i, ch in enumerate(text):
        if ch == ' ':
            out.append(ch)
        else:
            out.append(fg(pal[int(i * spread + shift) % len(pal)]) + BOLD + ch)
    return ''.join(out) + RESET


def scramble(text, revealed, palette):
    """Locked-in letters in colour, followed by a few flickering random glyphs."""
    tail = ''.join(' ' if ch == ' ' else random.choice(GLYPHS)
                   for ch in text[revealed:revealed + 4])
    return gradient(text[:revealed], palette) + DIM + fg(palette[-1]) + tail + RESET


def equalizer(t, energy):
    pal = bounce(RAINBOW)
    out = []
    for i in range(EQ_WIDTH):
        wave = (math.sin(t * 9 + i * 0.55)
                + math.sin(t * 5.3 - i * 0.9)
                + math.sin(t * 13.7 + i * 1.7)) / 3
        level = 0.2 + 0.4 * energy + 0.3 * wave * (0.5 + energy) + random.uniform(-0.08, 0.08)
        idx = max(1, min(len(BARS) - 1, int(level * (len(BARS) - 1))))
        out.append(fg(pal[(i // 3 + int(t * 6)) % len(pal)]) + BARS[idx])
    return INDENT + ''.join(out) + RESET


def lyric_frame(text, palette, effect, elapsed, window, now):
    reveal = min(len(text) * 0.05, window * 0.6)
    if elapsed < reveal:
        body = scramble(text, int(len(text) * elapsed / reveal), palette)
        marker = '▶ '
    else:
        since = elapsed - reveal
        if effect == 'flash' and since < 0.3 and int(since * 14) % 2 == 0:
            body = INVERT + BOLD + fg(palette[-1]) + text + RESET
        else:
            body = gradient(text, palette, shift=now * 8)  # shimmering colours
        marker = '♪ '
    return INDENT + fg(palette[0]) + BOLD + marker + RESET + body


def final_line(text, palette):
    return INDENT + fg(palette[0]) + BOLD + '♪ ' + RESET + gradient(text, palette)


def draw(lyric_row, eq_row):
    # lyric on this row, equalizer on the row below, cursor back up to the lyric row
    sys.stdout.write('\r' + lyric_row + CLEAR_LINE + '\n'
                     + eq_row + CLEAR_LINE + UP + '\r')
    sys.stdout.flush()


def commit(row):
    sys.stdout.write('\r' + row + CLEAR_LINE + '\n')


def banner():
    title = '♫   N O W   P L A Y I N G   ♫'
    width = len(title) + 8
    for row in ('╔' + '═' * width + '╗',
                '║' + title.center(width) + '║',
                '╚' + '═' * width + '╝'):
        print(INDENT + gradient(row, RAINBOW, spread=0.25))
    print()


def outro():
    print()
    line = '─' * (EQ_WIDTH)
    for i in range(1, len(line) + 1, 2):
        sys.stdout.write('\r' + INDENT + gradient(line[:i], RAINBOW, spread=0.2))
        sys.stdout.flush()
        time.sleep(0.012)
    print()
    print(INDENT + ' ' * (EQ_WIDTH // 2 - 5) + gradient('✦  fin  ✦', GOLD))
    print()


def play(player):
    if player:
        player.play()
    start = time.perf_counter()
    idx = -1
    while True:
        now = time.perf_counter() - start
        if now >= END_TIME:
            break

        # move on to the lyric that should be showing now
        while idx + 1 < len(LYRICS) and now >= LYRICS[idx + 1][0]:
            if idx >= 0:
                commit(final_line(LYRICS[idx][1], LYRICS[idx][2]))
            idx += 1

        if idx < 0:
            dots = int(now * 6) % 4
            row = INDENT + DIM + '• ' * dots + RESET
            energy = 0.2
        else:
            t0, text, palette, effect = LYRICS[idx]
            t1 = LYRICS[idx + 1][0] if idx + 1 < len(LYRICS) else END_TIME
            row = lyric_frame(text, palette, effect, now - t0, t1 - t0, now)
            energy = math.exp(-(now - t0) * 2.5) * (1.4 if effect == 'flash' else 1.0)

        draw(row, equalizer(now, energy))
        time.sleep(1 / FPS)

    commit(final_line(LYRICS[-1][1], LYRICS[-1][2]))
    sys.stdout.write(CLEAR_LINE)  # erase the leftover equalizer row


def main():
    player, note = None, ''
    song = find_song()
    if song is None:
        note = 'No audio file found next to code.py - playing lyrics only.'
    else:
        try:
            player = Player(song)
        except Exception as e:
            note = f'Could not play audio: {e} - playing lyrics only.'

    os.system('cls' if os.name == 'nt' else 'clear')
    sys.stdout.write(HIDE_CURSOR)
    try:
        print()
        if note:
            print(INDENT + DIM + note + RESET + '\n')
        banner()
        play(player)
        outro()
    except KeyboardInterrupt:
        print()
    finally:
        if player:
            player.stop()
        sys.stdout.write(RESET + SHOW_CURSOR)
        sys.stdout.flush()


if __name__ == "__main__":
    main()
