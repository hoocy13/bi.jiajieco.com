import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import DashboardLayout from '../layout/DashboardLayout.vue'

const Login = () => import('../views/data/Login.vue')
const Dashboard = () => import('../views/data/Dashboard.vue')
const SalesOverview = () => import('../views/data/SalesOverview.vue')
const Sales = () => import('../views/data/Sales.vue')
const ProductRank = () => import('../views/data/ProductRank.vue')
const BrandAnalysis = () => import('../views/data/BrandAnalysis.vue')
const BrandChannelAnalysis = () => import('../views/data/BrandChannelAnalysis.vue')
const ChannelAnalysis = () => import('../views/data/ChannelAnalysis.vue')
const CustomerAnalysis = () => import('../views/data/CustomerAnalysis.vue')
const SalesProfitAnalysis = () => import('../views/data/SalesProfitAnalysis.vue')
const InventoryOverview = () => import('../views/data/InventoryOverview.vue')
const InventoryDetail = () => import('../views/data/InventoryDetail.vue')
const InventoryValuation = () => import('../views/data/InventoryValuation.vue')
const InventoryTurnover = () => import('../views/data/InventoryTurnover.vue')
const SlowMoving = () => import('../views/data/SlowMoving.vue')
const BatchExpiryAnalysis = () => import('../views/data/BatchExpiryAnalysis.vue')
const InventoryHealth = () => import('../views/data/InventoryHealth.vue')
const BrandMonthlyArrivals = () => import('../views/data/BrandMonthlyArrivals.vue')
const BrandInventoryFlow = () => import('../views/data/BrandInventoryFlow.vue')
const ReservationAnalysis = () => import('../views/data/ReservationAnalysis.vue')
const AiDecisionCenter = () => import('../views/data/AiDecisionCenter.vue')
const ModelSettings = () => import('../views/data/ModelSettings.vue')
const SmartQuery = () => import('../views/data/SmartQuery.vue')
const AnalysisWorkspace = () => import('../views/data/AnalysisWorkspace.vue')
const MonthlyOperatingReport = () => import('../views/data/MonthlyOperatingReport.vue')
const MonthlyReportManagement = () => import('../views/data/MonthlyReportManagement.vue')
const Users = () => import('../views/data/Users.vue')
const Roles = () => import('../views/data/Roles.vue')
const Register = () => import('../views/data/Register.vue')
const PendingAccess = () => import('../views/data/PendingAccess.vue')
const Announcements = () => import('../views/data/Announcements.vue')

const routes = [
  { path: '/christmas-vote', component: () => import('../views/data/ChristmasVote.vue'), meta: { public: true, title: '圣诞照片投票' } },
  { path: '/', redirect: '/dashboard' },
  { path: '/login', component: Login, meta: { public: true } },
  { path: '/register', component: Register, meta: { public: true } },
  { path: '/pending-access', component: PendingAccess },
  { path: '/events/:token', component: () => import('../views/data/PublicAnnualEvent.vue'), meta: { public: true, title: '年会赛事观赛' } },
  { path: '/annual-match/screen', redirect: '/annual-match' },
  {
    path: '/',
    component: DashboardLayout,
    children: [
      { path: 'dashboard', component: Dashboard, meta: { title: '经营总览', permission: 'dashboard.view' } },
      { path: 'annual-match', component: () => import('../views/data/AnnualMatch.vue'), meta: { title: '年会赛事', permission: 'system.users.manage' } },
      { path: 'tools/christmas-admin', component: () => import('../views/data/ChristmasAdmin.vue'), meta: { title: '圣诞投票管理', permission: 'system.users.manage' } },
      { path: 'group-buy', component: () => import('../views/data/GroupBuyManagement.vue'), meta: { title: '团购管理', permission: 'group_buy.manage' } },
      { path: 'group-buy/jd', redirect: '/group-buy/online' },
      { path: 'group-buy/online', component: () => import('../views/data/OnlineOrders.vue'), meta: { title: '线上 · 采购订单', permission: 'group_buy.manage' } },
      { path: 'group-buy/online/inbound', component: () => import('../views/data/OnlineOrders.vue'), meta: { title: '线上 · 采购入库关联', permission: 'group_buy.manage' } },
      { path: 'group-buy/inbound', component: () => import('../views/data/GroupBuyInbound.vue'), meta: { title: '采购入库关联', permission: 'group_buy.manage' } },
      { path: 'reports/monthly', component: MonthlyOperatingReport, meta: { title: '经营月报', permission: 'report.monthly.view' } },
      { path: 'reports/monthly-management', component: MonthlyReportManagement, meta: { title: '月报管理', permission: 'report.monthly.manage' } },
      { path: 'ai/decisions', component: AiDecisionCenter, meta: { title: '智能洞察', permission: 'ai.decision.view' } },
      { path: 'ai/query', component: SmartQuery, meta: { title: '智能问数', permissionsAny: ['ai.text_to_sql.use', 'ai.assistant.use'] } },
      { path: 'ai/analysis', component: AnalysisWorkspace, meta: { title: '分析工作台', permission: 'ai.decision.view' } },
      { path: 'tools/document-recognition', component: () => import('../views/data/DocumentRecognition.vue'), meta: { title: '文档识别', permission: 'dashboard.view' } },
      { path: 'ai/text-to-sql', redirect: '/ai/query?mode=query' },
      { path: 'ai/assistant', redirect: '/ai/query?mode=assistant' },
      { path: 'sales', redirect: '/sales/overview' },
      { path: 'sales/overview', component: SalesOverview, meta: { title: '销售概览', permission: 'sales.view' } },
      { path: 'sales/detail', component: Sales, meta: { title: '销售明细', permission: 'sales.view' } },
      { path: 'sales/product-rank', component: ProductRank, meta: { title: '商品销售排行', permission: 'sales.view' } },
      { path: 'sales/brand-analysis', component: BrandAnalysis, meta: { title: '品牌销售分析', permission: 'sales.view' } },
      { path: 'sales/brand-analysis/:brand', component: BrandChannelAnalysis, meta: { title: '品牌销售分析', permission: 'sales.view' } },
      { path: 'sales/channel-analysis', component: ChannelAnalysis, meta: { title: '渠道分析', permission: 'sales.view' } },
      { path: 'sales/customer-analysis', component: CustomerAnalysis, meta: { title: '客户分析', permission: 'sales.view' } },
      { path: 'finance/overview', component: () => import('../views/data/FinanceOverview.vue'), meta: { title: '库存估值与预估毛利', permissionsAny: ['inventory.view', 'sales.profit.view'] } },
      { path: 'sales/profit-analysis', component: SalesProfitAnalysis, meta: { title: '销售毛利与价格分析', permission: 'sales.profit.view' } },
                    { path: 'inventory', redirect: '/inventory/overview' },
      { path: 'inventory/overview', component: InventoryOverview, meta: { title: '库存概览', permission: 'inventory.view' } },
      { path: 'inventory/watches', component: () => import('../views/data/InventoryWatch.vue'), meta: { title: '库存关注', permissionsAny: ['sales.view', 'inventory.view'] } },
      { path: 'inventory/detail', component: InventoryDetail, meta: { title: '库存明细', permission: 'inventory.view' } },
      { path: 'inventory/valuation', component: InventoryValuation, meta: { title: '库存价格估算', permission: 'inventory.view' } },
      { path: 'inventory/brand-arrivals', component: BrandMonthlyArrivals, meta: { title: '采购入库分析', permission: 'inventory.view' } },
      { path: 'inventory/brand-inventory-flow', component: BrandInventoryFlow, meta: { title: '品牌进销存', permission: 'inventory.view' } },
      { path: 'inventory/reservations', component: ReservationAnalysis, meta: { title: '预留单分析', permission: 'inventory.view' } },
      { path: 'inventory/turnover', component: InventoryTurnover, meta: { title: '品牌周转', permission: 'inventory.view' } },
      { path: 'inventory/slow-moving', component: SlowMoving, meta: { title: '滞销分析', permission: 'inventory.view' } },
      { path: 'inventory/batch-expiry', component: BatchExpiryAnalysis, meta: { title: '批次效期分析', permission: 'inventory.view' } },
      { path: 'inventory/health', component: InventoryHealth, meta: { title: '库存健康度', permission: 'inventory.view' } },
      { path: 'users', component: Users, meta: { title: '账号权限', permission: 'system.users.manage' } },
      { path: 'roles', component: Roles, meta: { title: '角色管理', permission: 'system.roles.manage' } },
      { path: 'model-settings', component: ModelSettings, meta: { title: '模型设置', permission: 'system.models.manage' } },
      { path: 'announcements', component: Announcements, meta: { title: '系统公告', permission: 'system.announcements.manage' } },
    ],
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  if (!to.meta.public && !auth.isAuthenticated) {
    return '/login'
  }
  if (to.path === '/login' && auth.isAuthenticated) {
    return '/dashboard'
  }
  if (to.meta.public) return true
  if (auth.isAuthenticated && !auth.profileLoaded) await auth.loadProfile()
  if (to.meta.permission && !auth.hasPermission(to.meta.permission)) {
    return '/pending-access'
  }
  if (to.meta.permissionsAny && !to.meta.permissionsAny.some(permission => auth.hasPermission(permission))) {
    return '/pending-access'
  }
  return true
})

export default router




