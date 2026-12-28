import { useEffect, useRef } from "react";

// Falling snow on a canvas. Decoration only.
// Three depths: far flakes are small, faint and slow; near ones are big, soft
// and fast. A shared wind gusts, and each flake flutters on its own.
const LAYERS = [
  // share of flakes, radius (px), fall speed (px/s), opacity
  { share: 0.6, radius: [0.8, 1.8], speed: [18, 30], alpha: 0.7 },
  { share: 0.32, radius: [1.8, 3], speed: [32, 50], alpha: 0.9 },
  { share: 0.08, radius: [3.5, 6], speed: [55, 80], alpha: 0.65 },
];

const between = (low, high) => low + Math.random() * (high - low);

// A soft round flake, drawn once and reused. The soft warm shade around it
// keeps it visible on cream paper.
function makeSprite() {
  const sprite = document.createElement("canvas");
  sprite.width = sprite.height = 64;
  const ctx = sprite.getContext("2d");
  const glow = ctx.createRadialGradient(32, 32, 0, 32, 32, 32);
  glow.addColorStop(0, "rgba(255,255,255,1)");
  glow.addColorStop(0.3, "rgba(252,251,250,0.95)");
  glow.addColorStop(0.6, "rgba(196,184,174,0.4)");
  glow.addColorStop(1, "rgba(196,184,174,0)");
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, 64, 64);
  return sprite;
}

function makeFlakes(width, height) {
  const total = Math.min(320, Math.round((width * height) / 5000));
  return LAYERS.flatMap((layer) =>
    Array.from({ length: Math.round(total * layer.share) }, () => ({
      x: between(0, width),
      y: between(0, height),
      radius: between(...layer.radius),
      speed: between(...layer.speed),
      alpha: layer.alpha * between(0.7, 1),
      phase: between(0, Math.PI * 2),
      flutter: between(0.6, 1.8), // how quickly it rocks
      drift: between(6, 22), // how far it rocks, px/s
    })),
  );
}

export default function Snow() {
  const ref = useRef(null);

  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const canvas = ref.current;
    const ctx = canvas.getContext("2d");
    const sprite = makeSprite();
    let width, height, flakes, frame;
    let last = performance.now();

    const resize = new ResizeObserver(() => {
      const ratio = window.devicePixelRatio || 1;
      width = canvas.clientWidth;
      height = canvas.clientHeight;
      canvas.width = width * ratio;
      canvas.height = height * ratio;
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      flakes = makeFlakes(width, height);
    });
    resize.observe(canvas);

    function draw(now) {
      // Capped, so returning to the tab does not make the snow jump.
      const dt = Math.min((now - last) / 1000, 0.05);
      const t = now / 1000;
      last = now;
      // Two slow waves of different length, so gusts do not visibly repeat.
      const wind = 14 * Math.sin(t * 0.13) + 9 * Math.sin(t * 0.41 + 2);
      ctx.clearRect(0, 0, width, height);
      for (const f of flakes ?? []) {
        const depth = f.speed / 50;
        const rock = Math.sin(t * f.flutter + f.phase);
        f.x += (wind * depth + rock * f.drift) * dt;
        f.y += f.speed * (1 + 0.15 * Math.cos(t * f.flutter + f.phase)) * dt;
        if (f.y > height + f.radius * 2) {
          f.y = -f.radius * 2;
          f.x = between(0, width);
        }
        f.x = (f.x + width) % width;
        const size = f.radius * 3;
        ctx.globalAlpha = f.alpha;
        ctx.drawImage(sprite, f.x - size / 2, f.y - size / 2, size, size);
      }
      frame = requestAnimationFrame(draw);
    }
    frame = requestAnimationFrame(draw);

    return () => {
      cancelAnimationFrame(frame);
      resize.disconnect();
    };
  }, []);

  return <canvas ref={ref} className="snow" aria-hidden="true" />;
}
