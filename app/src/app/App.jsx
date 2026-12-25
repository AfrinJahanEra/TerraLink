import { lazy, Suspense } from 'react'
import { Link, Navigate, Route, Routes, useLocation, useParams } from 'react-router-dom'
import { AppLayout } from '@/app/layouts/AppLayout'
import { PublicLayout } from '@/app/layouts/PublicLayout'
import { DemoOnlyPage } from '@/shared/components/DemoOnlyPage'
import { NotFoundPage } from '@/shared/components/NotFoundPage'
import { PageSkeleton } from '@/shared/components/PageSkeleton'
import { LanguageProvider } from '@/shared/i18n/LanguageProvider'
import { homePathFor } from '@/domain/roles'
import { AppProvider } from '@/store/AppProvider'
import { useApp } from '@/store/useApp'
import { LandingPage } from '@/features/landing/LandingPage'
import { ForgotPasswordPage } from '@/features/auth/ForgotPasswordPage'
import { SetPasswordPage } from '@/features/auth/SetPasswordPage'
import { apiMode } from '@/shared/services/api'
import { LoginPage } from '@/features/auth/LoginPage'

function page(loader, name) {
  return lazy(() => loader().then((module) => ({ default: module[name] })))
}

const RegisterPage = page(() => import('@/features/auth/RegisterPage'), 'RegisterPage')
const ReportIssuePage = page(() => import('@/features/community/ReportIssuePage'), 'ReportIssuePage')
const ExplorePage = page(() => import('@/features/community/ExplorePage'), 'ExplorePage')
const CommunityReportsPage = page(() => import('@/features/community/CommunityReportsPage'), 'CommunityReportsPage')
const ComparePage = page(() => import('@/features/compare/ComparePage'), 'ComparePage')
const SitesRegisterPage = page(() => import('@/features/sites/SitesRegisterPage'), 'SitesRegisterPage')
const SiteDetailsPage = page(() => import('@/features/sites/SiteDetailsPage'), 'SiteDetailsPage')
const TasksPage = page(() => import('@/features/tasks/TasksPage'), 'TasksPage')
const BudgetPage = page(() => import('@/features/budget/BudgetPage'), 'BudgetPage')
const TeamPage = page(() => import('@/features/team/TeamPage'), 'TeamPage')
const FieldMapPage = page(() => import('@/features/field-map/FieldMapPage'), 'FieldMapPage')
const AtlasPage = page(() => import('@/features/atlas/AtlasPage'), 'AtlasPage')
const VolunteersPage = page(() => import('@/features/volunteers/VolunteersPage'), 'VolunteersPage')
const DocumentsPage = page(() => import('@/features/documents/DocumentsPage'), 'DocumentsPage')
const DocsPage = page(() => import('@/features/docs/DocsPage'), 'DocsPage')
const DocsEditorPage = page(() => import('@/features/docs/DocsEditorPage'), 'DocsEditorPage')
const VolunteerAuthPage = page(() => import('@/features/volunteer/VolunteerAuthPage'), 'VolunteerAuthPage')
const VolunteerProfilePage = page(() => import('@/features/volunteer/VolunteerProfilePage'), 'VolunteerProfilePage')
const VolunteerAssignmentsPage = page(() => import('@/features/volunteer/VolunteerWorkPages'), 'VolunteerAssignmentsPage')
const VolunteerCertificatesPage = page(() => import('@/features/volunteer/VolunteerWorkPages'), 'VolunteerCertificatesPage')
const CertificateVerifyPage = page(() => import('@/features/volunteer/VolunteerWorkPages'), 'CertificateVerifyPage')
const VolunteerLayout = page(() => import('@/features/volunteer/VolunteerLayout'), 'VolunteerLayout')

function ActionRedirect() {
  const { taskId } = useParams()
  return <Navigate to={taskId ? `/tasks?task=${taskId}` : '/tasks'} replace />
}

/** The public map is gone: an old link to one lake on it opens the report form for that lake. */
function LakeRedirect() {
  const { siteId } = useParams()
  return <Navigate to={`/report?site=${encodeURIComponent(siteId)}`} replace />
}

/** My reports is now part of Explore: old links open Explore on the reports sent from this device. */
function MyReportsRedirect() {
  const { search } = useLocation()
  const params = new URLSearchParams(search)
  params.set('show', 'mine')
  return <Navigate to={`/explore?${params}`} replace />
}

/** The API cannot be reached (or answered with an error) before anything has loaded; the person can try again. */
function Unreachable({ message, onRetry }) {
  return (
    <main className="grid min-h-svh place-items-center bg-slate-50 px-6">
      <div className="max-w-sm text-center">
        <h1 className="text-lg font-bold text-slate-900">TerraLink could not load</h1>
        <p role="alert" className="mt-2 text-sm text-slate-600">{message}</p>
        <button type="button" onClick={onRetry} className="mt-5 h-10 rounded-lg bg-brand-700 px-5 text-sm font-semibold text-white hover:bg-brand-800">Try again</button>
      </div>
    </main>
  )
}

function ProtectedLayout() {
  const { role, auth, workspaceLoaded, workspaceError, refresh } = useApp()
  const location = useLocation()
  // After a reload the session is still being checked with the server; do not bounce to the sign-in page meanwhile.
  if (auth.status === 'loading') return <PageSkeleton />
  if (auth.status === 'offline') return <Unreachable message={auth.notice} onRetry={auth.retry} />
  // Keep the page they were going to (a link in an email, say), so signing in lands them there and not on the home page.
  if (!role) return <Navigate to={`/login?next=${encodeURIComponent(location.pathname + location.search)}`} replace />
  // A volunteer has their own pages; the staff workspace is not theirs.
  if (role.volunteer) return <Navigate to="/volunteer" replace />
  if (!workspaceLoaded) return workspaceError ? <Unreachable message={workspaceError.message} onRetry={refresh} /> : <PageSkeleton />
  return <AppLayout />
}

/** The community pages are open to everyone without an account. Signed-in staff are not sent away without a word: they are told
 *  why the page is not for them and given the two things they can mean (their workspace, or trying the page as a resident). */
function StaffOnPublicPage({ role, signOut }) {
  return (
    <main className="grid min-h-svh place-items-center bg-slate-50 px-5 py-10">
      <div className="w-full max-w-[440px] rounded-2xl border border-slate-200 bg-white p-6 shadow-card sm:p-8">
        <h1 className="text-xl font-bold tracking-tight text-slate-950">This page is for residents</h1>
        <p className="mt-3 text-sm leading-6 text-slate-600">
          You are signed in to the team workspace, so a report sent from here would not be a resident's report. Staff add and review reports from the Reports tab.
          To see this page the way a resident does, sign out first.
        </p>
        <div className="mt-6 flex flex-wrap gap-3">
          <Link to={homePathFor(role.id)} className="inline-flex h-10 items-center rounded-lg bg-brand-700 px-5 text-sm font-semibold text-white transition hover:bg-brand-800">Go to my workspace</Link>
          <button type="button" onClick={signOut} className="inline-flex h-10 items-center rounded-lg border border-slate-200 bg-white px-5 text-sm font-semibold text-slate-700 transition hover:bg-slate-50">Sign out and continue</button>
        </div>
      </div>
    </main>
  )
}

function UserSideLayout() {
  const { role, signOut } = useApp()
  return role?.staff ? <StaffOnPublicPage role={role} signOut={signOut} /> : <PublicLayout />
}

/** The water atlas is for everyone: staff see it in their workspace, volunteers in theirs, visitors in the public pages. */
function AtlasLayout() {
  const { role, auth } = useApp()
  if (auth.status === 'loading') return <PageSkeleton />
  if (role?.volunteer) return <VolunteerLayout />
  return role?.staff ? <ProtectedLayout /> : <PublicLayout />
}

/** Volunteers have accounts, which only the TerraLink server can keep, so the browser-only demo explains instead of failing. */
function VolunteerDemoNotice() {
  return (
    <DemoOnlyPage title="Volunteering needs the server">
      <p>Volunteers sign up, are approved by the admin and are given lakes to help at. That needs real accounts, which this browser-only demo does not have.</p>
      <p>On a TerraLink deployment with its server, the Volunteer link on the start page opens the sign-up.</p>
    </DemoOnlyPage>
  )
}

function AppRoutes() {
  return (
    <Suspense fallback={<PageSkeleton />}>
      <Routes>
        {/* An invite email sends the person to the site root with tokens in the fragment; hand them to the password page. */}
        <Route path="/" element={apiMode && /[#&]access_token=|[#&]error_code=/.test(window.location.hash) ? <Navigate to={{ pathname: '/set-password', hash: window.location.hash }} replace /> : <LandingPage />} />
        <Route path="/set-password" element={apiMode ? <SetPasswordPage /> : <Navigate to="/login" replace />} />
        <Route path="/forgot-password" element={apiMode ? <ForgotPasswordPage /> : <Navigate to="/login" replace />} />
        <Route path="/volunteer/forgot-password" element={apiMode ? <ForgotPasswordPage back="/volunteer/login" /> : <Navigate to="/volunteer/login" replace />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        {/* Volunteers sign up themselves and have their own login and pages; the admin adds them after they ask. */}
        <Route path="/volunteer/login" element={apiMode ? <VolunteerAuthPage mode="login" /> : <VolunteerDemoNotice />} />
        <Route path="/volunteer/signup" element={apiMode ? <VolunteerAuthPage mode="signup" /> : <VolunteerDemoNotice />} />
        <Route path="/verify/:code" element={<CertificateVerifyPage />} />
        {/* The pitch deck and technical documentation: open to anyone while the admin has it on (its editor is below). */}
        <Route path="/docs" element={<DocsPage />} />
        <Route element={<VolunteerLayout />}>
          <Route path="/volunteer" element={<VolunteerProfilePage />} />
          <Route path="/volunteer/assignments" element={<VolunteerAssignmentsPage />} />
          <Route path="/volunteer/certificates" element={<VolunteerCertificatesPage />} />
        </Route>
        <Route element={<UserSideLayout />}>
          <Route path="/report" element={<ReportIssuePage />} />
          <Route path="/explore" element={<ExplorePage />} />
          <Route path="/explore/:siteId" element={<LakeRedirect />} />
          <Route path="/my-reports" element={<MyReportsRedirect />} />
        </Route>
        <Route element={<AtlasLayout />}>
          <Route path="/atlas" element={<AtlasPage />} />
        </Route>
        <Route element={<ProtectedLayout />}>
          {/* The field coordinator's map: their lakes and directions from where they are. */}
          <Route path="/map" element={<FieldMapPage />} />
          <Route path="/sites" element={<SitesRegisterPage />} />
          <Route path="/sites/:siteId" element={<SiteDetailsPage />} />
          <Route path="/compare/:siteId" element={<ComparePage />} />
          <Route path="/reviews" element={<Navigate to="/community" replace />} />
          <Route path="/community" element={<CommunityReportsPage />} />
          <Route path="/tasks" element={<TasksPage />} />
          <Route path="/actions" element={<ActionRedirect />} />
          <Route path="/actions/:taskId" element={<ActionRedirect />} />
          <Route path="/schedule" element={<Navigate to="/tasks" replace />} />
          <Route path="/budget" element={<BudgetPage />} />
          <Route path="/expenses" element={<Navigate to="/budget" replace />} />
          <Route path="/team" element={<TeamPage />} />
          <Route path="/volunteers" element={<VolunteersPage />} />
          <Route path="/documents" element={<DocumentsPage />} />
          <Route path="/docs/edit" element={<DocsEditorPage />} />
          {/* The progress report is a floating page now; old links open it over the Reports tab. */}
          <Route path="/reports" element={<Navigate to="/community?sheet=report" replace />} />
        </Route>
        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </Suspense>
  )
}

export default function App() {
  return (
    <LanguageProvider>
      <AppProvider>
        <AppRoutes />
      </AppProvider>
    </LanguageProvider>
  )
}
