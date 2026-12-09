// Print the disc as a grid of characters taken from RRL's own commands, so both views share
// one geometry and the picture is made of the product's text.
const canvas = document.querySelector("#disc");
const ctx = canvas.getContext("2d");
const tau = Math.PI * 2;
const text = "uv run rrl inspect 1   uv run rrl extract 1 --only textures   uv run rrl upscale 1   uv run rrl pack build 1   ";
const calm = matchMedia("(prefers-reduced-motion: reduce)");
let view = "surface";
let reveal = calm.matches ? 1 : 0;

function palette() {
  const style = getComputedStyle(document.documentElement);
  return Array.from({ length: 8 }, (_, i) => style.getPropertyValue(`--glyph-${i}`).trim());
}

// Brightness 0..1 at a point on the disc (u, v in disc radii), or -1 off the disc.
function surface(u, v) {
  const radius = Math.hypot(u, v);
  if (radius > 1 || radius < 0.118) return -1;
  const angle = Math.atan2(v, u);
  const sheen = 0.5 + 0.5 * Math.cos(2 * angle - 0.55 + radius * 0.15);
  const spectral = Math.pow(0.5 + 0.5 * Math.cos(2 * angle + 1.36), 7);
  let light = 0.22 + 0.62 * Math.pow(sheen, 0.62) + 0.25 * spectral + 0.05 * Math.sin(radius * 140);
  if (radius > 0.97) light = 0.95;
  if (radius > 0.248 && radius < 0.3) light *= 0.35;
  if (radius < 0.248) light = 0.3 + 0.3 * sheen;
  return Math.min(1, Math.max(0, light));
}

function mesh(u, v) {
  const radius = Math.hypot(u, v);
  if (radius > 1.01 || radius < 0.118) return -1;
  if (radius > 0.97) return 1;
  const ring = Math.abs((radius * 28) % 1 - 0.5) > 0.38;
  const spoke = Math.abs(((Math.atan2(v, u) / tau) * 48) % 1 - 0.5) > 0.42;
  if (ring) return Math.round(radius * 28) % 3 === 0 ? 0.85 : 0.5;
  return spoke ? 0.35 : 0;
}

function renderDisc() {
  if (!ctx) return;
  const rect = canvas.getBoundingClientRect();
  const ratio = Math.min(window.devicePixelRatio || 1, 2);
  canvas.width = Math.round(rect.width * ratio);
  canvas.height = Math.round(rect.height * ratio);
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  const colours = palette();
  const cell = Math.max(4, rect.width / 120);
  const tall = cell * 1.85;
  const cols = Math.floor(rect.width / cell);
  const rows = Math.floor(rect.height / tall);
  const shown = Math.ceil(rows * reveal);
  const disc = Math.min(rect.width * 0.5, rect.height * 0.62);
  const tilt = -0.55, cos = Math.cos(tilt), sin = Math.sin(tilt);
  ctx.textBaseline = "middle";
  ctx.textAlign = "center";
  let n = 0;
  for (let row = 0; row < shown; row++) {
    for (let col = 0; col < cols; col++) {
      const x = (col + 0.5) * cell - rect.width / 2;
      const y = (row + 0.5) * tall - rect.height / 2;
      // undo the tilt and the foreshortening the old drawing used
      const u = (x * cos + y * sin) / disc;
      const v = (-x * sin + y * cos) / (disc * 0.76);
      const light = view === "surface" ? surface(u, v) : mesh(u, v);
      // lift the mid-tones so the disc reads as a solid object, not a scatter of dots
      const level = light < 0 ? 0 : Math.max(1, Math.round(Math.pow(light, 0.55) * 8));
      if (level === 0) continue;
      const size = level <= 3 ? tall * 0.62 * 0.62 : tall * 0.62;
      ctx.font = `500 ${size}px "Martian Mono", ui-monospace, monospace`;
      // a space in the commands leaves its cell dark, so the words stay readable
      const char = text[n++ % text.length];
      if (char === " ") continue;
      ctx.fillStyle = colours[level - 1];
      ctx.fillText(char, (col + 0.5) * cell, (row + 0.5) * tall);
    }
  }
}

// Resolve the print row by row once, over about 1.2 s; reduced motion shows it whole.
function grow(start) {
  return now => {
    reveal = Math.min(1, (now - start) / 1200);
    renderDisc();
    if (reveal < 1) requestAnimationFrame(grow(start));
  };
}
if (reveal < 1) requestAnimationFrame(now => grow(now)(now));
document.fonts && document.fonts.ready.then(renderDisc);

document.querySelectorAll("[data-mode]").forEach(button => {
  button.addEventListener("click", () => {
    view = button.dataset.mode;
    document.querySelectorAll("[data-mode]").forEach(option =>
      option.setAttribute("aria-pressed", String(option === button)));
    canvas.setAttribute("aria-label", view === "surface" ?
      "The disc printed in characters, shaded like its reflective surface" : "The disc's rings and spokes printed in characters");
    renderDisc();
  });
});
new ResizeObserver(renderDisc).observe(canvas);

const stages = [
  ["Identify your source", "Start with a disc image you dumped yourself. RRL hashes it, reads its layout, maps and tags, and never writes to it.", "uv run rrl inspect 1"],
  ["Export editable assets", "Pick a map and get its textures out as PNGs. Models, level geometry and the animations RRL understands come out as glTF files you can open in Blender.", "uv run rrl extract 1 --only ascension textures models levels animations --export ../rrl-exports"],
  ["Upscale the textures", "Run Real-ESRGAN over the PNGs on your own machine. Alpha is kept, and every result remembers which model and scale made it. Textures the game uses as data, such as HUD meters, are left alone.", "uv run rrl upscale 1 --export ../rrl-exports --out ../rrl-upscaled"],
  ["Build a texture pack", "Bundle the upscaled textures into a pack that a patched xemu loads while you play the original disc. For native-size edits, RRL can instead write a separate, re-signed disc copy.", "uv run rrl pack build 1 ../rrl-upscaled ../rrl-pack"]
];
const panel = document.querySelector("#stage");
document.querySelectorAll("[data-step]").forEach(button => {
  button.setAttribute("aria-controls", "stage");
  button.addEventListener("click", () => {
    const [title, description, command] = stages[Number(button.dataset.step)];
    panel.querySelector("h3").textContent = title;
    panel.querySelector("p").textContent = description;
    panel.querySelector("code").textContent = command;
    document.querySelectorAll("[data-step]").forEach(option =>
      option.setAttribute("aria-pressed", String(option === button)));
  });
});

document.querySelector("#copy").addEventListener("click", async () => {
  const commands = document.querySelector("#commands");
  const status = document.querySelector("#copy-status");
  try {
    await navigator.clipboard.writeText(commands.textContent);
    status.textContent = "Commands copied.";
  } catch {
    const selection = window.getSelection();
    const range = document.createRange();
    range.selectNodeContents(commands);
    selection.removeAllRanges();
    selection.addRange(range);
    status.textContent = "Commands selected. Use your browser’s Copy command.";
  }
});
