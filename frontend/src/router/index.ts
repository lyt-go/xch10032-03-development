import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'
import HydrologyDashboard from '@/views/HydrologyDashboard.vue'
import EquipmentHandoverBoard from '@/views/EquipmentHandoverBoard.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/dashboard', name: 'dashboard', component: HydrologyDashboard },
    { path: '/handover-board', name: 'handover-board', component: EquipmentHandoverBoard },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
