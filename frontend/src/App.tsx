import type { ReactElement } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'

import { useAuth } from './auth'
import SignInLoader from './components/SignInLoader'
import { GlobalProgress } from './components/ui'
import Shell from './layout/Shell'
import { AdminControls, AdminPolicies, AdminSources, AdminUsers } from './pages/Admin'
import Ask from './pages/Ask'
import CircularDetail from './pages/CircularDetail'
import Circulars from './pages/Circulars'
import Dashboard from './pages/Dashboard'
import Gaps from './pages/Gaps'
import Login from './pages/Login'
import Mapping from './pages/Mapping'
import Policies from './pages/Policies'
import PolicyUpdates from './pages/PolicyUpdates'
import Review from './pages/Review'
import Tasks from './pages/Tasks'
import Upload from './pages/Upload'

export default function App() {
  return (
    <>
      <GlobalProgress />
      <AppRoutes />
    </>
  )
}

/** Full-screen page shown while we find out whether you are signed in (so the login page never flashes). */
function AppLoading() {
  return (
    <div className="sl-screen">
      <div className="sl-page">
        <SignInLoader title="Hexa Guard" steps={['Checking your session…', 'Loading your workspace…']} />
      </div>
    </div>
  )
}

function AppRoutes() {
  const { user, loading, signedIn } = useAuth()
  if (loading) return <AppLoading />
  if (!signedIn) {
    return (
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    )
  }
  if (!user) return <AppLoading />
  const home = user.role === 'employee' ? '/tasks' : user.role === 'admin' ? '/admin/users' : '/dashboard'
  const co = user.role === 'compliance_officer'
  const only = (ok: boolean, el: ReactElement) => (ok ? el : <Navigate to={home} replace />)
  return (
    <Routes>
      <Route path="/login" element={<Navigate to={home} replace />} />
      <Route element={<Shell />}>
        <Route index element={<Navigate to={home} replace />} />
        <Route path="/dashboard" element={only(co, <Dashboard />)} />
        <Route path="/circulars" element={only(co, <Circulars />)} />
        <Route path="/circulars/:id" element={only(co, <CircularDetail />)} />
        <Route path="/obligations/:id" element={only(co, <Mapping />)} />
        <Route path="/upload" element={only(co, <Upload />)} />
        <Route path="/review" element={only(co, <Review />)} />
        <Route path="/gaps" element={only(co, <Gaps />)} />
        <Route path="/policy-updates" element={only(co, <PolicyUpdates />)} />
        <Route path="/ask" element={<Ask />} />
        <Route path="/tasks" element={only(user.role === 'employee', <Tasks />)} />
        <Route path="/policies" element={<Policies />} />
        <Route path="/admin/users" element={only(user.role === 'admin', <AdminUsers />)} />
        <Route path="/admin/policies" element={only(user.role === 'admin', <AdminPolicies />)} />
        <Route path="/admin/controls" element={only(user.role === 'admin', <AdminControls />)} />
        <Route path="/admin/sources" element={only(user.role === 'admin', <AdminSources />)} />
        <Route path="*" element={<Navigate to={home} replace />} />
      </Route>
    </Routes>
  )
}
