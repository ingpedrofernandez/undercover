import type { ReactNode } from "react";

export function PageHeader({
  title,
  lead,
  children,
}: Readonly<{ title: string; lead: ReactNode; children?: ReactNode }>) {
  return (
    <div className="page-header">
      <div>
        <h1>{title}</h1>
        <p className="lead">{lead}</p>
      </div>
      {children && <div className="page-actions">{children}</div>}
    </div>
  );
}
