<script setup lang="ts">
import { ref } from 'vue'
import { Check, ChevronDown, ChevronRight, Laptop, Monitor, ArrowUpRight } from 'lucide-vue-next'
import { phone, link } from './phone'
import Dialog from './Dialog.vue'

defineProps<{ offline: boolean }>()
const shown = ref(false)
</script>

<template>
  <template v-if="phone">
    <button class="host-button row" :aria-label="'当前连接' + phone.name + '，切换电脑'" @click="shown = true">
      <span class="host-dot" :class="{ offline }"></span>{{ phone.name }}<ChevronDown :size="14" />
    </button>
    <Teleport to="body">
      <Dialog v-if="shown" title="连接电脑" @close="shown = false">
        <div class="host-list">
          <button class="setting current-host" @click="shown = false">
            <component :is="phone.id === 'laptop' ? Laptop : Monitor" />
            <span><strong>{{ phone.name }}</strong><small>{{ offline ? '连接已断开' : '正在使用' }}</small></span>
            <Check />
          </button>
          <a v-if="phone.dual" class="setting" href="zhiji://switch">
            <component :is="phone.id === 'laptop' ? Monitor : Laptop" />
            <span><strong>{{ phone.other }}</strong><small>切换到这台电脑</small></span>
            <ChevronRight />
          </a>
          <a v-if="phone.supportsLink" class="setting" :href="phone.independent ? 'zhiji://system' : 'zhiji://independent'">
            <span v-if="phone.independent"><strong>改用手机 Tailscale</strong><small>当前为独立连接 · {{ link.name }}</small></span>
            <span v-else><strong>使用独立连接</strong><small>可与 Clash 同时使用，首次需要登录授权</small></span>
            <ChevronRight />
          </a>
          <a v-if="!phone.independent" class="setting" href="zhiji://tailscale">
            <span><strong>打开手机 Tailscale</strong></span><ArrowUpRight />
          </a>
          <p v-if="phone.dual" class="muted small">切换只会更换连接。两台电脑的记录仍由你手动同步。</p>
        </div>
      </Dialog>
    </Teleport>
  </template>
</template>

<style scoped>
.host-button {
  min-height: 34px;
  padding: 0 10px;
  background: var(--tint);
  color: var(--teal);
  border-radius: 22px;
  white-space: nowrap;
  font-size: 13px;
  gap: 5px;
}
.host-dot { width: 6px; height: 6px; background: currentColor; border-radius: 50%; }
.host-dot.offline { background: var(--sun); }
.host-list .setting { min-height: 66px; padding: 12px 14px; }
.host-list .current-host { color: var(--teal); background: var(--tint); border-radius: 16px; border: 0; }
.host-list p { margin-top: 14px; }
@media (max-width: 359px) { .host-dot { display: none; } .host-button { padding: 0 7px; } }
</style>
