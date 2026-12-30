import { useId } from "react";

export type Feature = "memory" | "capacity" | "release";

/** A shared light source and translucent front layer keep these legible on both surfaces. */
export function FeatureArt({ kind }: { kind: Feature }) {
  const id = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const paint = (name: string) => "url(#" + id + name + ")";
  const enamel = {
    fill: paint("enamel"),
    stroke: paint("rim"),
    strokeWidth: 1.3,
  };
  const glass = {
    fill: paint("glass"),
    stroke: paint("rim"),
    strokeWidth: 1.4,
  };
  const mark = { fill: "none", stroke: "var(--art-ink)", strokeWidth: 3.25 };
  const shield =
    "M44 12C51 17 61 20 71 21Q75 22 75 26V39C75 58 62 70 47 77Q44 78.5 41 77C26 70 13 58 13 39V26Q13 22 17 21C27 20 37 17 44 12Z";
  return (
    <svg
      className={"feature-art art-" + kind}
      data-feature={kind}
      viewBox="0 0 96 96"
      width="84"
      height="84"
      aria-hidden="true"
      focusable="false"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <defs>
        <linearGradient id={id + "enamel"} x1="0" y1="0" x2=".75" y2="1">
          <stop stopColor="var(--art-light)" />
          <stop offset=".47" stopColor="var(--art-color)" />
          <stop offset="1" stopColor="var(--art-deep)" />
        </linearGradient>
        <linearGradient id={id + "rim"} x1=".15" y1="0" x2=".8" y2="1">
          <stop stopColor="white" stopOpacity=".96" />
          <stop offset=".45" stopColor="var(--art-light)" />
          <stop offset="1" stopColor="var(--art-color)" stopOpacity=".7" />
        </linearGradient>
        <linearGradient id={id + "glass"} x1="0" y1="0" x2=".82" y2="1">
          <stop stopColor="var(--frost)" stopOpacity=".97" />
          <stop offset=".74" stopColor="var(--art-light)" stopOpacity=".83" />
          <stop offset="1" stopColor="var(--art-color)" stopOpacity=".8" />
        </linearGradient>
      </defs>
      {kind === "memory" ? (
        <>
          <g transform="rotate(13 52 44)">
            <rect {...enamel} x="31" y="10" width="49" height="64" rx="10" />
            <path d="M40 19h28" stroke="white" opacity=".55" />
          </g>
          <g transform="rotate(-7 41 51)">
            <rect x="15" y="21" width="52" height="62" rx="11" {...glass} />
            <path
              d="M18 41V32q0-8 9-8h24"
              stroke="white"
              fill="none"
              opacity=".65"
            />
            <path {...mark} d="M28 41h21M28 50h14M28 59h9" />
            <path d="M49 22h10v15l-5-3.5-5 3.5Z" fill="var(--art-deep)" />
          </g>
          <circle cx="67" cy="66" r="15" {...enamel} />
          <path
            d="M67 56Q68 65 77 66Q68 67 67 76Q66 67 57 66Q66 65 67 56"
            fill="white"
          />
        </>
      ) : kind === "capacity" ? (
        <>
          <circle cx="61" cy="29" r="15" {...enamel} />
          <path
            d="M38 66c0-14 10-22 23-22s24 8 24 22q0 7-8 7H46q-8 0-8-7Z"
            {...enamel}
          />
          <circle cx="34" cy="36" r="16" {...glass} />
          <path
            d="M8 72c0-13 11-21 26-21s26 8 26 21q0 7-8 7H16q-8 0-8-7Z"
            {...glass}
          />
          <path
            d="M22 33q3-10 13-10M12 70q3-13 20-16"
            fill="none"
            stroke="white"
            opacity=".66"
          />
          <path
            d="M24 68h20"
            stroke="var(--art-ink)"
            strokeWidth="4"
            opacity=".24"
          />
          <path d="M24 68h12" stroke="var(--art-ink)" strokeWidth="4" />
        </>
      ) : (
        <>
          <path {...enamel} d={shield} transform="translate(8 -4)" />
          <path {...glass} d={shield} transform="translate(-1 6)" />
          <path
            d="M17 46V33q0-2 3-2 13-2 23-8"
            stroke="white"
            fill="none"
            opacity=".64"
          />
          <path
            d="M29 49l10 10 20-22"
            stroke="var(--art-ink)"
            strokeWidth="5.4"
            fill="none"
          />
        </>
      )}
    </svg>
  );
}
