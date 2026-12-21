import { windPart, type WindPart } from "./wind";

function Part({ part }: { part: WindPart }) {
  switch (part.kind) {
    case "circle":
      return <circle cx={part.cx} cy={part.cy} r={part.r} />;
    case "ring":
      return (
        <circle
          cx={part.cx}
          cy={part.cy}
          r={part.r}
          fill="none"
          stroke="currentColor"
          strokeWidth="1.6"
        />
      );
    case "path":
      return <path d={part.d} />;
    case "rect":
      return <rect x={part.x} y={part.y} width={part.width} height={part.height} />;
  }
}

/** A small standalone wind mark (flight strip chips, trace buttons). It takes the text colour. */
export function WindMark({ wind, size = 10 }: { wind: string; size?: number }) {
  const c = size / 2;
  return (
    <svg
      className="wind-mark"
      width={size}
      height={size}
      viewBox={`0 0 ${size} ${size}`}
      fill="currentColor"
      aria-hidden="true"
    >
      <Part part={windPart(wind, c, c, size * 0.32)} />
    </svg>
  );
}

/** The cross that marks a structural break. */
export function BreakMark({ size = 10 }: { size?: number }) {
  return (
    <svg className="break-mark" width={size} height={size} viewBox="0 0 10 10" aria-hidden="true">
      <path
        d="M1.5,1.5l7,7M8.5,1.5l-7,7"
        stroke="var(--break)"
        strokeWidth="1.8"
        strokeLinecap="round"
        fill="none"
      />
    </svg>
  );
}
