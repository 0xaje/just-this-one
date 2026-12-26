"""Makes the narration with Kokoro, a free voice that runs on this computer.

Writes one sound file for the whole video, and the start and end time of every line.
"""
import json, re, sys
from pathlib import Path
import numpy as np
import soundfile as sf
from kokoro_onnx import Kokoro

HERE = Path(__file__).parent
OUT = HERE / "build"
SAY = {"“": "", "”": "", "Tolu": "Tohloo"}
LEAD = 1.2

def main(models):
    OUT.mkdir(exist_ok=True)
    voice = Kokoro(str(Path(models) / "kokoro-v1.0.onnx"), str(Path(models) / "voices-v1.0.bin"))
    parts, times, now = [np.zeros(int(LEAD * 24000), np.float32)], [], LEAD
    for scene, text, pause in json.loads((HERE / "script.json").read_text(encoding="utf-8")):
        spoken = re.sub("|".join(map(re.escape, SAY)), lambda m: SAY[m[0]], text)
        sound, rate = voice.create(spoken, voice="af_heart", speed=0.95, lang="en-us")
        loud = np.flatnonzero(np.abs(sound) > 0.01)
        sound = sound[max(loud[0] - 600, 0): loud[-1] + 1800]
        length = len(sound) / rate
        times.append({"scene": scene, "text": text, "start": round(now, 3), "end": round(now + length, 3)})
        parts += [sound, np.zeros(int(pause * rate), np.float32)]
        now += length + pause
        print(f"{times[-1]['start']:6.2f} {length:5.2f}s {scene:8} {text}")
    all_sound = np.concatenate(parts)
    sf.write(OUT / "voice.wav", all_sound, 24000)
    (OUT / "times.json").write_text(json.dumps({"total": round(len(all_sound) / 24000, 3), "lines": times}, indent=1, ensure_ascii=False), encoding="utf-8")
    print("total", round(len(all_sound) / 24000, 1))

main(sys.argv[1])
