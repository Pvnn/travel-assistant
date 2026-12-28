// A Himachal valley, drawn in flat shapes. Decoration only.
// Save artwork as ../assets/himachal-valley.webp and it replaces the drawing.
const artwork = Object.values(
  import.meta.glob("../assets/himachal-valley.webp", {
    eager: true,
    import: "default",
  }),
)[0];

// [x, ground y, height]
const BACK_TREES = [
  [20, 292, 74], [58, 300, 96], [98, 296, 66], [300, 300, 82], [334, 308, 104],
  [372, 312, 70], [660, 318, 78], [694, 310, 100], [1090, 300, 92],
  [1128, 306, 68], [1340, 288, 88], [1378, 296, 112], [1420, 290, 76],
];
const FRONT_TREES = [
  [34, 398, 150], [86, 408, 112], [1352, 398, 128], [1402, 404, 164],
];
const APPLE_TREES = [[214, 372], [268, 386], [1120, 382], [1180, 370], [1242, 386]];
// [x, y, width]
const HOUSES = [[150, 318, 62], [228, 336, 50], [1196, 312, 66], [1274, 332, 52]];

function Deodar({ x, y, h, fill }) {
  const w = h * 0.24;
  const tier = (top, bottom, half) =>
    `M${x} ${y - h * top}L${x + half} ${y - h * bottom}L${x - half} ${y - h * bottom}Z`;
  return (
    <path
      className="tree"
      style={{ fill, animationDelay: `-${x % 7}s` }}
      d={tier(1, 0.62, w * 0.6) + tier(0.8, 0.36, w * 0.82) + tier(0.58, 0.08, w)}
    />
  );
}

function House({ x, y, w }) {
  const h = w * 0.6;
  return (
    <g>
      {[0, 1, 2].map((i) => (
        <circle
          key={i}
          className="smoke"
          cx={x + w * 0.75}
          cy={y - h * 0.6}
          r="6"
          style={{ fill: "var(--snow)", animationDelay: `-${i * 1.6}s` }}
        />
      ))}
      <rect x={x} y={y} width={w} height={h} style={{ fill: "var(--wall)" }} />
      <path d={`M${x} ${y + h * 0.5}h${w}`} stroke="var(--wood)" strokeWidth="5" />
      <path
        d={`M${x - 10} ${y + 2}L${x + w / 2} ${y - h * 0.7}L${x + w + 10} ${y + 2}Z`}
        style={{ fill: "var(--slate)" }}
      />
      <path
        d={`M${x + 8} ${y + h - 4}v-${h * 0.3}h9v${h * 0.3}M${x + w - 18} ${y + 9}h10v9h-10z`}
        style={{ fill: "var(--wood)" }}
      />
    </g>
  );
}

// A tiered wooden temple in the style of Hadimba Devi, Manali.
function Temple() {
  return (
    <g>
      <path d="M520 300h96v52h-96z" style={{ fill: "var(--wood)" }} />
      <path d="M528 308h80M528 320h80" stroke="var(--brick)" strokeWidth="3" />
      <path d="M556 352v-30q12-14 24 0v30z" style={{ fill: "var(--shadow-brown)" }} />
      <path d="M496 304l30-24h84l30 24z" style={{ fill: "var(--slate)" }} />
      <path d="M544 280v-16h48v16z" style={{ fill: "var(--terracotta)" }} />
      <path d="M522 268l24-22h44l24 22z" style={{ fill: "var(--slate)" }} />
      <path d="M556 246v-12h24v12z" style={{ fill: "var(--terracotta)" }} />
      <path d="M538 236l30-44 30 44z" style={{ fill: "var(--slate)" }} />
      <path d="M568 194v-24" stroke="var(--gold)" strokeWidth="4" />
      <circle cx="568" cy="184" r="7" style={{ fill: "var(--gold)" }} />
      <circle cx="568" cy="171" r="4" style={{ fill: "var(--gold)" }} />
      <path d="M504 352h128v10H504z" style={{ fill: "var(--stone)" }} />
    </g>
  );
}

// The Kalka–Shimla narrow-gauge line: an arched stone viaduct and a toy train.
function Railway() {
  const arches = [0, 1, 2, 3, 4];
  return (
    <g>
      <path d="M768 318h292v66H768z" style={{ fill: "var(--brick)" }} />
      {arches.map((i) => (
        <path
          key={i}
          d={`M${780 + i * 56} 384v-32a22 22 0 0 1 44 0v32z`}
          style={{ fill: "var(--ridge)" }}
        />
      ))}
      <path d="M760 318h308" stroke="var(--slate)" strokeWidth="5" />
      <clipPath id="bridge">
        <rect x="760" y="270" width="308" height="50" />
      </clipPath>
      <g clipPath="url(#bridge)">
      <g className="train">
      {[0, 1, 2].map((i) => (
        <g key={i} transform={`translate(${822 + i * 62} 288)`}>
          <rect width="56" height="24" rx="4" style={{ fill: "var(--terracotta)" }} />
          <path d="M6 6h11v9H6zM23 6h11v9H23zM40 6h10v9H40z" style={{ fill: "var(--paper)" }} />
          <circle cx="12" cy="26" r="4" style={{ fill: "var(--shadow-brown)" }} />
          <circle cx="44" cy="26" r="4" style={{ fill: "var(--shadow-brown)" }} />
        </g>
      ))}
      <path d="M1008 288h26q14 4 14 24h-40z" style={{ fill: "var(--shadow-brown)" }} />
      </g>
      </g>
    </g>
  );
}

export default function Valley() {
  if (artwork) {
    return (
      <div className="valley" aria-hidden="true">
        <img src={artwork} alt="" />
      </div>
    );
  }

  return (
    <div className="valley" aria-hidden="true">
      <svg viewBox="0 0 1440 420" preserveAspectRatio="xMidYMax slice">
        {/* Snow peaks, stretched upwards to sit behind the trip box */}
        <g transform="matrix(1 0 0 1.9 0 -243)">
        <path
          d="M0 270L150 140l80 66 150-142 130 130 90-70 150 138 120-150 90 80 70-44 140 126 120-96 150 122v120H0z"
          style={{ fill: "var(--peak)" }}
        />
        <path
          d="M380 64l62 62-30-8-20 22-24-20-34 14zM870 112l52 46-28-6-14 18-20-22-28 12zM150 140l44 36-24-4-16 16-14-18-22 8zM1280 178l46 36-30-6-14 14-20-14-18 6z"
          style={{ fill: "var(--snow)" }}
        />
        </g>
        {/* Forest ridges */}
        <path
          d="M0 276q180-60 360 8t380-4 360-10 340-22v172H0z"
          style={{ fill: "var(--ridge)" }}
        />
        {BACK_TREES.map(([x, y, h]) => (
          <Deodar key={x} x={x} y={y} h={h} fill="var(--pine)" />
        ))}
        {/* Village slope */}
        <path
          d="M0 330q200-50 420 14t420 26 340-30 260-6v86H0z"
          style={{ fill: "var(--slope)" }}
        />
        {HOUSES.map(([x, y, w]) => (
          <House key={x} x={x} y={y} w={w} />
        ))}
        <Temple />
        <Railway />
        {APPLE_TREES.map(([x, y]) => (
          <g key={x}>
            <path d={`M${x} ${y}v22`} stroke="var(--trunk)" strokeWidth="5" />
            <circle cx={x} cy={y - 8} r="22" style={{ fill: "var(--olive)" }} />
            <path
              d={`M${x - 10} ${y - 12}h.1M${x + 8} ${y - 16}h.1M${x + 4} ${y}h.1`}
              stroke="var(--apple)"
              strokeWidth="8"
              strokeLinecap="round"
            />
          </g>
        ))}
        {/* River and near bank */}
        <path
          d="M0 400q240-34 480 0t480-6 480-8v34H0z"
          style={{ fill: "var(--river)" }}
        />
        <path
          d="M110 402q60-8 120 0M520 408q80-10 160 0M960 400q70-8 140 0"
          stroke="var(--paper)"
          strokeWidth="3"
          fill="none"
        />
        <path d="M0 414q360-22 720 2t720-8v12H0z" style={{ fill: "var(--wood)" }} />
        {FRONT_TREES.map(([x, y, h]) => (
          <Deodar key={x} x={x} y={y} h={h} fill="var(--pine-dark)" />
        ))}
      </svg>
    </div>
  );
}
