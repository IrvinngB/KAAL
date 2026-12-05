<script setup lang="ts">
import { useGameStore } from '@/stores/gameStore'
import { useGameLoop } from '@/composables/useGameLoop'
import { useRouter } from 'vue-router'
import KaalSymbol from '@/components/brand/KaalSymbol.vue'
import K2Mountain from '@/components/terrain/K2Mountain.vue'
import { onBeforeUnmount, onMounted, ref } from 'vue'

const game = useGameStore()
const { startOrResume } = useGameLoop()
const router = useRouter()

// Respaldo si no hay WebGL: foto (docs/brief-imagenes.md → "menu-k2") o fondo liso.
const heroImage = '/images/menu-k2.jpg'

// En pantallas anchas la montaña se corre a la derecha para dejarle la izquierda al texto.
const shift = ref(0)
function updateShift() {
  const w = window.innerWidth
  shift.value = w >= 1024 ? 0.22 : w >= 640 ? 0.12 : 0
}
onMounted(() => {
  updateShift()
  window.addEventListener('resize', updateShift)
})
onBeforeUnmount(() => window.removeEventListener('resize', updateShift))

// Nieve: posiciones fijas por partícula (no se recalculan en cada render)
const flakes = Array.from({ length: 36 }, () => ({
  left: `${Math.random() * 100}%`,
  delay: `${Math.random() * 10}s`,
  duration: `${8 + Math.random() * 14}s`,
  size: `${Math.random() * 2 + 1}px`,
  opacity: Math.random() * 0.5 + 0.2,
}))

function onStart() {
  router.push('/role-selection')
}

async function onContinue() {
  await startOrResume()
  if (game.sessionId) router.push('/game')
}
</script>

<template>
  <div class="relative min-h-screen overflow-hidden bg-abyss text-snow">
    <!-- K2 en 3D (relieve real) + velo para que el texto siempre se lea -->
    <div class="absolute inset-0 max-sm:top-[18vh] max-sm:opacity-60" aria-hidden="true">
      <K2Mountain variant="hero" :shift="shift" :labels="shift > 0" label="Relieve 3D del K2 con la ruta Abruzzi">
        <template #fallback>
          <div
            class="absolute inset-0 bg-cover bg-[position:70%_center]"
            :style="{ backgroundImage: `url(${heroImage})` }"
          />
        </template>
      </K2Mountain>
    </div>
    <div class="absolute inset-0 pointer-events-none bg-gradient-to-r from-abyss via-abyss/60 via-35% to-transparent" aria-hidden="true" />
    <div class="absolute inset-0 pointer-events-none bg-gradient-to-t from-abyss via-transparent via-30% to-abyss/50" aria-hidden="true" />

    <!-- Nieve -->
    <div class="absolute inset-0 overflow-hidden pointer-events-none" aria-hidden="true">
      <div
        v-for="(f, i) in flakes"
        :key="i"
        class="snow-particle"
        :style="{
          left: f.left,
          animationDelay: f.delay,
          animationDuration: f.duration,
          width: f.size,
          height: f.size,
          opacity: f.opacity,
        }"
      />
    </div>

    <main class="relative z-10 min-h-screen flex flex-col justify-between gap-12 px-6 py-8 md:px-16 md:py-12 max-w-6xl">
      <!-- Encabezado tipo ficha de expedición -->
      <header class="flex items-center justify-between font-mono text-[11px] uppercase tracking-[0.2em] text-ice">
        <span>Expedición K2 · Karakórum</span>
        <span class="hidden sm:inline">35°52′57″N · 76°30′48″E</span>
      </header>

      <section class="flex flex-col gap-8 animate-fade-in">
        <div class="flex items-center gap-4 md:gap-6">
          <KaalSymbol :size="88" class="w-16 h-16 md:w-[88px] md:h-[88px]" label="Símbolo de KAAL" />
          <h1 class="font-display font-extrabold leading-[0.82] tracking-[0.02em] text-[clamp(5.5rem,16vw,10.5rem)]">
            KAAL
          </h1>
        </div>

        <div class="flex flex-col gap-3 max-w-lg">
          <p class="font-mono text-xs md:text-sm uppercase tracking-[0.28em] text-ice">
            Ma mardina <span class="text-ice/60">· म मर्दिन ·</span> <span class="text-signal">No moriré</span>
          </p>
          <p class="text-ice text-base leading-relaxed">
            Roguelike de supervivencia por turnos. Ocho mil seiscientos once metros, una mochila y la montaña en contra.
          </p>
        </div>

        <nav class="flex flex-col sm:flex-row sm:items-center gap-3 max-w-xl" aria-label="Menú principal">
          <button class="btn-primary sm:min-w-[13rem] py-4" @click="onContinue">
            Continuar
          </button>
          <button class="btn-secondary sm:min-w-[13rem] py-4" @click="onStart">
            Nueva expedición
          </button>
          <button
            class="font-mono text-xs uppercase tracking-[0.18em] text-ice hover:text-snow underline-offset-4 hover:underline py-3 px-2 transition-colors"
            @click="router.push('/guide')"
          >
            Guía de supervivencia
          </button>
        </nav>
      </section>

      <!-- Regla de altitud: la meta del juego -->
      <footer class="flex flex-col gap-3 font-mono text-[11px] uppercase tracking-[0.2em] text-ice/80">
        <div class="relative h-px bg-line max-w-xl">
          <span class="absolute left-0 -top-1 h-2 w-px bg-ice/60" />
          <span class="absolute left-[78%] -top-1.5 h-3 w-px bg-death-zone" />
          <span class="absolute right-0 -top-2 h-4 w-0.5 bg-signal" />
        </div>
        <div class="flex justify-between max-w-xl">
          <span>5200 m · Campo base</span>
          <span class="hidden sm:inline text-danger/90">8000 m · Zona de la muerte</span>
          <span class="text-snow">8611 m</span>
        </div>
        <p class="normal-case tracking-normal text-[10px] text-ice/50">
          Relieve: Copernicus DEM GLO-30 © DLR e.V. / Airbus DS, provisto por la UE y la ESA.
        </p>
      </footer>
    </main>
  </div>
</template>
