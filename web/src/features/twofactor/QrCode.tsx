// The QR code from the node's rows of modules, dark on light in both themes, as a phone's camera
// reads it that way.

export function QrCode({ rows }: { rows: string[] }) {
  const size = rows.length + 8;  // the four clear modules a camera needs on each side
  const dark = rows.flatMap((row, y) => [...row].map((on, x) => (on === "1" ? `M${x} ${y}h1v1h-1z` : ""))).join("");
  return (
    <svg className="tf-qr" viewBox={`-4 -4 ${size} ${size}`} role="img" aria-label="QR code for the authenticator app">
      <rect x="-4" y="-4" width={size} height={size} className="paper" />
      <path d={dark} />
    </svg>
  );
}
