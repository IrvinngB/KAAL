<script setup lang="ts">
/**
 * K2 en 3D (relieve real, estilo topográfico).
 * three.js se carga recién al montar el componente, en un chunk aparte.
 * Sin WebGL (o si el relieve no carga) se muestra el slot `fallback`.
 */
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { K2SceneController, K2Variant } from '@/three/k2Scene'

const props = withDefaults(
  defineProps<{
    variant?: K2Variant
    /** Altitud del escalador en metros; null = sin punto. */
    altitude?: number | null
    /** Desplazamiento horizontal de la montaña (fracción del ancho). */
    shift?: number
    /** Permite girar la montaña arrastrando. */
    interactive?: boolean
    /** Muestra los nombres de campos sobre el relieve. */
    labels?: boolean
    label?: string
  }>(),
  { variant: 'mini', altitude: null, shift: 0, interactive: false, labels: true, label: 'Relieve 3D del K2' },
)

const emit = defineEmits<{ ready: []; fallback: [] }>()

const root = ref<HTMLDivElement | null>(null)
const canvas = ref<HTMLCanvasElement | null>(null)
const labelLayer = ref<HTMLDivElement | null>(null)
const status = ref<'loading' | 'ready' | 'failed'>('loading')

let ctrl: K2SceneController | null = null
let resizeObs: ResizeObserver | null = null
let interObs: IntersectionObserver | null = null
let onVisibility: (() => void) | null = null
let disposed = false
let inView = true

function webglAvailable(): boolean {
  try {
    const c = document.createElement('canvas')
    return !!c.getContext('webgl2')
  } catch {
    return false
  }
}

function syncActive() {
  ctrl?.setActive(inView && document.visibilityState === 'visible')
}

onMounted(async () => {
  if (!canvas.value || !root.value || !webglAvailable()) {
    status.value = 'failed'
    emit('fallback')
    return
  }
  try {
    const { createK2Scene } = await import('@/three/k2Scene')
    if (disposed) return
    const reducedMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
    ctrl = await createK2Scene(canvas.value, {
      variant: props.variant,
      shift: props.shift,
      altitude: props.altitude,
      reducedMotion,
      labelLayer: labelLayer.value ?? undefined,
    })
    if (disposed) {
      ctrl.dispose()
      ctrl = null
      return
    }
    const r = root.value.getBoundingClientRect()
    ctrl.resize(r.width, r.height)
    resizeObs = new ResizeObserver((entries) => {
      const box = entries[0]?.contentRect
      if (box) ctrl?.resize(box.width, box.height)
    })
    resizeObs.observe(root.value)
    interObs = new IntersectionObserver((entries) => {
      inView = entries.some((e) => e.isIntersecting)
      syncActive()
    })
    interObs.observe(root.value)
    onVisibility = syncActive
    document.addEventListener('visibilitychange', onVisibility)
    status.value = 'ready'
    emit('ready')
  } catch (err) {
    console.warn('[K2Mountain] sin relieve 3D:', err)
    status.value = 'failed'
    emit('fallback')
  }
})

onBeforeUnmount(() => {
  disposed = true
  resizeObs?.disconnect()
  interObs?.disconnect()
  if (onVisibility) document.removeEventListener('visibilitychange', onVisibility)
  ctrl?.dispose()
  ctrl = null
})

watch(
  () => props.altitude,
  (a) => ctrl?.setAltitude(a ?? null),
)
watch(
  () => props.shift,
  (s) => ctrl?.setShift(s),
)

// Arrastre para girar (solo variante interactiva)
let dragX: number | null = null
function onPointerDown(e: PointerEvent) {
  if (!props.interactive) return
  dragX = e.clientX
  ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
}
function onPointerMove(e: PointerEvent) {
  if (dragX == null || !root.value) return
  const dx = e.clientX - dragX
  dragX = e.clientX
  ctrl?.nudge((-dx / root.value.clientWidth) * Math.PI)
}
function onPointerUp() {
  dragX = null
}
</script>

<template>
  <div
    ref="root"
    class="relative w-full h-full overflow-hidden"
    :class="interactive && status === 'ready' ? 'cursor-grab active:cursor-grabbing touch-pan-y' : ''"
    role="img"
    :aria-label="label"
    @pointerdown="onPointerDown"
    @pointermove="onPointerMove"
    @pointerup="onPointerUp"
    @pointercancel="onPointerUp"
  >
    <canvas
      v-show="status !== 'failed'"
      ref="canvas"
      class="absolute inset-0 w-full h-full transition-opacity duration-1000"
      :class="status === 'ready' ? 'opacity-100' : 'opacity-0'"
    />
    <div v-show="labels" ref="labelLayer" class="absolute inset-0 pointer-events-none" aria-hidden="true" />
    <slot v-if="status === 'failed'" name="fallback" />
  </div>
</template>
