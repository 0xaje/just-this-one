// Draws the video one frame at a time.
//   node render.js look 3 12.5 40      saves single pictures to build/look
//   node render.js part 0 4            saves part 1 of 4 as build/part0.mp4
// PUPPETEER is the folder of puppeteer-core, and CHROME is a headless browser. Both were already on this computer.
const fs = require("fs"), path = require("path"), { spawn } = require("child_process");
const puppeteer = require(process.env.PUPPETEER);
const here = __dirname, build = path.join(here, "build"), FPS = 30;
const read = file => fs.readFileSync(path.join(here, file), "utf8");
const lines = file => read(file).trim().split("\n").map(JSON.parse);

(async () => {
  const [mode, ...rest] = process.argv.slice(2);
  const times = JSON.parse(read("build/times.json"));
  const runs = lines("../results/video.jsonl");
  const live = {
    broken: runs.find(r => r.phase === "video-broken"),
    repaired: runs.find(r => r.phase === "video-repaired"),
    fifty: lines("../results/runs.jsonl").filter(r => r.phase === "before" && r.request <= 5)
      .sort((a, b) => a.design.localeCompare(b.design) || a.request - b.request || a.seed - b.seed).map(r => r.damage > 0),
  };
  const browser = await puppeteer.launch({ executablePath: process.env.CHROME, headless: "shell", args: ["--allow-file-access-from-files", "--force-color-profile=srgb"] });
  const page = await browser.newPage();
  await page.setViewport({ width: 1920, height: 1080 });
  await page.goto("file:///" + path.join(here, "scenes.html").replace(/\\/g, "/"));
  await page.evaluate((a, b) => prepare(a, b), times, live);
  await page.evaluate(async () => {   // load every picture first, so no frame is drawn without it
    const names = ["trace-input.png", "trace-output.png", "trace-fields.png", "live-trace.png", "release.png", "alarm.png"];
    window.keep = await Promise.all(names.map(async n => { const i = new Image(); i.src = "shots/" + n; await i.decode(); return i; }));
  });
  const frame = async (t, type) => {
    await page.evaluate(async () => Promise.all([...document.images].map(i => i.decode())));
    return page.screenshot(type === "png" ? { type } : { type: "jpeg", quality: 95 });
  };

  if (mode === "look") {
    fs.mkdirSync(path.join(build, "look"), { recursive: true });
    for (const t of rest.map(Number)) {
      await page.evaluate(x => { draw(x); }, t);
      fs.writeFileSync(path.join(build, "look", t.toFixed(1).padStart(5, "0") + ".png"), await frame(t, "png"));
    }
  } else {
    const [part, parts] = rest.map(Number), total = Math.round(times.total * FPS);
    const from = Math.round(total * part / parts), to = Math.round(total * (part + 1) / parts);
    const out = spawn("ffmpeg", ["-v", "error", "-y", "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", String(FPS), "-i", "-", "-c:v", "libx264", "-preset", "fast", "-threads", "2", "-crf", "17", "-pix_fmt", "yuv420p", path.join(build, `part${part}.mp4`)], { stdio: ["pipe", "inherit", "inherit"] });
    let before = null, picture = null, drawn = 0;
    for (let i = from; i < to; i++) {
      const now = await page.evaluate(x => draw(x), i / FPS);
      if (now !== before) { picture = await frame(i / FPS); before = now; drawn++; }
      if (!out.stdin.write(picture)) await new Promise(done => out.stdin.once("drain", done));
    }
    out.stdin.end();
    await new Promise(done => out.on("close", done));
    console.log(`part ${part}: frames ${from} to ${to}, ${drawn} drawn`);
  }
  await browser.close();
})().catch(error => { console.error(error); process.exit(1); });
