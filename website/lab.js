// Draw the study from geometry so both views share the same disc and camera.
const canvas = document.querySelector("#disc");
const ctx = canvas.getContext("2d");
const tau = Math.PI * 2;
let view = "surface";

function surfaceTexture() {
  const size = 920;
  const plate = document.createElement("canvas");
  plate.width = plate.height = size;
  const paint = plate.getContext("2d");
  const pixels = paint.createImageData(size, size);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const u = (2 * x + 1) / size - 1;
      const v = (2 * y + 1) / size - 1;
      const radius = Math.hypot(u, v);
      if (radius > 1 || radius < 0.118) continue;
      const angle = Math.atan2(v, u);
      const reflection = Math.cos(2 * angle - 0.55 + radius * 0.15);
      const sheen = 0.5 + 0.5 * reflection;
      let metal = 54 + 170 * Math.pow(sheen, 0.62);
      metal += 16 * Math.sin(angle * 4 + 1.3) + 12 * Math.sin(angle * 10 + radius * 0.9);
      const spectral = Math.pow(0.5 + 0.5 * Math.cos(2 * angle + 1.36), 7);
      const phase = angle * 12.8 + radius * 2.4;
      const groove = 4 * Math.sin(radius * 950) + 2 * Math.sin(radius * 348);
      const grain = 3 * Math.sin(x * 29 + y * 57) * Math.cos(x * 13 - y * 23);
      let rgb = [metal + 4, metal + 6, metal + 1].map((value, i) =>
        value + spectral * 65 * Math.cos(phase - i * 2.09) + groove + grain);
      if (radius > 0.985) rgb = rgb.map(v => 43 + v * 0.78);
      if (radius > 0.248 && radius < 0.3) rgb = rgb.map(v => v * 0.6 + 13);
      if (radius < 0.248) {
        const hub = 64 + sheen * 66 + 23 * Math.sin(radius * 215);
        rgb = [hub, hub + 5, hub + 2];
      }
      const offset = 4 * (y * size + x);
      pixels.data.set([...rgb, 255], offset);
    }
  }
  paint.putImageData(pixels, 0, 0);
  return plate;
}
const texture = ctx && surfaceTexture();

function ring(radius, colour, width) {
  ctx.beginPath();
  ctx.arc(0, 0, radius, 0, tau);
  ctx.strokeStyle = colour;
  ctx.lineWidth = width;
  ctx.stroke();
}

function lettering(label, radius, start) {
  ctx.font = 'bold 8px Menlo, monospace';
  ctx.fillStyle = 'rgba(22, 29, 23, .78)';
  for (const char of label) {
    ctx.save();
    ctx.rotate(start);
    ctx.translate(0, -radius);
    ctx.fillText(char, 0, 0);
    ctx.restore();
    start += 0.047;
  }
}

function renderDisc() {
  if (!ctx) return;
  const rect = canvas.getBoundingClientRect();
  const ratio = Math.min(window.devicePixelRatio || 1, 2);
  canvas.width = Math.round(rect.width * ratio);
  canvas.height = Math.round(rect.height * ratio);
  const scale = Math.min(rect.width / 510, rect.height / 422);
  ctx.setTransform(ratio * scale, 0, 0, ratio * scale, canvas.width * 0.51, canvas.height * 0.515);
  ctx.rotate(-0.55);
  ctx.scale(1, 0.76);
  if (view === "surface") {
    ctx.save();
    ctx.shadowColor = "#0009";
    ctx.shadowBlur = 22 * scale;
    ctx.shadowOffsetY = 19 * scale;
    ring(142, "#222820", 105);
    ctx.restore();
    ctx.save();
    ctx.translate(-1.7, 3);
    ring(195, "#828a7e", 4);
    ctx.restore();
    ctx.drawImage(texture, -197, -197, 394, 394);
    ring(196, "#e7e9d4aa", 0.8);
    ring(190, "#333d344d", 1.1);
    ring(59, "#f6f5e188", 1.3);
    ring(48, "#323c35", 1.8);
    ring(24, "#e9ecda", 1.4);
    lettering("RENEGADE REMASTER LAB   /   OPTICAL MEDIA STUDY", 181, -1.38);
    ctx.save();
    ctx.translate(-15, 115);
    ctx.rotate(0.24);
    ctx.fillStyle = "#20251fec";
    ctx.font = "italic 900 37px Arial, sans-serif";
    ctx.fillText("RRL", -33, 0);
    for (let x = -29; x < 33; x += 3) {
      ctx.fillRect(x, 8, 1 + ((x + 30) % 3) * 0.45, 7);
    }
    ctx.restore();
  } else {
    for (let r = 25; r < 198; r += 7) ring(r, r % 3 === 0 ? "#b0ef80" : "#638660", 0.85);
    for (let i = 0; i < 100; i++) {
      const angle = i * tau / 100;
      ctx.beginPath();
      ctx.moveTo(25 * Math.cos(angle), 25 * Math.sin(angle));
      ctx.lineTo(197 * Math.cos(angle), 197 * Math.sin(angle));
      ctx.strokeStyle = "#82a576";
      ctx.lineWidth = 0.65;
      ctx.stroke();
    }
    ring(197, "#d2faaa", 1.4);
  }
}
document.querySelectorAll("[data-mode]").forEach(button => {
  button.addEventListener("click", () => {
    view = button.dataset.mode;
    document.querySelectorAll("[data-mode]").forEach(option =>
      option.setAttribute("aria-pressed", String(option === button)));
    canvas.setAttribute("aria-label", view === "surface" ?
      "Illustrated optical disc with a reflective surface" : "Wireframe showing the disc geometry");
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
