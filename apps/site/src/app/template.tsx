/** A fresh element per navigation, so the CSS entrance runs on every page change. */
export default function Template({ children }: { children: React.ReactNode }) {
  return <div className="page-in">{children}</div>;
}
