<script setup lang="ts">
import { RotateCw, ArrowUpRight, Laptop, Monitor } from 'lucide-vue-next'
import { phone, link } from './phone'
import ZhiMark from './ZhiMark.vue'
import Landscape from './Landscape.vue'
defineProps<{ busy: boolean; error: string }>()
defineEmits<{ retry: [] }>()
</script>
<template>
  <div class="entry" :class="{ 'entry-ready': error }" :aria-busy="busy">
    <Landscape v-if="error" />
    <section class="enter" :class="{ panel: error }">
      <div class="join-mark" aria-hidden="true">
        <ZhiMark />
      </div>
      <h1>知己</h1>
      <template v-if="phone">
        <div class="entry-host">
          <component :is="phone.id === 'laptop' ? Laptop : Monitor" :size="16" />
          {{ phone.independent ? '独立连接 · ' + phone.name : error ? phone.name + ' 未连接' : '正在连接' + phone.name }}
        </div>
        <template v-if="error">
          <p role="alert">{{ error }}</p>
          <template v-if="phone.independent">
            <a v-if="link.state === 'login'" class="solid vpn-launch" href="zhiji://login">
              去浏览器登录 <ArrowUpRight :size="17" />
            </a>
            <div v-else-if="link.state === 'connecting'" class="ripples" aria-label="正在连接"><i /><i /><i /></div>
            <strong v-else-if="link.name" class="node-name">{{ link.name }}</strong>
          </template>
          <a v-else-if="phone.supportsLink" class="solid vpn-launch" href="zhiji://independent">
            使用独立连接
          </a>
          <div class="row spread retry-row">
            <button class="text-link" @click="$emit('retry')"><RotateCw :size="15" />重新连接</button>
            <a v-if="phone.dual" class="text-link" href="zhiji://switch">切换到{{ phone.other }}</a>
          </div>
          <a v-if="phone.independent" class="text-link mode-toggle" href="zhiji://system">改用手机 Tailscale</a>
          <a v-else class="text-link mode-toggle" href="zhiji://tailscale">打开手机 Tailscale <ArrowUpRight :size="14" /></a>
        </template>
        <div v-else role="status" class="ripples" aria-label="正在连接"><i /><i /><i /></div>
      </template>
      <template v-else-if="error"
        ><p role="alert">{{ error }}</p>
        <button class="solid" @click="$emit('retry')"><RotateCw :size="17" />重试</button></template
      >
      <div v-else role="status" class="ripples" aria-label="正在打开知己"><i /><i /><i /></div>
    </section>
  </div>
</template>
<style>
.entry {
  position: relative;
  isolation: isolate;
  overflow: hidden;
  background: radial-gradient(ellipse at center, var(--tint), var(--page) 64%);
}
.entry .landscape {
  background-position: 78% center;
  animation: arrive 0.55s var(--drift);
}
.entry.entry-ready:before {
  content: '';
  position: absolute;
  inset: 0;
  z-index: -1;
  background: linear-gradient(140deg, #e6f6ed28, #1a4b4717);
}
.entry .enter.panel {
  border-radius: 30px;
  padding: 36px 32px 32px;
  background: color-mix(in srgb, var(--surface) 89%, transparent);
  box-shadow:
    0 30px 90px #122c3826,
    inset 0 1px 0 #ffffff42;
  backdrop-filter: blur(24px) saturate(1.24);
  border: 1px solid color-mix(in srgb, var(--surface) 55%, transparent);
  animation: arrive 0.5s var(--drift);
}
.entry .enter h1 {
  letter-spacing: 0.15em;
  text-indent: 0.15em;
  margin: 13px 0 20px;
  font-size: 28px;
}
.entry-host, .vpn-launch {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
}
.entry-host { font-size: 14px; color: var(--teal); margin: 0 auto 12px; }
.entry .enter .vpn-launch { margin: 0; background: var(--teal); color: var(--on-accent); }
.entry .mode-toggle {
  display: flex;
  align-items: center;
  justify-content: center;
  margin: 12px auto -8px;
  padding-top: 10px;
  border-top: 1px solid var(--line);
  font-size: 13px;
  min-height: 44px;
  color: var(--fade);
}
.entry .node-name { display: block; background: var(--tint); border-radius: 14px; padding: 11px 6px; font-size: 15px; color: var(--teal); user-select: text; }
.entry .retry-row { gap: 12px; margin: 12px auto -8px; justify-content: space-evenly; flex-wrap: wrap; }
.retry-row .text-link { font-size: 14px; min-height: 44px; }
.entry .enter h2 {
  font-size: 18px;
  font-weight: 550;
}
.entry .enter p {
  font-size: 14px;
  max-width: 27em;
  text-wrap: balance;
  line-height: 1.8;
  color: var(--fade);
  margin: 8px auto 23px;
}
.entry .enter .solid {
  min-height: 48px;
  border-radius: 16px;
}
.ripples {
  display: flex;
  gap: 5px;
  justify-content: center;
}
.ripples i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--teal);
  animation: float-dot 1.25s ease-in-out infinite;
}
.ripples i:nth-child(2) {
  animation-delay: 0.12s;
}
.ripples i:nth-child(3) {
  animation-delay: 0.24s;
}
@keyframes float-dot {
  0%,
  100% {
    transform: translateY(0);
    opacity: 0.38;
  }
  45% {
    transform: translateY(-6px);
    opacity: 1;
  }
}
@media (max-width: 440px) {
  .entry .enter.panel {
    padding: 28px 21px 24px;
  }
  .entry .landscape {
    background-position: 86% center;
  }
}
@media (max-height: 540px) {
  .entry .enter.panel {
    padding: 15px 22px 20px;
  }
  .entry-ready .join-mark {
    display: none;
  }
  .entry .enter h1 {
    margin: 2px 0 8px;
  }
}
</style>
