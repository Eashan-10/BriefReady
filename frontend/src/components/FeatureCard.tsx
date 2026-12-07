import type { ReactNode } from 'react';

export default function FeatureCard({ color, icon, title, children }: { color: string; icon: ReactNode; title: string; children: ReactNode }) {
  return <article className="card feature-card"><div className={`feature-sticker ${color}`}>{icon}</div><div className="feature-card-body"><h3>{title}</h3><p>{children}</p></div></article>;
}
