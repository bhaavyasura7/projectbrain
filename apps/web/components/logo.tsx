export function Logo() {
  return (
    <svg width="33" height="33" viewBox="-20 -20 40 40" aria-hidden>
      {Array.from({ length: 12 }, (_, i) => (
        <path
          key={i}
          transform={"rotate(" + i * 30 + ")"}
          d="M0 -4Q-6 -7 -4 -17Q-3 -20 0 -18L3 -16Q-1 -11 0 -4"
          fill="currentColor"
        />
      ))}
    </svg>
  );
}
