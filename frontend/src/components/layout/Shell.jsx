import { useEffect } from 'react'
import { A11yProvider } from '../accessibility/A11yContext.jsx'
import { useAuth } from '../auth/AuthContext.jsx'
import Login from '../auth/Login.jsx'
import StudentWorkspace from '../student/StudentWorkspace.jsx'
import TeacherDashboard from '../teacher/TeacherDashboard.jsx'
import ReviewerDashboard from '../reviewer/ReviewerDashboard.jsx'
import AdminDashboard from '../admin/AdminDashboard.jsx'
import useHashRoute from '../../hooks/useHashRoute.js'

const ROLE_LABEL = { student: 'Student', teacher: 'Teacher', reviewer: 'Accessibility reviewer', admin: 'Administrator' }
const VIEWS = { student: StudentWorkspace, teacher: TeacherDashboard, reviewer: ReviewerDashboard, admin: AdminDashboard }

// Route guard. The server enforces permissions on every API call; this only keeps people on screens that suit their role.
function RoleRoute({ user, route, go }) {
  useEffect(() => { if (route.role !== user.role) go(user.role, '', true) }, [route.role, user.role, go])
  if (route.role !== user.role) return null
  const View = VIEWS[user.role]
  return <View route={route} go={go} />
}

function Authed() {
  const { user, logout } = useAuth()
  const [route, go] = useHashRoute()
  return <>
    <a className="skip-link" href="#main">Skip to main content</a>
    <div className="account-bar">
      <span className="brand-mark">InclusiveSTEM AI</span><span className="muted"> · Learn STEM your way.</span>
      <span className="account-who">Signed in as <b>{user.display_name}</b> ({ROLE_LABEL[user.role]}){user.is_demo && <span className="tag warn">demo account</span>}</span>
      <button className="ghost" onClick={logout}>Sign out</button>
    </div>
    <RoleRoute user={user} route={route} go={go} />
  </>
}

export default function Shell() {
  const { user, loading } = useAuth()
  useEffect(() => { document.title = 'InclusiveSTEM AI: Learn STEM your way.' }, [])
  if (loading) return <main id="main"><p role="status"><span className="spinner" /> Loading…</p></main>
  return <A11yProvider key={user?.id ?? 'anon'}>{user ? <Authed /> : <Login />}</A11yProvider>
}
