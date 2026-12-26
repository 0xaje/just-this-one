# The video

[Watch it](https://youtu.be/gs84UDOxbTI). It is drawn by code, from the saved runs and real Sentry pages.

| File | What it does |
| --- | --- |
| `script.json` | Every line the voice says, and the pause after it |
| `voice.py` | Makes the voice with Kokoro, and saves the time of each line |
| `scenes.html` | Draws each scene for a given moment |
| `render.js`, `make.sh` | Turn the scenes into frames, and join them with the voice |
| `check_claims.py` | Recounts the numbers the video says. It needs only Python |
| `shots/` | The Sentry pages used in the close-ups |

To check the numbers:

```bash
python video/check_claims.py
```

To draw the video again you need Node.js with `puppeteer-core`, a Chromium browser, `ffmpeg`, and the Python packages `kokoro-onnx`, `soundfile` and `numpy` with the two Kokoro model files. Set `PUPPETEER` to the `puppeteer-core` folder and `CHROME` to the browser, then:

```bash
python video/voice.py path/to/kokoro/files
sh video/make.sh
```
