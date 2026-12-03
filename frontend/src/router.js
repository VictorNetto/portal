import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from './stores/auth'
import LoginView from './views/LoginView.vue'
import HubView from './views/HubView.vue'
import VulnDetailView from './views/VulnDetailView.vue'
import UsersView from './views/UsersView.vue'
import ApiKeysView from './views/ApiKeysView.vue'
import BlueTeamIntegrationView from './views/BlueTeamIntegrationView.vue'
import AuditView from './views/AuditView.vue'
import ProfileView from './views/ProfileView.vue'
import TemplatesView from './views/TemplatesView.vue'
import ReportView from './views/ReportView.vue'
import DocsView from './views/DocsView.vue'
import BlueTeamInboxView from './views/BlueTeamInboxView.vue'
import BlueTeamVulnView from './views/BlueTeamVulnView.vue'
import DashboardsView from './views/DashboardsView.vue'
import DashboardView from './views/DashboardView.vue'
import DashboardEditView from './views/DashboardEditView.vue'
import TvView from './views/TvView.vue'
import { SECTIONS } from './blueTeamSections'

// D18: who builds and sees dashboards.
const DASH = ['admin', 'dashboard']

// Routes follow FRONTEND_SPEC §4.1.
const routes = [
  { path: '/login', name: 'login', component: LoginView, meta: { public: true } },
  { path: '/', redirect: '/hub' },
  { path: '/hub', name: 'hub', component: HubView },
  { path: '/vulnerabilities/new', name: 'vuln-new', component: VulnDetailView },
  { path: '/vulnerabilities/:id', name: 'vuln-detail', component: VulnDetailView },
  { path: '/users', name: 'users', component: UsersView, meta: { adminOnly: true } },
  { path: '/api-keys', name: 'api-keys', component: ApiKeysView, meta: { adminOnly: true } },
  { path: '/blue-team-integration', name: 'bt-integration', component: BlueTeamIntegrationView, meta: { adminOnly: true } },
  { path: '/reports/new', name: 'report-new', component: ReportView },
  { path: '/reports/:id', name: 'report-detail', component: ReportView },
  { path: '/reports/:rid/vulnerabilities/new', name: 'report-vuln-new', component: VulnDetailView },
  { path: '/profile', name: 'profile', component: ProfileView },
  { path: '/docs/:page?', name: 'docs', component: DocsView },
  { path: '/templates', name: 'templates', component: TemplatesView, meta: { roles: ['admin', 'write_all', 'write_restricted'] } },
  { path: '/audit-logs', name: 'audit', component: AuditView, meta: { roles: ['admin', 'auditor'] } },
  // D17: one page per section of the Blue Team's work; /blue-team opens the first.
  { path: '/blue-team', name: 'blue_team', redirect: SECTIONS[0].path },
  // Em andamento was one list before its tabs (Em correção | Em reteste): old links land on the first.
  { path: '/blue-team/in-progress', redirect: '/blue-team/fixing' },
  ...SECTIONS.map((s) => ({
    path: s.path, name: `blue-team-${s.key}`, component: BlueTeamInboxView, meta: { roles: ['blue_team'], section: s.key },
  })),
  { path: '/dashboards', name: 'dashboards', component: DashboardsView, meta: { roles: DASH } },
  { path: '/dashboards/new', name: 'dashboard-new', component: DashboardEditView, meta: { roles: DASH } },
  { path: '/dashboards/:id', name: 'dashboard', component: DashboardView, meta: { roles: DASH } },
  { path: '/dashboards/:id/edit', name: 'dashboard-edit', component: DashboardEditView, meta: { roles: DASH } },
  // A TV link (D18): no sign-in, no app shell.
  { path: '/tv/:token', name: 'tv', component: TvView, meta: { public: true, bare: true } },
  { path: '/blue-team/vulnerabilities/:id', name: 'blue-team-vuln', component: BlueTeamVulnView, meta: { roles: ['blue_team'] } },
]

// D17: a Blue Team account has its own pages and the profile, nothing else.
const BLUE_TEAM_ROUTES = ['blue_team', 'blue-team-vuln', 'profile', 'docs', ...SECTIONS.map((s) => `blue-team-${s.key}`)]
// D18: a dashboard account has the dashboards and the profile, nothing else.
const DASHBOARD_ROUTES = ['dashboards', 'dashboard-new', 'dashboard', 'dashboard-edit', 'profile', 'docs']
/** Where an account starts. */
export const homeOf = (user) =>
  user?.role === 'blue_team' ? '/blue-team' : user?.role === 'dashboard' ? '/dashboards' : '/hub'

const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach((to) => {
  if (to.meta.bare) return // a TV link: no account involved
  const auth = useAuthStore()
  if (!to.meta.public && !auth.isAuthenticated) return { name: 'login' }
  // First-login rule: until the password is changed, the profile page is the
  // only place the user can go.
  if (auth.isAuthenticated && auth.user?.must_change_password && to.name !== 'profile') {
    return { name: 'profile' }
  }
  if (auth.user?.role === 'blue_team' && !to.meta.public && !BLUE_TEAM_ROUTES.includes(to.name)) return { name: 'blue_team' }
  if (auth.user?.role === 'dashboard' && !to.meta.public && !DASHBOARD_ROUTES.includes(to.name)) return { name: 'dashboards' }
  if (to.name === 'login' && auth.isAuthenticated) return homeOf(auth.user)
  if (to.meta.adminOnly && auth.user?.role !== 'admin') return homeOf(auth.user)
  if (to.meta.roles && !to.meta.roles.includes(auth.user?.role)) return homeOf(auth.user)
})

export default router
