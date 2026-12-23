/**
 * CrimeLensAI — App Component
 *
 * Root application component with routing to all three core screens:
 * 1. Case Intake — live extraction preview
 * 2. Investigator Dashboard — stat cards, case linkage graph, entity actions
 * 3. Audit Trail — ledger verification table, evidence PDF export
 */

import { lazy, Suspense } from "react";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { AppLayout } from "./layouts/AppLayout";
import { AuthProvider } from "./contexts/AuthContext";
import { ThemeProvider } from "./contexts/ThemeContext";
import { ProtectedRoute } from "./components/ProtectedRoute";
import { useRenderWakeup } from "./lib/render-wakeup";

const Login = lazy(() => import("./pages/Login").then(module => ({ default: module.Login })));
const Dashboard = lazy(() => import("./pages/Dashboard").then(module => ({ default: module.Dashboard })));
const NetworkAnalysis = lazy(() => import("./pages/NetworkAnalysis").then(module => ({ default: module.NetworkAnalysis })));
const CaseLinkage = lazy(() => import("./pages/CaseLinkage").then(module => ({ default: module.CaseLinkage })));
const CaseIntake = lazy(() => import("./pages/CaseIntake").then(module => ({ default: module.CaseIntake })));
const StructuredEvidence = lazy(() => import("./pages/StructuredEvidence").then(module => ({ default: module.StructuredEvidence })));
const AuditTrail = lazy(() => import("./pages/AuditTrail").then(module => ({ default: module.AuditTrail })));
const IntelligenceBrief = lazy(() => import("./pages/IntelligenceBrief").then(module => ({ default: module.IntelligenceBrief })));
const PSCoverage = lazy(() => import("./pages/PSCoverage").then(module => ({ default: module.PSCoverage })));

const routeLoading = (
  <div className="flex min-h-screen items-center justify-center bg-surface-50 text-surface-600 dark:bg-surface-950 dark:text-surface-200" role="status">
    Loading CrimeLensAI…
  </div>
);

function App() {
  const wakingUp = useRenderWakeup();
  return (
    <ThemeProvider>
      {wakingUp && (
        <div role="status" className="fixed inset-x-4 bottom-4 z-50 mx-auto max-w-md rounded-lg bg-surface-900 p-3 text-center text-sm text-white shadow-lg">
          CrimeLensAI services are waking up. This can take about a minute.
        </div>
      )}
      <AuthProvider>
        <BrowserRouter>
          <Suspense fallback={routeLoading}>
            <Routes>
              <Route path="/login" element={<Login />} />
              <Route element={<ProtectedRoute />}>
                <Route element={<AppLayout />}>
                  <Route path="/" element={<Navigate to="/dashboard" replace />} />
                  <Route path="/dashboard" element={<Dashboard />} />
                  <Route path="/network" element={<NetworkAnalysis />} />
                  <Route path="/case-linkage" element={<CaseLinkage />} />
                  <Route path="/cases/new" element={<CaseIntake />} />
                  <Route path="/evidence" element={<StructuredEvidence />} />
                  <Route path="/ingestion" element={<Navigate to="/evidence" replace />} />
                  <Route path="/intelligence-brief" element={<IntelligenceBrief />} />
                  <Route path="/entities/:entityId/brief" element={<IntelligenceBrief />} />
                  <Route path="/ps-coverage" element={<PSCoverage />} />
                  <Route path="/audit" element={<AuditTrail />} />
                </Route>
              </Route>
              <Route path="*" element={<Navigate to="/dashboard" replace />} />
            </Routes>
          </Suspense>
        </BrowserRouter>
      </AuthProvider>
    </ThemeProvider>
  );
}

export default App;
