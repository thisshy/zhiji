<template>
  <div class="landscape" aria-hidden="true"></div>
</template>
<style>
.landscape {
  position: absolute;
  inset: 0;
  z-index: -2;
  pointer-events: none;
  background: url('./art/dawn.webp') 100% 50% / cover no-repeat;
}
[data-theme='dark'] .landscape {
  background-image: url('./art/night.webp');
}
</style>
