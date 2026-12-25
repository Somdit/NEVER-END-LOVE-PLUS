# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""Music while the mod is made."""
import ctypes
import json
import os
import threading
import wave

import numpy as np

LEVEL = 0.32
FADE = 1.2
BLOCK, BLOCKS = 0.12, 4
WAVE_MAPPER, DONE = 0xFFFFFFFF, 1


class _Format(ctypes.Structure):
    _fields_ = [("tag", ctypes.c_uint16), ("channels", ctypes.c_uint16), ("rate", ctypes.c_uint32), ("bytes", ctypes.c_uint32),
                ("align", ctypes.c_uint16), ("bits", ctypes.c_uint16), ("extra", ctypes.c_uint16)]


class _Header(ctypes.Structure):
    _fields_ = [("data", ctypes.c_void_p), ("size", ctypes.c_uint32), ("recorded", ctypes.c_uint32), ("user", ctypes.c_size_t),
                ("flags", ctypes.c_uint32), ("loops", ctypes.c_uint32), ("next", ctypes.c_void_p), ("reserved", ctypes.c_size_t)]


def load(folder, name):
    """(rate, samples x channels as int16, loop start, loop end), or None."""
    try:
        with wave.open(os.path.join(folder, name + ".wav"), "rb") as f:
            pcm = np.frombuffer(f.readframes(f.getnframes()), np.int16).reshape(-1, f.getnchannels())
            rate = f.getframerate()
        with open(os.path.join(folder, name + ".json"), encoding="utf-8") as f:
            loop = json.load(f)
    except (OSError, ValueError, EOFError, wave.Error):
        return None
    start, end = loop or (0, len(pcm))
    return (rate, pcm, start, min(end, len(pcm))) if len(pcm) > rate else None


def click(folder, name):
    """the button sound <name>.wav once, at the same time as the music."""
    path = os.path.join(folder, name + ".wav")
    if os.name == "nt" and os.path.isfile(path):
        import winsound
        try:
            winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        except RuntimeError:
            pass


class Player:
    """play(piece): that piece from now on (None: silence)."""

    def __init__(self):
        self.want, self.quiet = None, False
        self.wake = threading.Event()
        self.ended = False
        self.thread = None

    def play(self, piece):
        if piece is self.want:
            return
        self.want = piece
        self.wake.set()
        if piece and self.thread is None and os.name == "nt":
            self.thread = threading.Thread(target=self.run, daemon=True)
            self.thread.start()

    def close(self):
        self.ended = True
        self.wake.set()
        if self.thread:
            self.thread.join(1.5)

    def run(self):
        while not self.ended:
            piece = self.want
            if piece is None:
                self.wake.wait()
                self.wake.clear()
            elif not self.sound(piece):
                return

    def sound(self, piece):
        """the piece until another is wanted and it has faded out."""
        rate, pcm, start, end = piece
        mm, out = ctypes.WinDLL("winmm"), ctypes.c_void_p()
        channels = pcm.shape[1]
        form = _Format(1, channels, rate, rate * channels * 2, channels * 2, 16, 0)
        if mm.waveOutOpen(ctypes.byref(out), ctypes.c_uint32(WAVE_MAPPER), ctypes.byref(form), None, None, 0):
            return False
        n, size = int(rate * BLOCK), ctypes.sizeof(_Header)
        ring = [(np.zeros((n, channels), np.int16), _Header()) for _ in range(BLOCKS)]
        for data, head in ring:
            head.data, head.size, head.flags = data.ctypes.data, data.nbytes, 0
            mm.waveOutPrepareHeader(out, ctypes.byref(head), size)
            head.flags |= DONE
        at, gain, step, k = 0, 0.0, BLOCK / FADE, 0
        while True:
            data, head = ring[k]
            while not head.flags & DONE:
                threading.Event().wait(0.01)
            goal = LEVEL if self.want is piece and not self.quiet and not self.ended else 0.0
            if gain == goal == 0.0 and (self.want is not piece or self.ended):
                break
            after = min(goal, gain + step * LEVEL) if goal > gain else max(goal, gain - step * LEVEL)
            index = at + np.arange(n)
            index = np.where(index >= end, start + (index - start) % (end - start), index)
            at = int(index[-1]) + 1
            data[:] = pcm[index] * np.linspace(gain, after, n)[:, None]
            gain, k = after, (k + 1) % BLOCKS
            head.flags &= ~DONE
            mm.waveOutWrite(out, ctypes.byref(head), size)
        for _data, head in ring:
            while not head.flags & DONE:
                threading.Event().wait(0.01)
            mm.waveOutUnprepareHeader(out, ctypes.byref(head), size)
        mm.waveOutClose(out)
        return True
