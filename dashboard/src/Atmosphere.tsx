// Each band interpolates two cubic splines. Keep the SVG stable across route and map updates.
function band(lines: number, outer: number[], inner: number[]) {
  return Array.from({ length: lines }, (_, i) => {
    const t = i / (lines - 1)
    const [x, y, ...points] = outer.map((n, j) => Math.round(n + (inner[j] - n) * t))
    return 'M' + x + ' ' + y + 'C' + points.join(' ')
  }).join(' ')
}

const crest = band(
  29,
  [
    -60, 35,
    83, 104, 145, -54, 282, -40,
    364, -32, 423, 12, 529, -65,
    625, -135, 646, -62, 754, -137,
    912, -247, 898, -85, 1055, -128,
    1175, -149, 1222, -241, 1356, -161,
    1450, -105, 1478, -135, 1540, -162,
  ],
  [
    -60, 374,
    88, 351, 171, 237, 286, 248,
    396, 259, 461, 300, 566, 204,
    657, 121, 800, 229, 884, 121,
    967, 14, 1029, 262, 1174, 201,
    1262, 164, 1292, 92, 1381, 126,
    1457, 155, 1496, 158, 1540, 91,
  ],
)
const east = band(
  28,
  [
    1550, 185,
    1400, 283, 1295, 127, 1200, 288,
    1115, 432, 898, 350, 865, 517,
    841, 639, 1065, 670, 1029, 827,
    1018, 875, 959, 925, 948, 980,
  ],
  [
    1550, 511,
    1495, 590, 1451, 476, 1393, 561,
    1335, 646, 1187, 523, 1210, 614,
    1234, 709, 1415, 690, 1384, 847,
    1367, 933, 1280, 947, 1260, 980,
  ],
)
const foothills = band(
  34,
  [
    -65, 435,
    53, 384, 161, 500, 285, 395,
    442, 262, 591, 440, 612, 563,
    631, 675, 896, 704, 824, 926,
  ],
  [
    -65, 927,
    5, 861, 98, 902, 148, 828,
    185, 773, 231, 795, 270, 825,
    383, 856, 400, 906, 390, 1005,
  ],
)

export const atmosphere = (
  <svg className="atmosphere" viewBox="0 0 1440 836" preserveAspectRatio="xMidYMid slice"
    aria-hidden="true" focusable="false" fill="none" strokeWidth=".95">
    <defs>
      <linearGradient id="air-contour" gradientUnits="userSpaceOnUse" x1="0" x2="1440" y1="0" y2="0">
        <stop stopColor="currentColor" stopOpacity="1" />
        <stop offset=".2" stopColor="currentColor" stopOpacity=".56" />
        <stop offset=".34" stopColor="currentColor" stopOpacity=".5" />
        <stop offset=".5" stopColor="currentColor" />
        <stop offset=".72" stopColor="currentColor" stopOpacity=".8" />
        <stop offset="1" stopColor="currentColor" />
      </linearGradient>
    </defs>
    <g stroke="url(#air-contour)" opacity="var(--contour-opacity)">
      <path d={crest} vectorEffect="non-scaling-stroke" />
      <path d={east} vectorEffect="non-scaling-stroke" />
      <path d={foothills} vectorEffect="non-scaling-stroke" />
    </g>
  </svg>
)
