import { useState } from "react";
import { useNavigate, Navigate } from "react-router-dom";
import { api, isPublicDemoSite } from "../lib/api";
import { useAuth } from "../contexts/AuthContext";
import { InterfaceIcon } from "../components/InterfaceIcon";
import { demoGraphWaitNotice } from "../lib/demo-graph-wait";

const demoInvestigator = {
  username: "investigator@crimelens.ai",
  password: "Investigator123!",
};

export function Login() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const { login, isAuthenticated } = useAuth();
  const navigate = useNavigate();
  const showPublicDemo = isPublicDemoSite(window.location.hostname);
  const showDemoAccounts = !showPublicDemo && (
    import.meta.env.VITE_ENABLE_DEMO_ACCOUNTS === "true" ||
    (import.meta.env.DEV && import.meta.env.VITE_ENABLE_DEMO_ACCOUNTS !== "false")
  );

  // If user is already authenticated, redirect to dashboard.
  if (isAuthenticated) {
    return <Navigate to="/dashboard" replace />;
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setIsSubmitting(true);

    try {
      const trimmedUser = username.trim();
      const trimmedPass = password.trim();
      const response = await api.auth.login(trimmedUser, trimmedPass);
      
      const token = response.access_token;
      
      if (!token) {
        throw new Error("Invalid authentication response format");
      }

      await login(token);
      navigate("/dashboard", { replace: true });
    } catch (err: any) {
      console.error("Login Error:", err);
      let msg = "Invalid login credentials.";
      if (err.status === 0) {
        msg = typeof err.message === "string" ? err.message : "Unable to connect to authentication service.";
      } else if (err.status === 401 || err.status === 403) {
        msg = showDemoAccounts
          ? "Invalid username or password. You can use a demo account below."
          : "Invalid username or password.";
      } else if (typeof err.message === "string") {
        msg = err.message;
      } else if (err.detail) {
        if (Array.isArray(err.detail)) {
          msg = err.detail[0]?.msg || "Validation error.";
        } else if (typeof err.detail === "string") {
          msg = err.detail;
        }
      }
      setError(msg);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="sign-in-page">
      <section className="sign-in-introduction" aria-label="About CrimeLensAI">
        <div className="brand"><span className="brand-mark"><InterfaceIcon name="shield" size={26} /></span><span>CrimeLens<span className="brand-ai">AI</span></span></div>
        <div className="sign-in-story">
          <p className="eyebrow">INVESTIGATION INTELLIGENCE</p>
          <h1>Separate cases.<br /><span>A clearer picture.</span></h1>
          <p className="sign-in-description">Connect evidence across investigations. Follow the relationships that matter, with the source always in view.</p>
          <ol className="sign-in-steps">
            <li><span>01</span><div><strong>Bring evidence together</strong><p>FIRs, entities and case records in one workspace.</p></div></li>
            <li><span>02</span><div><strong>Examine the connections</strong><p>Explore shared identifiers and linked cases.</p></div></li>
            <li><span>03</span><div><strong>Review with accountability</strong><p>Trace the source. Verify the audit trail.</p></div></li>
          </ol>
        </div>
        <p className="sign-in-footnote">Built to support officer judgment, not replace it.</p>
      </section>
      <section className="sign-in-access">
      <div className="sign-in-card">
        <div className="mb-8">
          <span className="sign-in-symbol"><InterfaceIcon name="shield" size={24} /></span>
          <p className="eyebrow">OFFICER ACCESS</p>
          <h2>Welcome back</h2>
          <p className="text-sm text-surface-600 mt-2">Sign in to your investigator account</p>
        </div>

        {showPublicDemo && (
          <section
            aria-labelledby="judge-demo-heading"
            className="mb-5 rounded-lg border border-primary-200 bg-primary-50 p-3 text-surface-900 dark:border-primary-800 dark:bg-primary-950 dark:text-surface-100"
          >
            <h3 id="judge-demo-heading" className="text-sm font-semibold">Investigator demo access</h3>
            <p className="mt-1 text-xs text-surface-700 dark:text-surface-300">
              Use these details to sign in and explore the synthetic FIRs.
            </p>
            <dl className="mt-2 grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1 text-sm">
              <dt>Email</dt>
              <dd className="break-all font-mono font-medium">{demoInvestigator.username}</dd>
              <dt>Password</dt>
              <dd className="break-all font-mono font-medium">{demoInvestigator.password}</dd>
            </dl>
            <p className="mt-3 border-t border-primary-200 pt-2 text-xs leading-relaxed text-surface-800 dark:border-primary-800 dark:text-surface-200">
              {demoGraphWaitNotice}
            </p>
          </section>
        )}

        <form onSubmit={handleSubmit} className="space-y-5">
          {error && (
            <div role="alert" className="bg-danger-50 text-danger-700 border border-danger-200 p-3 rounded-lg text-sm font-medium">
              {typeof error === 'string' ? error : ((error as any)?.detail?.[0]?.msg || (error as any)?.detail || 'Invalid login credentials')}
            </div>
          )}

          <div className="space-y-1">
            <label className="text-sm font-medium text-surface-600 dark:text-surface-200 transition-colors" htmlFor="username">
              Username
            </label>
            <input
              id="username"
              autoComplete="username"
              type="text"
              required
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="w-full bg-surface-50 border border-surface-200 text-surface-900 focus:border-primary-500 dark:bg-surface-950 dark:border-surface-700 rounded-lg px-4 py-2 dark:text-white dark:focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500 transition-colors"
              placeholder="officer@example.com"
            />
          </div>

          <div className="space-y-1">
            <label className="text-sm font-medium text-surface-600 dark:text-surface-200 transition-colors" htmlFor="password">
              Password
            </label>
            <input
              id="password"
              autoComplete="current-password"
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full bg-surface-50 border border-surface-200 text-surface-900 focus:border-primary-500 dark:bg-surface-950 dark:border-surface-700 rounded-lg px-4 py-2 dark:text-white dark:focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500 transition-colors"
              placeholder="••••••••"
            />
          </div>

          <button
            type="submit"
            disabled={isSubmitting}
            className="w-full bg-primary-600 hover:bg-primary-700 dark:hover:bg-primary-500 text-white font-medium py-2.5 rounded-lg transition-colors disabled:opacity-50 disabled:cursor-not-allowed mt-4"
          >
            {isSubmitting ? "Signing in..." : "Sign In"}
          </button>
        </form>

        {showDemoAccounts && (
          <div className="mt-6 pt-5 border-t border-surface-200 dark:border-surface-800">
            <p className="text-xs font-semibold text-surface-500 uppercase tracking-wider mb-2.5">
              Demo Credentials (Click to Fill)
            </p>
            <div className="space-y-2 text-xs">
              <button
                type="button"
                onClick={() => { setUsername(demoInvestigator.username); setPassword(demoInvestigator.password); setError(null); }}
                className="w-full flex items-center justify-between gap-2 px-3 py-2 text-left rounded-md border border-surface-200 dark:border-surface-700 bg-surface-50 dark:bg-surface-800 hover:bg-primary-50 dark:hover:bg-primary-950 hover:border-primary-300 font-medium transition-colors"
              >
                <div>
                  <span className="block font-semibold text-surface-900 dark:text-white">Investigator</span>
                  <span className="text-[10px] text-surface-500">Field Unit</span>
                </div>
                <div className="text-right font-mono text-[11px]">
                  <span className="block text-surface-700 dark:text-surface-200">{demoInvestigator.username}</span>
                  <span className="block text-[10px] text-surface-500 dark:text-surface-400">{demoInvestigator.password}</span>
                </div>
              </button>
              <button
                type="button"
                onClick={() => { setUsername("analyst@crimelens.ai"); setPassword("Analyst123!"); setError(null); }}
                className="w-full flex items-center justify-between gap-2 px-3 py-2 text-left rounded-md border border-surface-200 dark:border-surface-700 bg-surface-50 dark:bg-surface-800 hover:bg-primary-50 dark:hover:bg-primary-950 hover:border-primary-300 font-medium transition-colors"
              >
                <div>
                  <span className="block font-semibold text-surface-900 dark:text-white">Analyst</span>
                  <span className="text-[10px] text-surface-500">Intelligence</span>
                </div>
                <div className="text-right font-mono text-[11px]">
                  <span className="block text-surface-700 dark:text-surface-200">analyst@crimelens.ai</span>
                  <span className="block text-[10px] text-surface-500 dark:text-surface-400">Analyst123!</span>
                </div>
              </button>
            </div>
          </div>
        )}

        <p className="access-notice mt-4"><InterfaceIcon name="shield" size={16} /><span>For authorized personnel. Handle case information according to your department’s policies.</span></p>
      </div>
      <p className="access-help">Need access? Contact your system administrator.</p>
      </section>
    </div>
  );
}
