/** Public landing page, carried over from the prototype. */
import { Link } from "react-router-dom";
import { Activity, BrainCircuit, Database, LockKeyhole, ShieldCheck, Users } from "lucide-react";
import { ChatWidget } from "../components/assistant/ChatWidget";

const FEATURES = [
  {
    icon: BrainCircuit,
    title: "Persona Prediction",
    desc: "Segment customers into spending personas with K-Means clustering, trained on real customer data.",
  },
  {
    icon: LockKeyhole,
    title: "Data Leakage Prevention",
    desc: "Protect confidential files with sensitivity levels, access policies and detection rules that block and alert.",
  },
  {
    icon: ShieldCheck,
    title: "Secure Authentication",
    desc: "JWT sign-in with hashed passwords, rotating sessions and automatic lockout after repeated failures.",
  },
  {
    icon: Users,
    title: "Role-Based Dashboards",
    desc: "Separate admin and user panels, with every permission enforced by the server.",
  },
  {
    icon: Activity,
    title: "Activity Monitoring",
    desc: "Track sign-ins, file access, exports and unauthorised requests in an append-only audit trail.",
  },
  {
    icon: Database,
    title: "Protected Data Handling",
    desc: "Files are validated on upload, stored outside the web root and only released to authorised users.",
  },
];

const btn = "rounded-[14px] px-6 py-[15px] text-base font-bold text-white lift";

export default function HomePage() {
  return (
    <div className="gradient-home flex min-h-screen flex-col text-white">
      <header className="flex flex-col items-center justify-between gap-4 px-6 py-6 text-center sm:px-[42px] md:flex-row md:text-left">
        <h2 className="max-w-[700px] text-xl font-bold leading-snug text-white animate-slide-in sm:text-2xl">
          Secure Persona Prediction &amp; Data Leakage Prevention System
        </h2>
        <nav className="flex gap-3 animate-fade-in" aria-label="Sign in">
          <Link to="/admin-login" className="gradient-danger rounded-xl px-[18px] py-[11px] font-bold lift">Admin Login</Link>
          <Link to="/user-login" className="gradient-success rounded-xl px-[18px] py-[11px] font-bold lift">User Login</Link>
        </nav>
      </header>

      <main className="flex flex-1 items-center justify-center p-6 sm:p-[30px]">
        <div className="w-full max-w-[1180px] text-center">
          <h1 className="mb-[18px] text-[30px] font-bold leading-tight text-white animate-fade-up sm:text-[38px] lg:text-[52px]">
            Intelligent Security Dashboard for Modern Data Protection
          </h1>
          <p className="mx-auto mb-[34px] max-w-[900px] text-base leading-relaxed text-blue-100 animate-fade-up [animation-delay:120ms] sm:text-lg">
            This system is built to enhance organizational security through persona prediction,
            suspicious activity detection, and data leakage prevention mechanisms.
          </p>
          <div className="mb-[42px] flex flex-wrap justify-center gap-4 animate-fade-up [animation-delay:200ms]">
            <Link to="/admin-login" className={`gradient-danger ${btn}`}>Continue as Admin</Link>
            <Link to="/user-login" className={`gradient-success ${btn}`}>Continue as User</Link>
            <Link to="/register-company" className={`border border-white/40 bg-white/10 text-white backdrop-blur ${btn}`}>Register your company</Link>
          </div>

          <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map(({ icon: Icon, title, desc }, i) => (
              <article
                key={title}
                className="glass rounded-[22px] p-6 text-left shadow-[0_10px_25px_rgba(15,23,42,0.18)] animate-fade-up transition duration-300 hover:-translate-y-2 hover:scale-[1.02]"
                style={{ animationDelay: `${300 + i * 110}ms` }}
              >
                <Icon className="mb-3.5 h-[30px] w-[30px] text-blue-300" aria-hidden />
                <h3 className="mb-3 text-xl font-bold text-white">{title}</h3>
                <p className="text-[15px] leading-relaxed text-blue-100">{desc}</p>
              </article>
            ))}
          </div>
        </div>
      </main>

      <footer className="p-[18px] text-center text-sm text-slate-300 animate-fade-in">
        22BSCS07, 22BSCS10, 22BSCS14 • Secure Persona Prediction &amp; Data Leakage Prevention
      </footer>
      <ChatWidget />
    </div>
  );
}
