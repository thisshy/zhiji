<script setup lang="ts">
import type { Scene } from './home'

defineProps<{ scene: Scene }>()
</script>

<template>
  <div aria-hidden="true" class="time-landscape">
    <div class="panorama">
      <Transition name="sky-shift">
        <div :key="scene" class="painting" :data-scene="scene">
          <i v-if="scene === 'dawn'" class="mist" />
          <i v-if="scene === 'night'" class="starlight" />
          <i class="rippling" />
        </div>
      </Transition>
    </div>
  </div>
</template>

<style scoped>
.time-landscape, .painting { position: absolute; inset: 0; overflow: hidden; pointer-events: none; }
.time-landscape { container-type: size; }
.panorama {
  position: absolute;
  width: max(100%, 225cqh);
  aspect-ratio: 2.25;
  top: 50%;
  right: 0;
  translate: 0 -50%;
  transform-origin: right center;
}
.painting { background: center / cover no-repeat; }
@media (max-width: 540px) {
  .hero .panorama { width: max(100%, 166.5cqh); top: 63%; }
}
.painting[data-scene="dawn"] { background-image: url('./art/dawn.webp'); }
.painting[data-scene="day"] { background-image: url('./art/day.webp'); }
.painting[data-scene="dusk"] { background-image: url('./art/dusk.webp'); }
.painting[data-scene="night"] { background-image: url('./art/night.webp'); }
.sky-shift-enter-active { transition: opacity 1.2s ease; }
.sky-shift-leave-active { transition: opacity .15s linear 1.05s; }
.sky-shift-enter-from { opacity: 0; }
.sky-shift-leave-to { opacity: 0.01; }
i { position: absolute; display: none; }
[data-motion="full"] i { display: block; }
.mist {
  inset: 42% 18% 20% 30%;
  background: radial-gradient(ellipse closest-side, #fff9eab3, transparent);
  animation: drift-mist 19s ease-in-out infinite alternate;
}
.starlight {
  inset: 0 0 62% 46%;
  background:
    radial-gradient(circle at 27% 25%, #fffbe5 0.7px, #fff1ca42 1.6px, transparent 5px),
    radial-gradient(circle at 55% 56%, #fffdea 1px, #fff2c457 2px, transparent 7px),
    radial-gradient(circle at 76% 17%, #cbeeff 0.9px, #c3faff56 1.6px, transparent 4px);
  animation: glimmer 4.5s ease-in-out infinite alternate;
}
.starlight::after { content: ''; position: absolute; inset: 5% 15% 6% 4%; background: inherit; animation: glimmer 2.7s ease-in-out infinite alternate-reverse; }
.rippling {
  left: 52%; top: 77%; width: 17%; height: 23%;
  background: repeating-linear-gradient(176deg, transparent 0 5%, #fff6d6cc 5.6%, transparent 7% 16%);
  mask-image: radial-gradient(ellipse, #0009, transparent 69%);
  animation: lake 5.7s ease-in-out infinite alternate;
}
.rippling::before { content: ''; position: absolute; inset: 14% 19%; background: inherit; animation: lake 3.6s ease-in-out infinite alternate-reverse; }
@keyframes lake { from { transform: translate3d(-4%, -3%, 0) scaleX(.81); opacity: .26; } to { transform: translate3d(7%, 4%, 0); opacity: .87; } }
@keyframes glimmer { from { opacity: .23; } to { opacity: 1; } }
@keyframes drift-mist { from { transform: translateX(-9%); opacity: .35; } to { transform: translateX(9%); opacity: .8; } }
</style>
