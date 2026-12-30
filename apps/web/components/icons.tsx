/** Small optical grid. The second path is a translucent plane behind the outline. */
type IconProps = { size?: number; className?: string };
function glyph(name: string, outline: string, tint?: string) {
  function Icon({ size = 22, className = "" }: IconProps) {
    return (
      <svg
        className={"pb-icon " + className}
        width={size}
        height={size}
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
        focusable="false"
      >
        {tint && (
          <path
            d={tint}
            fill="currentColor"
            stroke="none"
            className="pb-tint"
          />
        )}
        <path d={outline} />
      </svg>
    );
  }
  Icon.displayName = name;
  return Icon;
}
const disc = "M12 7.25a4.75 4.75 0 1 0 0 9.5 4.75 4.75 0 1 0 0-9.5Z";
const page = "M6.5 2.5h7.3L20 8.7v9.8q0 3-3 3H6.5q-3 0-3-3v-13q0-3 3-3Z";
const fold = "M13.5 2.7v3.8q0 2.5 2.5 2.5h3.8";
const calendar = "M6.5 4.5h11q4 0 4 4v8.25q0 4-4 4h-11q-4 0-4-4V8.5q0-4 4-4Z";
const rings = "M7.5 2.5v4M16.5 2.5v4M2.5 10h19";
const head = "M9.5 3a4.1 4.1 0 1 0 0 8.2 4.1 4.1 0 1 0 0-8.2Z";
const shoulders =
  "M2 18.9c0-3 3.3-5.1 7.5-5.1s7.5 2.1 7.5 5.1q0 1.6-1.8 1.6H3.8Q2 20.5 2 18.9Z";
const layer =
  "M3.1 7.6q-1.6-.85 0-1.7l7.45-3.5q1.45-.7 2.9 0l7.45 3.5q1.6.85 0 1.7l-7.45 3.55q-1.45.7-2.9 0Z";
export const Layers = glyph(
  "Layers",
  layer + "M2.5 12l8 3.85q1.5.7 3 0l8-3.85M2.5 17l8 3.85q1.5.7 3 0l8-3.85",
  layer,
);
export const Layers3 = Layers;
export const Sun = glyph(
  "Sun",
  disc +
    "M12 1.75V4m0 16v2.25M1.75 12H4m16 0h2.25M4.75 4.75l1.6 1.6m11.3 11.3 1.6 1.6m0-14.5-1.6 1.6m-11.3 11.3-1.6 1.6",
  disc,
);
export const Moon = glyph(
  "Moon",
  "M21 14.3A9.5 9.5 0 0 1 9.7 3 9.5 9.5 0 1 0 21 14.3ZM17 2.5v6M14 5.5h6",
  "M21 14.3A9.5 9.5 0 0 1 9.7 3 9.5 9.5 0 1 0 21 14.3Z",
);
export const Monitor = glyph(
  "Monitor",
  "M5.5 3.5h13q3 0 3 3v7.8q0 3-3 3h-13q-3 0-3-3V6.5q0-3 3-3ZM12 17.3v3.2m-4 0h8M9 14h6",
  "M3 10h18v5l-2 2H5l-2-2Z",
);
export const AudioLines = glyph(
  "AudioLines",
  "M2 10.5v3M6 7v10M10 3v18m4-14v10m4-12v14m4-9v4",
  "M6 7l4-4 4 4 4-2v14l-4-2-4 4-4-4Z",
);
export const Columns3 = glyph(
  "Columns3",
  "M3 3.5h4v13H3zM10 3.5h4v17h-4zM17 3.5h4v9h-4z",
  "M3 3.5h4v13H3ZM17 3.5h4v9h-4Z",
);
export const CalendarDays = glyph(
  "CalendarDays",
  calendar + rings + "M7 14h1m3.5 0h1m3.5 0h1M7 17.5h1m3.5 0h1",
  "M3 10V7l2-2h14l2 2v3Z",
);
export const CalendarClock = glyph(
  "CalendarClock",
  "M10 20.5H6q-3.5 0-3.5-3.5V8q0-3.5 3.5-3.5h12q3.5 0 3.5 3.5v2" +
    rings +
    "M17 12a5 5 0 1 0 0 10 5 5 0 1 0 0-10Zm0 2.7V17l1.7 1",
  "M17 12a5 5 0 1 0 0 10 5 5 0 1 0 0-10Z",
);
export const GanttChartSquare = glyph(
  "Gantt",
  "M3 3v15q0 3 3 3h15M7 4h8v3H7zM12 10h9v3h-9zM7 16h6",
  "M7 4h8v3H7zM12 10h9v3h-9z",
);
export const Files = glyph(
  "Files",
  page + fold + "M7.5 12.5h8.5M7.5 16.5H13",
  "M13.5 2.7V9H20ZM4 10h16v9l-2 2H6l-2-2Z",
);
export const FileChartColumn = glyph(
  "Report",
  page + fold + "M8 17v-3m4 3v-6m4 6v-4",
  "M13.5 2.7V9H20ZM6 17h12v4H6Z",
);
export const Boxes = glyph(
  "Design",
  "M12 2 21 7v10l-9 5-9-5V7ZM3 7l9 5 9-5M12 12v10M7.5 4.5l9 5v5",
  "M12 12l9-5v10l-9 5Z",
);
export const FlaskConical = glyph(
  "Testing",
  "M8 2.5h8m-6 0v7L3.6 18.4Q2 21.5 5.5 21.5h13q3.5 0 1.9-3.1L14 9.5v-7M7 14q3-1.5 5 .1T17 14M10 17.8h.5",
  "M7 14q3-1.5 5 .1T17 14l4 6-2 1H5l-2-1Z",
);
export const Users = glyph(
  "Users",
  head + shoulders + "M16 3.7a3.85 3.85 0 0 1 0 7.5M18 14q4 1.2 4 5",
  head + shoulders,
);
export const UserRoundPlus = glyph(
  "AddPerson",
  head + shoulders + "M19 6v6m-3-3h6",
  head,
);
export const BrainCircuit = glyph(
  "Memory",
  "M11.8 3.6C8 .5 4 3 4.7 7.3c-3.5 1.4-3.5 7.7 0 9C4 21 9 23 12 20V4m4 0a3.8 3.8 0 0 1 3.4 4.2c3.2 2 3 6-.3 8.1.5 3-1.3 5-4 5M5 7.5q3-.5 3 2.5m-3 6.2Q8 16 8 13m4-1h4l2-2m-6 5h3l1.5 2",
  "M12 4C8 .5 4 3 4.7 7.3c-3.5 1.4-3.5 7.7 0 9C4 21 9 23 12 20Z",
);
export const ListChecks = glyph(
  "Review",
  "M2 6l2 2 3.5-4M11 6h10M2 13l2 2 3.5-4M11 13h10M3 19.5h3m5 0h6",
  "M10 4h12v4H10ZM10 11h12v4H10Z",
);
export const History = glyph(
  "History",
  "M3 5v5h5m-5 0a9.3 9.3 0 1 1 1.2 7M12 6.5V12l3.5 2.5",
  "M12 3v9l7.5 5A9 9 0 0 0 12 3Z",
);
export const Settings = glyph(
  "Controls",
  "M3 7h3m6 0h9M3 17h9m6 0h3M9 4a3 3 0 1 0 0 6 3 3 0 1 0 0-6Zm6 10a3 3 0 1 0 0 6 3 3 0 1 0 0-6Z",
  "M9 4a3 3 0 1 0 0 6 3 3 0 1 0 0-6Zm6 10a3 3 0 1 0 0 6 3 3 0 1 0 0-6Z",
);
export const Search = glyph(
  "Search",
  "M10.5 2.7a7.8 7.8 0 1 0 0 15.6 7.8 7.8 0 1 0 0-15.6Zm5.7 13.5 5.1 5.1",
  "M10.5 2.7a7.8 7.8 0 1 0 0 15.6 7.8 7.8 0 1 0 0-15.6Z",
);
const bell =
  "M5 10a7 7 0 1 1 14 0q0 3 1.7 5.5 1.2 2-1.7 2H5q-2.9 0-1.7-2Q5 13 5 10Z";
export const Bell = glyph("Bell", bell + "M9.5 20.5q2.5 2.3 5 0", bell);
export const Inbox = glyph(
  "Inbox",
  "M2.5 13.5 6 5q.5-1 2-1h8q1.5 0 2 1l3.5 8.5v4q0 3-3 3h-13q-3 0-3-3ZM2.5 13h5l2.5 3h4l2.5-3h5",
  "M3 13h4l3 3h4l3-3h4v7H3Z",
);
export const TriangleAlert = glyph(
  "Alert",
  "M10 4q2-3.4 4 0l7.3 13q1.7 3-2 3H4.7Q1 20 2.7 17ZM12 9v4m0 3.5v.1",
  "M10 4q2-3.4 4 0l7.3 13q1.7 3-2 3H4.7Q1 20 2.7 17Z",
);
export const CircleCheckBig = glyph(
  "Complete",
  "M21.5 12a9.5 9.5 0 1 1-19 0 9.5 9.5 0 1 1 19 0ZM7.8 12.2l2.8 2.9 5.9-6.3",
  "M21.5 12a9.5 9.5 0 1 1-19 0 9.5 9.5 0 1 1 19 0Z",
);
export const GitBranch = glyph(
  "Branch",
  "M5 3v13q0 3 3 3h6m-9-7h4q4 0 4-4V5h3M16 3h5v5h-5zM14 16h6v6h-6z",
  "M16 3h5v5h-5zM14 16h6v6h-6z",
);
export const RefreshCw = glyph(
  "Refresh",
  "M21 4v6h-6M3 20v-6h6M3.5 9a9 9 0 0 1 17.2.2M20.5 15a9 9 0 0 1-17.2-.2",
);
export const RotateCcw = glyph("Replay", "M3 4v6h6M3 10a9.2 9.2 0 1 1 1.5 7");
export const ArrowRightLeft = glyph("Transfer", "M3 7.5h18l-4-4M21 16.5H3l4 4");
export const ArrowRight = glyph("Forward", "M3 12h17m-7-7 7 7-7 7");
export const ArrowUpRight = glyph("Open", "M5 19 19 5M6 5h13v13");
export const ChevronDown = glyph("Down", "M5 9l7 7 7-7");
export const ChevronRight = glyph("Next", "M9 5l7 7-7 7");
export const ChevronLeft = glyph("Previous", "M15 5l-7 7 7 7");
export const ChevronsUpDown = glyph("Switch", "M7 9l5-5 5 5M7 15l5 5 5-5");
export const Menu = glyph("Menu", "M3 6h18M3 12h13M3 18h18");
export const X = glyph("Close", "M6 6l12 12M18 6 6 18");
export const Check = glyph("Check", "M3.5 12.5 9 18 20.5 6");
export const Plus = glyph("Plus", "M12 4v16M4 12h16");
