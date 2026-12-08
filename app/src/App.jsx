import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes, useLocation, useParams } from 'react-router-dom'
import { AppLayout } from './components/layout/AppLayout'
import { PublicLayout } from './components/layout/PublicLayout'
import { PageSkeleton } from './components/ui/PageSkeleton'
import { homePathFor } from './constants/roles'
import { AppProvider } from './context/AppContext'
import { useApp } from './hooks/useApp'
import { LandingPage } from './pages/LandingPage'
import { LoginPage } from './pages/LoginPage'

function page(loader, name) {
  return lazy(() => loader().then((module) => ({ default: module[name] })))
}

const RegisterPage = page(() => import('./pages/RegisterPage'), 'RegisterPage')
const ReportIssuePage = page(() => import('./pages/ReportIssuePage'), 'ReportIssuePage')
const ExplorePage = page(() => import('./pages/ExplorePage'), 'ExplorePage')
const CommunityReportsPage = page(() => import('./pages/CommunityReportsPage'), 'CommunityReportsPage')
const ComparePage = page(() => import('./pages/ComparePage'), 'ComparePage')
const SitesRegisterPage = page(() => import('./pages/SitesRegisterPage'), 'SitesRegisterPage')
const SiteDetailsPage = page(() => import('./pages/SiteDetailsPage'), 'SiteDetailsPage')
const TasksPage = page(() => import('./pages/TasksPage'), 'TasksPage')
const BudgetPage = page(() => import('./pages/BudgetPage'), 'BudgetPage')
const TeamPage = page(() => import('./pages/TeamPage'), 'TeamPage')
const FieldMapPage = page(() => import('./pages/FieldMapPage'), 'FieldMapPage')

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

function ProtectedLayout() {
  const { role } = useApp()
  return role ? <AppLayout /> : <Navigate to="/login" replace />
}

/** The community pages are open to everyone without an account; signed-in staff stay in their workspace. */
function UserSideLayout() {
  const { role } = useApp()
  return role?.staff ? <Navigate to={homePathFor(role.id)} replace /> : <PublicLayout />
}

function AppRoutes() {
  const { role } = useApp()

  return (
    <Suspense fallback={<PageSkeleton />}>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route element={<UserSideLayout />}>
          <Route path="/report" element={<ReportIssuePage />} />
          <Route path="/explore" element={<ExplorePage />} />
          <Route path="/explore/:siteId" element={<LakeRedirect />} />
          <Route path="/my-reports" element={<MyReportsRedirect />} />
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
          {/* The progress report is a floating page now; old links open it over the Reports tab. */}
          <Route path="/reports" element={<Navigate to="/community?sheet=report" replace />} />
        </Route>
        <Route path="*" element={<Navigate to={role ? homePathFor(role.id) : '/login'} replace />} />
      </Routes>
    </Suspense>
  )
}

export default function App() {
  return (
    <AppProvider>
      <AppRoutes />
    </AppProvider>
  )
}
