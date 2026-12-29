<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { Check, RefreshCw, Smartphone } from 'lucide-vue-next'
import { api } from './model'

type Client = { id: string; name: string; ip: string }
const approved = ref<Client | null>(null)
const clients = ref<Client[]>([])
const busy = ref(false)
const message = ref('')
const confirming = ref('')
async function update(node?: string) {
  if (busy.value) return
  busy.value = true
  message.value = ''
  confirming.value = ''
  try {
    if (node !== undefined) await api('mobile-client', { node })
    const data = await api<{ approved: Client | null; candidates: Client[] }>('mobile-client')
    approved.value = data.approved
    clients.value = data.candidates
  } catch (e) {
    message.value = e instanceof Error ? e.message : '请检查 Tailscale 后刷新。'
  } finally { busy.value = false }
}
onMounted(() => update())
</script>

<template>
  <section class="app-access">
    <div class="row spread">
      <strong class="row"><Smartphone :size="17" />安卓独立连接</strong>
      <button v-if="!approved" class="text-link" :disabled="busy" @click="update()">
        <RefreshCw :size="14" />{{ busy ? '查找中…' : '刷新设备' }}
      </button>
    </div>
    <p v-if="message" role="alert">{{ message }}</p>
    <template v-if="approved">
      <div class="setting">
        <Check :size="19" />
        <span><strong>{{ approved.name }}</strong><small>已允许 · {{ approved.ip }}</small></span>
        <button class="text-link" :disabled="busy" @click="update('')">解除授权</button>
      </div>
    </template>
    <template v-else>
      <p class="muted">手机使用其他 VPN 时，打开知己的「独立连接」，登录相同的 Tailscale 账号。刷新后，核对手机上显示的设备名。</p>
      <div v-for="client in clients" :key="client.id" class="setting">
        <span><strong>{{ client.name }}</strong><small>{{ client.ip }}</small></span>
        <button class="text-link" :disabled="busy" @click="confirming = client.id">允许</button>
      </div>
      <div v-if="confirming" class="confirm-client">
        <p>确认设备名与手机一致后，该设备就能访问本机记录并发送消息。</p>
        <div class="row">
          <button class="text-link" @click="confirming = ''">取消</button>
          <button class="solid" @click="update(confirming)">确认允许 {{ clients.find(c => c.id === confirming)?.name.slice(-8) }}</button>
        </div>
      </div>
      <p v-if="!busy && !message && !clients.length" class="small muted">暂未发现已登录的知己客户端。</p>
    </template>
  </section>
</template>

<style scoped>
.app-access { border-block: 1px solid var(--line); padding: 16px 0; margin: 10px 0 20px; }
.app-access p { font-size: 14px; margin: 10px 0 0; line-height: 1.65; }
.app-access .setting { border: 0; padding: 12px 0 0; }
.app-access .row { gap: 8px; }
.app-access .text-link { white-space: nowrap; font-size: 14px; }
.confirm-client { background: var(--tint); border-radius: 14px; padding: 4px 14px 12px; margin-top: 10px; }
.confirm-client .row { justify-content: flex-end; gap: 14px; margin-top: 10px; }
</style>
