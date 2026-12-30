import styles from "./room-signal.module.css";

const heights = [18, 40, 28, 80, 52, 32, 18];

/** A decorative waveform at rest. During a microphone check it follows the local level meter. */
export function RoomSignal({ level, pending }: { level: number | null; pending: boolean }) {
  return (
    <svg
      aria-hidden="true"
      focusable="false"
      viewBox="0 0 204 123"
      className={styles.wave}
      data-waiting={pending ? "" : undefined}
    >
      <path d="M2 100H202" stroke="currentColor" strokeOpacity=".26" strokeDasharray="2 3" />
      {heights.map((max, i) => {
        const h = level === null ? max : 8 + Math.round(max * Math.sqrt(level));
        const y = 100 - h;
        return (
          <g key={i} transform={`translate(${18 + i * 28} 0)`} strokeLinejoin="round">
            <path
              d="M-13 103 0 95.5 13 103V107L0 114.5-13 107Z"
              fill="var(--bg)"
              stroke="currentColor"
              strokeOpacity=".44"
            />
            <path d="M-13 103 0 110.5 13 103M0 110.5V114.5" fill="none" stroke="currentColor" strokeOpacity=".44" />
            <g className={styles.lift}>
              <g className={styles.pulse} style={{ animationDelay: `${i * 90}ms` }}>
                <path d={`M-11 ${y} 0 ${y - 6.35} 11 ${y} V100 L0 106.35 -11 100Z`} fill="var(--bg)" />
                <path d={`M-11 ${y} 0 ${y + 6.35} V106.35 L-11 100Z`} fill="currentColor" fillOpacity=".13" />
                <path d={`M-11 ${y} 0 ${y - 6.35} 11 ${y} 0 ${y + 6.35}Z`} fill="currentColor" fillOpacity=".42" />
                <path
                  d={`M-11 ${y} 0 ${y - 6.35} 11 ${y} V100 L0 106.35 -11 100Z M-11 ${y} 0 ${y + 6.35} 11 ${y} M0 ${y + 6.35}V106.35`}
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.35"
                />
                <g transform={`matrix(.866 .5 -.866 .5 0 ${y})`} fill="currentColor">
                  <circle cx="0" cy="0" r="1.35" />
                  <circle cx="-4" cy="-4" r="1.25" />
                  <circle cx="4" cy="4" r="1.25" />
                  <circle cx="-4" cy="4" r="1.25" />
                  <circle cx="4" cy="-4" r="1.25" />
                </g>
                <path d="m3 99 5-2.9" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
              </g>
            </g>
          </g>
        );
      })}
    </svg>
  );
}
