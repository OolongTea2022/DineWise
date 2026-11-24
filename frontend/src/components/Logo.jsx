import { useId } from "react";

// The DineWise fork mark, drawn with SVG so we can change its colors.
const FORK =
  "M0,2Q0,0 2,0H14Q16,0 16,2V106A12,12 0 0 0 40,106V2Q40,0 42,0H54Q56,0 56,2V106A12,12 0 0 0 80,106V2Q80,0 82,0H94Q96,0 96,2V108A48,48 0 0 1 0,108Z";
const TOP =
  "M0,0H96V64C88,60 84,62 80,60C70,58 62,60 56,62C50,62 46,64 40,66L16,80C10,86 4,92 0,100Z";

export function ForkMark({ size = 40, bottom = "var(--pink)", top = "var(--ink)", className }) {
  const id = "fork" + useId().replace(/:/g, "");
  return (
    <svg
      className={className}
      viewBox="0 0 96 156"
      height={size}
      width={(size * 96) / 156}
      role="img"
      aria-label="DineWise"
    >
      <defs>
        <clipPath id={id}>
          <path d={FORK} />
        </clipPath>
      </defs>
      <g clipPath={`url(#${id})`}>
        <rect width="96" height="156" style={{ fill: bottom }} />
        <path d={TOP} style={{ fill: top }} />
      </g>
    </svg>
  );
}
