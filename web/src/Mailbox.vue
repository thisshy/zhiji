<script setup lang="ts">
import { Mail, MailOpen, ChevronRight } from 'lucide-vue-next'
import { label, type Letter } from './model'
defineProps<{ letters: Letter[]; enabled: boolean; home?: boolean }>()
defineEmits<{ read: [id: string] }>()
</script>
<template>
  <section class="letters" :class="{ delivered: home }">
    <div v-if="!letters.length" class="envelope unread-empty">
      <div class="paper-stamp"><Mail :size="24" /></div>
      <h2>{{ enabled ? '等有值得写下的变化，再寄给你。' : '已经暂停来信' }}</h2>
      <p>{{ enabled ? '有时要把几个月前的两句话放在今天一起看，才知道自己走了多远。知己会在日常分析时留意，有了足够的原话和新的进展，才会写信。' : '在「偏好设置 → 内容偏好」中可以重新开启。' }}</p>
    </div>
    <button v-for="letter in letters" :key="letter.id" class="envelope" @click="$emit('read', letter.id)">
      <div class="envelope-inside">
        <span class="row mail-meta"><component :is="letter.read ? MailOpen : Mail" :size="16" />
          {{ letter.read ? '知己来信' : '有一封信给你' }}<span>·</span>{{ label(letter.date, true) }}
        </span>
        <h2>{{ letter.title }}</h2>
        <p v-if="!home" class="clamp">{{ letter.paragraphs[0] }}</p>
        <span class="row unseal">{{ letter.read ? '再读一遍' : '拆开看看' }}<ChevronRight :size="14" /></span>
      </div>
      <div class="paper-stamp" aria-hidden="true"><i></i></div>
    </button>
  </section>
</template>
<style scoped>
.letters { display: grid; grid-template-columns: repeat(auto-fit,minmax(min(350px,100%),1fr)); gap: 20px; }
.delivered { display: block; margin-bottom: 20px; }
.envelope {
 --paper: color-mix(in srgb,var(--surface) 72%,var(--honey));
 position: relative; width: 100%; padding: 27px 30px; text-align: left; isolation: isolate; overflow: hidden;
 border: 1px solid color-mix(in srgb,var(--gold) 18%,var(--rule)); border-radius: var(--r);
 background: radial-gradient(ellipse at 15% 0,var(--surface),transparent 85%),var(--paper);
 box-shadow: var(--shadow);
}
.envelope::before { content:""; position:absolute; top:0; bottom:0; left:0; width:5px; opacity:.6;
 background: repeating-linear-gradient(-40deg,var(--teal) 0 10px,transparent 10px 16px,var(--sun) 16px 26px,transparent 26px 32px); }
.paper-stamp { position: absolute; right: 23px; top:24px; height:62px; width:54px; padding:6px;
 transform:rotate(7deg); background:var(--surface); outline: 2px dashed var(--tint-deep);
 display:grid; place-items:center; color:var(--teal); border-radius:2px; box-shadow: 0 2px 5px #43271013; }
.paper-stamp i { background: url('./art/dawn.webp') 85% center/cover; width:100%; height:100%; border-radius:1px; }
[data-theme=dark] .paper-stamp i { background-image: url('./art/night.webp'); }
.paper-stamp::after { content:""; position:absolute; width:38px; height:38px; border:3px double var(--gold);
 opacity:.4; border-radius:50%; bottom:-9px; left:-18px; }
.mail-meta,.unseal { font-size: 13px; gap:6px; color: var(--gold); }
.unseal { margin-top:16px; font-weight:600; color:var(--teal); }
h2 { margin:14px 72px 0 0; font:600 22px/1.55 var(--title); text-wrap: balance; }
p { font-size:14px; line-height:1.9; color:var(--fade); margin-top:18px; }
.unread-empty { max-width:700px; margin:18px auto; padding:36px; }
.unread-empty p { max-width:520px; }
.delivered .envelope { padding-block:20px; }
.delivered h2 { font-size:20px; margin-top:7px; }
.delivered .unseal { margin-top:8px; }
@media(max-width:580px){
 .envelope { padding: 20px; }
 .paper-stamp { right:15px; top:18px; height:49px; width:43px; }
 h2,.delivered h2 { font-size:18px; margin-right:52px; }
 .mail-meta { font-size:12px; }
}
@media (prefers-reduced-motion:no-preference){
 [data-motion=full] .paper-stamp { transition:transform .4s cubic-bezier(.18,.9,.25,1.35); }
 [data-motion=full] .envelope:hover .paper-stamp { transform:translateY(-4px) rotate(1deg); }
}
</style>
