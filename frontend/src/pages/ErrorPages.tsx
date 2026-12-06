import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { Lock, MapPinOff } from "lucide-react";

function ErrorLayout({ icon, title, body }: { icon: ReactNode; title: string; body: string }) {
  return (
    <div className="card mx-auto flex max-w-xl flex-col items-center px-6 py-16 text-center animate-fade-up">
      {icon}
      <h1 className="mt-4 text-2xl font-bold">{title}</h1>
      <p className="mt-1 max-w-md text-sm text-ink-muted">{body}</p>
      <Link to="/dashboard" className="gradient-primary mt-6 rounded-xl px-5 py-3 font-bold text-white lift">Go to the dashboard</Link>
    </div>
  );
}

export function ForbiddenPage() {
  return (
    <ErrorLayout
      icon={<Lock className="h-10 w-10 text-severity-high" aria-hidden />}
      title="You don't have access to this page"
      body="This area is for administrators. If you need access, ask an administrator to change your role."
    />
  );
}

export function NotFoundPage() {
  return (
    <ErrorLayout
      icon={<MapPinOff className="h-10 w-10 text-ink-muted" aria-hidden />}
      title="Page not found"
      body="The address may be mistyped, or the page may have moved."
    />
  );
}
