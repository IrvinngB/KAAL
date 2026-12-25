import { createRouter, createWebHistory } from 'vue-router'
import MainMenu from '@/views/MainMenu.vue'
import GameView from '@/views/GameView.vue'
import SummitView from '@/views/SummitView.vue'
import GameOver from '@/views/GameOver.vue'
import RoleSelection from '@/views/RoleSelection.vue'
import { useGameStore } from '@/stores/gameStore'
import GameGuide from '@/views/GameGuide.vue'

/** Al recargar no hay partida en memoria: se retoma la guardada, o se vuelve al menú. */
async function needsGame() {
  const game = useGameStore()
  const stored = localStorage.getItem('mors_session_id')
  if (!game.state && stored) await game.resumeGame(stored)
  return game.state ? true : '/'
}

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    { path: '/', name: 'home', component: MainMenu },
    { path: '/role-selection', name: 'role-selection', component: RoleSelection },
    { path: '/game', name: 'game', component: GameView, beforeEnter: needsGame },
    { path: '/summit', name: 'summit', component: SummitView, beforeEnter: needsGame },
    { path: '/gameover', name: 'gameover', component: GameOver, beforeEnter: needsGame },
    { path: '/guide', name: 'guide', component: GameGuide },
  ],
})

export default router