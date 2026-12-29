import { risk, type Survey, type MapData, pct } from './domain'

// A small, original panorama of the Expo Bridge, Hanbit Tower and the Gapcheon.
export function Skyline() {
  return (
    <svg className="skyline" aria-hidden="true" viewBox="0 0 220 117" fill="none">
      <defs>
        <linearGradient id="dawn" x2="0" y2="1">
          <stop stopColor="var(--horizon)" stopOpacity="0" />
          <stop offset="1" stopColor="var(--horizon)" stopOpacity=".65" />
        </linearGradient>
        <linearGradient id="water" x2=".4" y2="1">
          <stop stopColor="var(--river)" />
          <stop offset="1" stopColor="var(--river)" stopOpacity="0" />
        </linearGradient>
        <linearGradient id="arch">
          <stop stopColor="#7a9ff9" />
          <stop offset="1" stopColor="#4b75df" />
        </linearGradient>
      </defs>
      <rect width="220" height="117" fill="url(#dawn)" />
      <circle fill="#fff" cx="53" cy="47" r="20" />
      <g stroke="#81a9e6" strokeLinecap="round" strokeWidth="1.3">
        <path d="M90 25q4-2 7 2 1-5 6-5M78 18q3-1 5 2 2-4 5-3M185 39q3-1 5 2 2-4 5-3" />
      </g>
      <path
        d="M0 54Q12 51 29 60Q48 66 68 51Q86 39 110 57Q145 79 182 53Q208 36 220 39V100H0Z"
        fill="var(--ridge-far)"
      />
      <path d="M0 60Q20 47 61 70Q85 82 123 56Q141 44 174 64Q198 73 220 55V96H0Z" fill="var(--ridge-near)" />
      <path
        d="M0 81V58H12V75H18V69H24V76H45V62H51V73H69V60H75V72H86V66H93V53H99V69H105V63H116V78H144V65H161V50H170V67H186V59H192V71H207V50H220V94H0Z"
        fill="var(--skyline)"
      />
      <path d="M132 71L138 25H141L147 71" fill="#4b73cd" />
      <path d="M137 71L139 25H140L142 71" fill="#b8d8ff" />
      <path d="M139.5 7V31M137 16V29M142 16V29" stroke="#6084cf" strokeWidth="1.6" />
      <path d="M125 31Q139 19 154 31L149 37H130Z" fill="#597ed6" />
      <path d="M126 31H153M131 37H148" stroke="#d3e7ff" strokeWidth="2" />
      <path d="M128 50L133 44H146L151 50L146 55H133Z" fill="#4b76d1" />
      <path d="M128 50H151" stroke="#d3e7ff" strokeWidth="1.6" />
      <rect y="84" width="220" height="33" fill="url(#water)" />
      <g stroke="#6594ed" strokeWidth=".85">
        {Array.from({ length: 14 }, (_, i) => (
          <path key={i} d={`M${12 + i * 11} 83V${52 + (i - 6.5) ** 2 * 0.6}`} />
        ))}
      </g>
      <path d="M9 84Q66 13 142 84M26 84Q106 19 176 84" stroke="url(#arch)" strokeWidth="3.7" />
      <path d="M0 83H220M29 83V94M72 83V91M116 83V94M160 83V91" stroke="#4b77d1" strokeWidth="4" />
      <path
        d="M0 80H220M18 102H62M99 98H131M61 108H92M143 100H203M108 112H177"
        stroke="#edf8ff"
        strokeWidth="2"
        strokeLinecap="round"
      />
      <path
        d="M0 72Q5 67 11 76Q18 70 28 81L38 85L0 96ZM220 63Q209 56 204 69Q191 62 188 74Q173 70 164 81L133 88L220 104Z"
        fill="var(--skyline)"
      />
    </svg>
  )
}

export function Artwork({ index: i, s, map, n }: { index: number; s: Survey; map: MapData; n: number }) {
  if (i === 0)
    return (
      <svg className="waves" aria-hidden="true" viewBox="0 0 300 154" preserveAspectRatio="none">
        <g fill="none" stroke="currentColor">
          {Array.from({ length: 18 }, (_, j) => (
            <path
              key={j}
              opacity={0.36 - j * 0.009}
              strokeWidth=".9"
              d={`M-12 ${117 + j * 7} C78 ${187 + j * 6} 135 ${42 + j * 8} 205 ${86 + j * 5} S266 ${11 + j * 7} 344 ${36 + j * 7}`}
            />
          ))}
        </g>
      </svg>
    )
  if (i === 3)
    return (
      <svg className="mini-map" viewBox="-380 -625 760 1250" aria-hidden="true">
        {s.districts.map((d) => (
          <path
            key={d.dong}
            d={map.areas[d.dong]}
            fill={risk(d) ? 'var(--alert)' : 'var(--district)'}
            stroke="var(--surface)"
            strokeWidth={14}
          />
        ))}
      </svg>
    )
  const total = s.devices.length
  return (
    <div className="gauge">
      <svg viewBox="0 0 84 84" fill="none" aria-hidden="true">
        <circle cx="42" cy="42" r="36" stroke="currentColor" strokeOpacity=".14" strokeWidth="7" />
        <circle
          className="gauge-arc"
          pathLength={100}
          cx="42"
          cy="42"
          r="36"
          stroke="currentColor"
          strokeWidth="7"
          strokeLinecap="round"
          transform="rotate(-90 42 42)"
          strokeDasharray="100"
          strokeDashoffset={100 - (n / total) * 100}
        />
      </svg>
      <b>{pct(n, total)}</b>
    </div>
  )
}
